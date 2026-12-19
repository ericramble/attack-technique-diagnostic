"""Parent-technique experiment (docs/diagnostic_study_plan.md section 7, item 27).

    <python with sklearn 1.6> -m diagnostics.parent_technique --data-root build/retrain_data_x
    (after the p27/p11 runs and python -m experiments.evaluate --root results/experiments_dedup)

Parts
  counts      parent classes, source files per parent, fold spread of the evaluable parents
  check1      errors of the existing 38-class models that stay inside the true parent, against
              the class-size expectation (simple models: deduplicated runs; deep models: runs
              of results/experiments with leaked test sequences excluded, item 21)
  check2      identical-sequence collisions between techniques: share inside the same parent
  gate        per setting, Nadeau-Bengio 95% interval of Evaluable-P Macro-F1 against the
              uniform-random expectation and the majority-class model (item 25)
  comparison  direct parent model minus 38-class predictions mapped to parents, same test
              sequences, fold-level paired differences, Nadeau-Bengio, Holm over the family
              (gated p27 settings x {logreg, rf} x {macro_f1_ev12, top1}) per label condition
Labels: orig now; refined_drop is added once the anchor table is reviewed (item 24).
Output: results/diagnostics/parent_technique.json
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

from diagnostics.duplicate_impact import leaked_files
from experiments import config as C
from experiments.data import load_cell
from experiments.evaluate import run_metrics
from experiments.stats import holm, nb

ROOT = Path(__file__).resolve().parents[1]
DEDUP = ROOT / "results" / "experiments_dedup"
FULL = ROOT / "results" / "experiments"
EV = list(C.EVALUABLE_PARENTS)
FIX = json.loads((ROOT / "tests" / "fixtures" / "stage2_file_folds.json").read_text())


def counts() -> dict:
    out = {}
    for s in "ab":
        ff, fl = FIX["strategies"][s]["file_fold"], FIX["strategies"][s]["file_label"]
        files = [f for f in ff if f not in C.DUPLICATE_COPIES]
        per = collections.defaultdict(list)
        for f in files:
            per[C.parent(fl[f])].append(ff[f])
        out[s] = {"n_parent_classes": len(per), "n_evaluable": len(EV),
                  "files_per_parent": {p: len(v) for p, v in sorted(per.items())},
                  "folds_of_evaluable_parents": {p: sorted(per[p]) for p in EV}}
    return out


def kept_counts(labels: str, data_root: Path) -> dict:
    """Source files that still hold at least one sequence under a refined label condition."""
    out = {}
    for s in "ab":
        cell = load_cell("eid", labels, "p27", s, data_root, dedup=True)
        per = collections.defaultdict(set)
        for f, y in zip(cell.files, cell.labels):
            per[y].add(f)
        out[s] = {"n_sequences": len(cell.labels),
                  "files_per_evaluable_parent": {p: len(per[p]) for p in EV},
                  "evaluable_parents_with_fewer_than_2_files": [p for p in EV if len(per[p]) < 2]}
    return out


def runs(root: Path, cell: str, s: str, model: str):
    for j in sorted(glob.glob(str(root / cell / f"strategy_{s}" / model / "seed*" / "fold_*.json"))):
        yield json.load(open(j)), pd.read_parquet(Path(j).with_suffix(".parquet"))


def check1(data_root: Path) -> list:
    out = []
    for feature in ("eid", "template"):
        for s in "ab":
            for root, models, dedup in ((DEDUP, ("logreg", "rf"), True), (FULL, C.DEEP_MODELS, False)):
                cell = load_cell(feature, "orig", "38", s, data_root, dedup=dedup)
                y = np.array(cell.labels)
                for model in models:
                    obs, exp, n = [], [], 0
                    for meta, d in runs(root, f"{feature}-orig-38", s, model):
                        if not dedup:
                            d = d[~d.source_file.isin(leaked_files(FIX["strategies"][s]["file_fold"], meta["fold"]))]
                        tr, _ = cell.train_test(meta["fold"])
                        size = collections.Counter(y[tr])
                        total = sum(size.values())
                        e = d[d.true != d.pred]
                        for t, p in zip(e.true, e.pred):
                            obs.append(C.parent(t) == C.parent(p))
                            same = sum(v for c, v in size.items() if c != t and C.parent(c) == C.parent(t))
                            exp.append(same / (total - size.get(t, 0)))
                        n += 1
                    if not n:
                        continue
                    o, x = float(np.mean(obs)), float(np.mean(exp))
                    out.append({"feature": feature, "strategy": s, "model": model, "runs": n, "n_errors": len(obs),
                                "observed_within_parent": o, "expected_within_parent": x, "ratio": o / x if x else None,
                                "evaluation": "dedup" if dedup else "leak_excluded"})
    return out


def check2(data_root: Path) -> list:
    out = []
    for feature in ("eid", "template"):
        for s in "ab":
            for dedup in (False, True):
                cell = load_cell(feature, "orig", "38", s, data_root, dedup=dedup)
                y = np.array(cell.labels)
                by_seq = collections.defaultdict(set)
                for tok, lab in zip(cell.tokens, y):
                    by_seq[tuple(tok)].add(lab)
                n_lab = collections.Counter(y)
                total = len(y)
                par_n = collections.Counter()
                for lab, v in n_lab.items():
                    par_n[C.parent(lab)] += v
                colliding, pairs_same, pairs_exp, all_inside = 0, [], [], 0
                for tok, lab in zip(cell.tokens, y):
                    others = by_seq[tuple(tok)] - {lab}
                    if not others:
                        continue
                    colliding += 1
                    same = [C.parent(o) == C.parent(lab) for o in others]
                    pairs_same += same
                    all_inside += all(same)
                    e = (par_n[C.parent(lab)] - n_lab[lab]) / (total - n_lab[lab])
                    pairs_exp += [e] * len(others)
                out.append({"feature": feature, "strategy": s, "dedup": dedup, "n_sequences": total,
                            "share_colliding": colliding / total,
                            "colliding_pairs_same_parent": float(np.mean(pairs_same)),
                            "expected_same_parent": float(np.mean(pairs_exp)),
                            "colliding_sequences_all_inside_parent": all_inside / colliding if colliding else None})
    return out


def random_f1(d: pd.DataFrame, k: int, evaluable) -> float:
    n = len(d)
    per = []
    for e in evaluable:
        p = (d.true == e).sum() / n
        per.append(2 * p / k / (p + 1 / k) if p else 0.0)
    return float(np.mean(per))


def collapsed_fold_level(feature: str, labels: str, s: str, model: str, label_space) -> pd.DataFrame:
    rows = []
    for meta, d in runs(DEDUP, f"{feature}-{labels}-38", s, model):
        d = d.assign(true=d.true.map(C.parent), pred=d.pred.map(C.parent),
                     top5=d.top5.map(lambda xs: list(dict.fromkeys(C.parent(x) for x in xs))))
        rows.append({"fold": meta["fold"], "seq_ids": frozenset(d.seq_id),
                     **run_metrics(d, label_space, EV)})
    df = pd.DataFrame(rows)
    ids = df.groupby("fold").seq_ids.first()
    return df.drop(columns="seq_ids").groupby("fold").mean(numeric_only=True), ids


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    ap.add_argument("--labels", default="orig")
    a = ap.parse_args()
    folds = pd.read_csv(DEDUP / "fold_level.csv")
    if a.labels == "orig":
        out = {"counts": counts(), "check1_errors_within_parent": check1(a.data_root),
               "check2_collisions": check2(a.data_root), "settings": [], "comparisons": []}
    else:  # the two retraining-free checks are defined on the original labels only (item 27)
        out = {"labels": a.labels, "counts": counts(), "counts_with_kept_sequences": kept_counts(a.labels, a.data_root),
               "settings": [], "comparisons": []}
    for feature in ("eid", "template"):
        for classes in ("p27", "p11"):
            for s in "ab":
                cell = f"{feature}-{a.labels}-{classes}"
                g = folds[(folds.cell == cell) & (folds.strategy == s)]
                if g.empty:
                    continue
                ratio = float((g.n_test / g.n_train).groupby(g.fold).first().mean())
                rnd = []
                for meta, d in runs(DEDUP, cell, s, "majority"):
                    rnd.append(random_f1(d, len(meta["label_space"]), EV))
                    k = len(meta["label_space"])
                models = {}
                for m in ("logreg", "rf"):
                    x = g[g.model == m].sort_values("fold")
                    models[m] = {"macro_f1_ev12": nb(x.macro_f1_ev12, ratio), "top1": nb(x.top1, ratio)}
                maj = g[g.model == "majority"]
                bar = max(float(np.mean(rnd)), float(maj.macro_f1_ev12.mean()))
                above = sorted(m for m, v in models.items() if v["macro_f1_ev12"]["ci95"][0] > bar)
                out["settings"].append({"cell": cell, "strategy": s, "n_classes": k, "nb_ratio": ratio,
                                        "random_macro_f1_ev": float(np.mean(rnd)), "random_top1": 1 / k,
                                        "majority_macro_f1_ev": float(maj.macro_f1_ev12.mean()),
                                        "majority_top1": float(maj.top1.mean()), "models": models,
                                        "gate_models_above": above, "gate_passed": bool(above),
                                        "role": "primary" if classes == "p27" else "secondary (descriptive)"})
                if classes != "p27":
                    continue
                for m in ("logreg", "rf"):
                    direct = g[g.model == m].set_index("fold").sort_index()
                    space = json.load(open(next(iter(glob.glob(str(DEDUP / cell / f"strategy_{s}" / m / "seed*" /
                                                                  "fold_0.json"))))))["label_space"]
                    coll, ids = collapsed_fold_level(feature, a.labels, s, m, space)
                    for fold in direct.index:      # same test sequences on both sides
                        dd = pd.read_parquet(DEDUP / cell / f"strategy_{s}" / m / "seed42" / f"fold_{fold}.parquet")
                        assert frozenset(dd.seq_id) == ids[fold], (cell, s, m, fold)
                    sub38 = folds[(folds.cell == f"{feature}-{a.labels}-38") & (folds.strategy == s) &
                                  (folds.model == m)].set_index("fold").sort_index()
                    for metric in ("macro_f1_ev12", "top1"):
                        r = nb((direct[metric] - coll[metric]).to_numpy(), ratio)
                        out["comparisons"].append({
                            "cell": cell, "strategy": s, "model": m, "metric": metric, "labels": a.labels,
                            "gated": bool(above), "direct_mean": float(direct[metric].mean()),
                            "collapsed_mean": float(coll[metric].mean()),
                            "subtechnique_38_mean": float(sub38[metric].mean()), **{f"diff_{k2}": v for k2, v in r.items()}})
    fam = [c for c in out["comparisons"] if c["gated"]]
    for c, p in zip(fam, holm([c["diff_p"] for c in fam])):
        c["p_holm"] = p
        c["improvement"] = bool(c["diff_mean"] > 0 and p < 0.05)
    out["family_size"] = len(fam)
    name = "parent_technique.json" if a.labels == "orig" else f"parent_technique_{a.labels}.json"
    (ROOT / "results" / "diagnostics" / name).write_text(json.dumps(out, indent=1), encoding="utf-8")

    pd.set_option("display.width", 220)
    if a.labels == "orig":
        print("check1\n", pd.DataFrame(out["check1_errors_within_parent"]).round(3).to_string(index=False))
        print("check2\n", pd.DataFrame(out["check2_collisions"]).round(3).to_string(index=False))
    else:
        print(json.dumps(out["counts_with_kept_sequences"], indent=1))
    for st in out["settings"]:
        print(f"{st['cell']:22s} {st['strategy']} K={st['n_classes']} rnd {st['random_macro_f1_ev']:.3f} "
              f"maj {st['majority_macro_f1_ev']:.3f} | " + "  ".join(
                  f"{m} {v['macro_f1_ev12']['mean']:.3f} [{v['macro_f1_ev12']['ci95'][0]:.3f}, "
                  f"{v['macro_f1_ev12']['ci95'][1]:.3f}] top1 {v['top1']['mean']:.3f}" for m, v in st["models"].items())
              + f" | gate {'PASS' if st['gate_passed'] else 'fail'}")
    print(pd.DataFrame(out["comparisons"])[["cell", "strategy", "model", "metric", "gated", "subtechnique_38_mean",
                                             "collapsed_mean", "direct_mean", "diff_mean", "diff_ci95", "diff_p"]
                                            + (["p_holm", "improvement"] if fam else [])].round(4).to_string(index=False))


if __name__ == "__main__":
    main()

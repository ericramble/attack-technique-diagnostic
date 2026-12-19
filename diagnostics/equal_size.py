"""Equal-size control of the label factor (docs/diagnostic_study_plan.md section 7, item 42).

    <python with scikit-learn 1.6> -m diagnostics.equal_size --data-root build/retrain_data_x

Sub-technique level (38 classes), deduplicated data, frozen file-level folds. For every
fold and technique t, n_t = training sequences of t under L1 (refined_drop); n_t sequences
are drawn without replacement from the original-label training sequences of t (which
include background), giving an original-label training set of the same size and class
mix as L1. 20 draws (seed d = 0..19; RF random_state = d), averaged within the fold.
Evaluated on the common attack test sequences (item 16): top1_att, macro_f1_ev12_att.

Comparisons (Nadeau-Bengio, ratio = mean n_test/n_train of the L1 cell; Holm over the 16):
  L1 minus original-label equal-size, per feature x strategy x model x metric.
Also reported: L1 minus original full size, and equal-size minus full size. The L1 and
full-size fold values are the deduplicated runs in results/experiments_dedup/fold_level.csv.
Output: results/experiments_equal_size/fold_level.csv and results/diagnostics/equal_size.json
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

import numpy as np
import pandas as pd

from experiments import config as C
from experiments.data import load_cell
from experiments.evaluate import attack_ids, run_metrics
from experiments.models import fit_predict_sklearn
from experiments.stats import holm, nb

ROOT = Path(__file__).resolve().parents[1]
OUT_RUNS = ROOT / "results" / "experiments_equal_size" / "fold_level.csv"
DRAWS = 20
METRICS = ("top1_att", "macro_f1_ev12_att")


def run(data_root: Path) -> pd.DataFrame:
    rows = []
    for s in "ab":
        att = attack_ids(s)
        for feature in ("template", "eid"):
            orig = load_cell(feature, "orig", "38", s, data_root, dedup=True)
            l1 = load_cell(feature, "refined_drop", "38", s, data_root, dedup=True)
            for k in range(C.N_SPLITS):
                n_t = collections.Counter(y for y, f in zip(l1.labels, l1.folds) if f != k)
                pool = collections.defaultdict(list)
                for i, (y, f) in enumerate(zip(orig.labels, orig.folds)):
                    if f != k:
                        pool[y].append(i)
                te = [i for i, f in enumerate(orig.folds) if f == k and orig.seq_ids[i] in att]
                for d in range(DRAWS):
                    rng = np.random.default_rng(d)
                    tr = [j for t, n in sorted(n_t.items()) for j in rng.choice(pool[t], n, replace=False)]
                    for m in ("logreg", "rf"):
                        pred, top5, _ = fit_predict_sklearn(m, d, [orig.tokens[i] for i in tr], [orig.labels[i] for i in tr],
                                                            [orig.tokens[i] for i in te], orig.label_space)
                        df = pd.DataFrame({"seq_id": [orig.seq_ids[i] for i in te], "true": [orig.labels[i] for i in te],
                                           "pred": pred, "top5": top5})
                        r = run_metrics(df, orig.label_space, orig.evaluable, att)
                        rows.append({"strategy": s, "feature": feature, "model": m, "fold": k, "draw": d,
                                     "n_train": len(tr), "n_test": len(te), **{x: r[x] for x in METRICS}})
                print(s, feature, "fold", k, "n_train", len(tr), flush=True)
    out = pd.DataFrame(rows)
    OUT_RUNS.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_RUNS, index=False)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    ap.add_argument("--reuse", action="store_true", help="analyse existing runs only")
    a = ap.parse_args()
    eq = pd.read_csv(OUT_RUNS) if a.reuse else run(a.data_root)
    ded = pd.read_csv(ROOT / "results" / "experiments_dedup" / "fold_level.csv")
    eqm = eq.groupby(["strategy", "feature", "model", "fold"])[list(METRICS)].mean()
    res = {"draws": DRAWS, "l1_minus_equal": [], "l1_minus_full": [], "equal_minus_full": []}
    for s in "ab":
        for feature in ("template", "eid"):
            l1c = ded[(ded.cell == f"{feature}-refined_drop-38") & (ded.strategy == s)]
            ratio = float((l1c.n_test / l1c.n_train).groupby(l1c.fold).first().mean())
            for m in ("logreg", "rf"):
                l1 = l1c[l1c.model == m].set_index("fold")
                full = ded[(ded.cell == f"{feature}-orig-38") & (ded.strategy == s) & (ded.model == m)].set_index("fold")
                e = eqm.loc[(s, feature, m)]
                for metric in METRICS:
                    base = {"strategy": s, "feature": feature, "model": m, "metric": metric}
                    for key, x in (("l1_minus_equal", l1[metric] - e[metric]), ("l1_minus_full", l1[metric] - full[metric]),
                                   ("equal_minus_full", e[metric] - full[metric])):
                        x = x.dropna()
                        res[key].append({**base, "n_folds": int(len(x)), **nb(x.to_numpy(), ratio),
                                         "means": {"l1": float(l1[metric].mean()), "equal": float(e[metric].mean()),
                                                   "full": float(full[metric].mean())}})
    for key in res:
        if key == "draws":
            continue
        for i, ph in zip(res[key], holm([i["p"] for i in res[key]])):
            i["p_holm"] = ph
            i["significant_holm"] = bool(ph < 0.05)
    (ROOT / "results" / "diagnostics" / "equal_size.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    for i in res["l1_minus_equal"]:
        print(i["feature"], i["strategy"], i["model"], i["metric"], f"{i['mean']:+.3f}", [round(v, 3) for v in i["ci95"]],
              round(i["p_holm"], 3), i["means"])


if __name__ == "__main__":
    main()

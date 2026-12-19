"""Aggregate the retraining predictions. Written and committed BEFORE any retraining result existed.

    python -m retrain.analyze --pred-root <pred> --epoch 80 --out <dir>

reads <pred>/seed{42,43,44}/epoch80/preds_<scenario>_fold<k>_{same,cross}.parquet
(written by scripts/run_inference.py).

Pre-specified rules (docs/retraining_plan.md):
  * one observation per (scenario, fold): each metric is computed per seed, then averaged over seeds
  * primary outcome: 9-tactic Macro-F1 gap (same - cross), paired over the 5 folds, 95% t interval
  * an interval that contains 0 is reported as "no detectable gap"
  * all 12 architecture pairs are reported; p >= 0.05 is "indistinguishable"
  * epoch 80 is primary; epochs 10, 20, 40 are descriptive only
  * every scenario, fold and seed must be present; nothing is dropped

Tactic-level scores and paired statistics reuse the functions of the original
analysis scripts, so the definitions are unchanged.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, precision_recall_fscore_support

from retrain import protocol as P

ROOT = Path(__file__).resolve().parents[1]


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CG = _load_script("compute_crossgran_metrics")
ARCH = _load_script("compute_arch_comparison")

SCENARIOS = [s["name"] for s in P.SCENARIOS]
FOLDS = range(P.N_SPLITS)
SEGMENTS = ("early", "mid", "late")


def pred_file(directory: Path, scenario: str, fold: int, side: str) -> Path:
    return directory / f"preds_{scenario}_fold{fold}_{side}.parquet"


def require_complete(seed_dirs: List[Path], scenarios: List[str]) -> None:
    missing = [str(pred_file(d, s, k, side))
               for d in seed_dirs for s in scenarios for k in FOLDS for side in ("same", "cross")
               if not pred_file(d, s, k, side).exists()]
    if missing:
        raise SystemExit(f"{len(missing)} prediction files missing, e.g. {missing[0]}")


def label_space(directory: Path, scenarios: List[str]):
    """Technique ids by label id, and the multi-source ('evaluable') techniques.

    The five same-granularity test sets of a strategy together hold every sequence.
    """
    frames = pd.concat([pd.read_parquet(pred_file(directory, scenarios[0], k, "same"),
                                        columns=["true_tid", "true_label_id", "source_file"])
                        for k in FOLDS])
    ids = dict(zip(frames["true_label_id"].astype(int), frames["true_tid"]))
    if sorted(ids) != list(range(len(ids))):
        raise SystemExit("label ids are not contiguous; cannot rebuild the label space")
    sources = frames.groupby("true_tid")["source_file"].nunique()
    return [ids[i] for i in range(len(ids))], sorted(sources[sources >= 2].index)


def same_metrics(df: pd.DataFrame, tids: List[str], evaluable: List[str]) -> dict:
    logits = np.vstack([np.asarray(row, dtype=np.float64) for row in df["logits"]])
    truth = df["true_label_id"].astype(int).to_numpy()
    predicted = logits.argmax(axis=1)
    per_class = f1_score(truth, predicted, labels=list(range(len(tids))), average=None, zero_division=0)
    order = np.argsort(logits, axis=1)
    result = {f"top{k}": float(np.mean([t in row[-k:] for t, row in zip(truth, order)])) for k in (3, 5)}
    result["accuracy"] = float(accuracy_score(truth, predicted))
    result["macro38"] = float(per_class.mean())
    result["macro_evaluable"] = float(np.mean([per_class[tids.index(t)] for t in evaluable]))
    result["per_class"] = per_class
    result["same9"] = CG.tactic_scores(df, CG.OVERLAP9)[0]
    result["same7"] = CG.tactic_scores(df, CG.OVERLAP7)[0]
    return result


def cross_metrics(df: pd.DataFrame, step_order: Dict[str, int]) -> dict:
    result = {"cross9": CG.tactic_scores(df, CG.OVERLAP9)[0],
              "cross7": CG.tactic_scores(df, CG.OVERLAP7)[0]}
    shared = df[df["true_tid"].isin(CG.INTERSECT5)]
    _, _, f1, support = precision_recall_fscore_support(
        shared["true_tid"], shared["pred_tid"], labels=CG.INTERSECT5, average=None, zero_division=0)
    result["technique_f1"] = f1
    result["technique_n"] = support
    last = max(step_order.values())

    def segment(step):
        if step is None or step not in step_order:
            return None
        share = step_order[step] / last
        return "early" if share < 1 / 3 else ("mid" if share < 2 / 3 else "late")

    tagged = df.assign(seg=df["step_id"].map(segment))
    tagged = tagged[tagged["true_tactic"].isin(CG.OVERLAP9)]
    for name in SEGMENTS:
        _, accuracy, n = CG.tactic_scores(tagged[tagged["seg"] == name], CG.OVERLAP9)
        result[f"acc_{name}"] = accuracy
        result[f"n_{name}"] = n
    return result


def gap_verdict(ci) -> str:
    low, high = ci
    if low > 0:
        return "gap detected"
    if high < 0:
        return "reversed: cross higher than same"
    return "no detectable gap"


def analyze(seed_dirs: List[Path], step_order: Dict[str, int],
            scenarios: List[str] = SCENARIOS) -> dict:
    require_complete(seed_dirs, scenarios)
    tids, evaluable = label_space(seed_dirs[0], scenarios)

    runs = []  # one record per (scenario, seed, fold)
    for scenario in scenarios:
        # sequences of strategy A and B differ; the label space does not
        for seed_pos, directory in enumerate(seed_dirs):
            for fold in FOLDS:
                record = {"scenario": scenario, "seed_pos": seed_pos, "fold": fold}
                record.update(same_metrics(pd.read_parquet(pred_file(directory, scenario, fold, "same")),
                                           tids, evaluable))
                record.update(cross_metrics(pd.read_parquet(pred_file(directory, scenario, fold, "cross")),
                                            step_order))
                runs.append(record)

    def by_fold(scenario: str, key: str) -> np.ndarray:
        """(folds, ...) array: mean over seeds within each fold."""
        return np.array([np.mean([r[key] for r in runs if r["scenario"] == scenario and r["fold"] == k], axis=0)
                         for k in FOLDS])

    def mean_std(values: np.ndarray) -> list:
        return [float(values.mean()), float(values.std(ddof=1))]

    out = {"n_seeds": len(seed_dirs), "evaluable_techniques": evaluable,
           "aggregate": {}, "gap": {}, "per_class": {}, "technique": {}, "chain": {},
           "architecture": {"cross": {}, "same": {}}, "runs": []}

    for s in scenarios:
        out["aggregate"][s] = {k: mean_std(by_fold(s, k))
                               for k in ("macro_evaluable", "macro38", "top3", "top5", "accuracy")}
        same, cross = by_fold(s, "same9"), by_fold(s, "cross9")
        stats = CG.paired_stats(same - cross, same, cross)
        delta7 = by_fold(s, "same7") - by_fold(s, "cross7")
        out["gap"][s] = {
            "same": mean_std(same), "cross": mean_std(cross),
            "cross_over_same": float(cross.mean() / same.mean()),
            **stats, "sens7_delta_mean": float(delta7.mean()),
            "verdict": gap_verdict(stats["ci95"]),
            "delta_per_fold": [float(x) for x in same - cross],
        }
        out["per_class"][s] = dict(zip(tids, by_fold(s, "per_class").mean(axis=0).tolist()))
        # cross test set is identical across folds and seeds, so n is taken from the first run
        first = next(r for r in runs if r["scenario"] == s)
        out["technique"][s] = {tid: {"n": int(n), "f1": float(f)} for tid, n, f in
                               zip(CG.INTERSECT5, first["technique_n"],
                                   by_fold(s, "technique_f1").mean(axis=0))}
        out["chain"][s] = {seg: {"n": int(first[f"n_{seg}"]),
                                 "accuracy": float(by_fold(s, f"acc_{seg}").mean())} for seg in SEGMENTS}

    for label, x, y in ARCH.PAIRS:
        if x in scenarios and y in scenarios:
            for side, key in (("cross", "cross9"), ("same", "same9")):
                result = ARCH.paired(by_fold(x, key), by_fold(y, key))
                result["verdict"] = "distinguishable" if result["significant"] else "indistinguishable"
                out["architecture"][side][label] = result

    scalar = ("macro_evaluable", "macro38", "top3", "top5", "accuracy",
              "same9", "cross9", "same7", "cross7")
    out["runs"] = [{"scenario": r["scenario"], "seed_pos": r["seed_pos"], "fold": r["fold"],
                    **{k: float(r[k]) for k in scalar}} for r in runs]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred-root", required=True, type=Path)
    ap.add_argument("--epoch", type=int, default=P.EPOCHS, choices=P.SNAPSHOT_EPOCHS)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()

    seed_dirs = [args.pred_root / f"seed{s}" / f"epoch{args.epoch:02d}" for s in P.SEEDS]
    result = analyze(seed_dirs, CG.load_step_order())
    result["epoch"] = args.epoch
    result["seeds"] = list(P.SEEDS)
    result["role"] = "primary" if args.epoch == P.EPOCHS else "descriptive only"

    args.out.mkdir(parents=True, exist_ok=True)
    stem = f"epoch{args.epoch:02d}"
    (args.out / f"{stem}_summary.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    pd.DataFrame(result["runs"]).to_csv(args.out / f"{stem}_per_run.csv", index=False)
    pd.DataFrame(result["per_class"]).to_csv(args.out / f"{stem}_per_class.csv", index_label="technique_id")
    print(f"[{result['role']}] wrote {args.out / (stem + '_summary.json')}")


if __name__ == "__main__":
    main()

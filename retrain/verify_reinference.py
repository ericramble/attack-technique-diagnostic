"""Compare an independent re-inference of the retrained checkpoints with the predictions used for the results.

    python -m retrain.verify_reinference --reference <pred>/seed42/epoch80 --rerun <other>/seed42/epoch80 \
        --scenarios A_BiLSTM,... --out <file.json>

For every (scenario, fold, test set) it checks, in this order:
  * rows: identical sequence ids, true labels and order
  * predictions: identical predicted label ids (argmax) and top-5 lists
  * logits: bit-identical, else the largest absolute difference
  * metrics: the per-run metrics of retrain/analyze.py, recomputed from both files
A file pair is "bit-exact" only if every logit is identical. It is "metric-exact" if all
metrics agree exactly (|delta| = 0). Both outcomes are reported; nothing is rounded away.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from retrain import analyze as A

ROW_KEYS = ["seq_id", "source_file", "true_tid", "true_label_id", "step_id"]


def logits(df: pd.DataFrame) -> np.ndarray:
    return np.vstack([np.asarray(row, dtype=np.float64) for row in df["logits"]])


def compare_pair(ref: pd.DataFrame, new: pd.DataFrame, side: str, tids, evaluable, step_order) -> dict:
    result = {"rows": len(ref)}
    if len(ref) != len(new) or not all(ref[k].equals(new[k]) for k in ROW_KEYS if k in ref):
        result["rows_identical"] = False
        return result
    result["rows_identical"] = True
    result["pred_identical"] = bool((ref["pred_label_id"].to_numpy() == new["pred_label_id"].to_numpy()).all())
    result["n_pred_differ"] = int((ref["pred_label_id"].to_numpy() != new["pred_label_id"].to_numpy()).sum())
    result["top5_identical"] = bool(all(list(a) == list(b) for a, b in zip(ref["top5_tids"], new["top5_tids"])))
    diff = np.abs(logits(ref) - logits(new))
    result["logits_bit_exact"] = bool((diff == 0).all())
    result["logits_max_abs_diff"] = float(diff.max())

    if side == "same":
        a, b = A.same_metrics(ref, tids, evaluable), A.same_metrics(new, tids, evaluable)
        keys = ("macro_evaluable", "macro38", "top3", "top5", "accuracy", "same9", "same7")
    else:
        a, b = A.cross_metrics(ref, step_order), A.cross_metrics(new, step_order)
        keys = ("cross9", "cross7", "acc_early", "acc_mid", "acc_late")
    deltas = {k: abs(float(a[k]) - float(b[k])) for k in keys}
    deltas["technique_f1"] = float(np.abs(np.asarray(a.get("technique_f1", 0)) -
                                          np.asarray(b.get("technique_f1", 0))).max()) if side == "cross" else 0.0
    deltas["per_class"] = float(np.abs(a["per_class"] - b["per_class"]).max()) if side == "same" else 0.0
    result["metric_max_abs_delta"] = max(deltas.values())
    result["metric_exact"] = result["metric_max_abs_delta"] == 0.0
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", required=True, type=Path)
    ap.add_argument("--rerun", required=True, type=Path)
    ap.add_argument("--scenarios", default=",".join(A.SCENARIOS))
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    scenarios = args.scenarios.split(",")

    A.require_complete([args.reference], scenarios)
    A.require_complete([args.rerun], scenarios)
    tids, evaluable = A.label_space(args.reference, scenarios)
    step_order = A.CG.load_step_order()

    pairs = []
    for scenario in scenarios:
        for fold in A.FOLDS:
            for side in ("same", "cross"):
                ref = pd.read_parquet(A.pred_file(args.reference, scenario, fold, side))
                new = pd.read_parquet(A.pred_file(args.rerun, scenario, fold, side))
                row = {"scenario": scenario, "fold": fold, "side": side}
                row.update(compare_pair(ref, new, side, tids, evaluable, step_order))
                pairs.append(row)

    def count(key):
        return sum(bool(p.get(key)) for p in pairs)

    summary = {"reference": str(args.reference), "rerun": str(args.rerun), "file_pairs": len(pairs),
               "rows_identical": count("rows_identical"), "pred_identical": count("pred_identical"),
               "top5_identical": count("top5_identical"), "logits_bit_exact": count("logits_bit_exact"),
               "metric_exact": count("metric_exact"),
               "logits_max_abs_diff": max(p.get("logits_max_abs_diff", float("inf")) for p in pairs),
               "metric_max_abs_delta": max(p.get("metric_max_abs_delta", float("inf")) for p in pairs),
               "pairs": pairs}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "pairs"}, indent=1))


if __name__ == "__main__":
    main()

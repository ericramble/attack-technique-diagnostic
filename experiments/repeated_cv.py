"""Repeated file-grouped cross-validation for the simple models (docs/diagnostic_study_plan.md
section 7, item 41).

    <python with scikit-learn 1.6> -m experiments.repeated_cv --data-root build/retrain_data_x [--repeats 0-9]

Folds: tests/fixtures/repeated_file_folds.json (repetition 0 = frozen split). Deduplicated
data. Cells: {template, eid} x {orig, refined_drop} x {38, 12, p27}, both strategies.
Models: majority, logreg, rf (random_state = repetition). For every 38-class run the
predictions are also collapsed to parent techniques and scored in the p27 label space on
the same test sequences (model name "<model>_collapsed", cell "<feature>-<labels>-p27").
Metrics: experiments.evaluate.run_metrics (Evaluable-12 / Evaluable-P, Top-1, attack-set
metrics). Uniform-random expectation of Macro-F1 per fold is stored with each run.
Output: results/experiments_repeated/fold_level.csv (one row per repetition, fold, cell,
strategy and model; RF has a single seed per repetition). Existing rows are kept, so an
interrupted run can be restarted.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from experiments import config as C
from experiments.data import load_cell
from experiments.evaluate import attack_ids, run_metrics
from experiments.models import fit_predict_sklearn

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "repeated_file_folds.json"
OUT = ROOT / "results" / "experiments_repeated" / "fold_level.csv"
MODELS = ("majority", "logreg", "rf")


def random_f1(true, label_space, evaluable) -> float:
    """Expected per-class F1 of uniform guessing, averaged over the evaluable classes."""
    n, k = len(true), len(label_space)
    vals = []
    for e in evaluable:
        if e not in label_space:
            continue
        pe = float(np.mean(np.asarray(true) == e)) if n else 0.0
        vals.append(2 * pe * (1 / k) / (pe + 1 / k) if pe > 0 else 0.0)
    return float(np.mean(vals)) if vals else float("nan")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    ap.add_argument("--repeats", default="0-9")
    a = ap.parse_args()
    lo, hi = map(int, a.repeats.split("-"))
    fix = json.loads(FIX.read_text())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if OUT.exists():
        old = pd.read_csv(OUT)
        done = set(zip(old.rep, old.cell, old.strategy, old.model))
    for s in "ab":
        att = attack_ids(s)
        for feature in ("template", "eid"):
            for labels in ("orig", "refined_drop"):
                for classes in ("38", "12", "p27"):
                    cell = load_cell(feature, labels, classes, s, a.data_root, dedup=True)
                    name = cell.name
                    parent_space = sorted({C.parent(t) for t in cell.label_space}) if classes == "38" else None
                    for r in range(lo, hi + 1):
                        models = [m for m in MODELS if (r, name, s, m) not in done]
                        if not models:
                            continue
                        ff = fix["strategies"][s]["file_fold"][r]
                        folds = np.array([ff[f] for f in cell.files])
                        rows = []
                        for m in models:
                            for k in range(C.N_SPLITS):
                                tr, te = np.where(folds != k)[0], np.where(folds == k)[0]
                                pred, top5, _ = fit_predict_sklearn(m, r, [cell.tokens[i] for i in tr],
                                                                    [cell.labels[i] for i in tr],
                                                                    [cell.tokens[i] for i in te], cell.label_space)
                                d = pd.DataFrame({"seq_id": [cell.seq_ids[i] for i in te],
                                                  "true": [cell.labels[i] for i in te], "pred": pred, "top5": top5})
                                base = {"rep": r, "fold": k, "strategy": s, "n_train": len(tr), "n_test": len(te)}
                                rows.append({**base, "cell": name, "model": m,
                                             "random_macro_f1_ev12": random_f1(d.true, cell.label_space, cell.evaluable),
                                             "random_top1": 1 / len(cell.label_space),
                                             **run_metrics(d, cell.label_space, cell.evaluable, att)})
                                if parent_space is not None:
                                    pc = d.assign(true=d.true.map(C.parent), pred=d.pred.map(C.parent),
                                                  top5=d.top5.map(lambda xs: list(dict.fromkeys(C.parent(x) for x in xs))))
                                    ev = list(C.EVALUABLE_PARENTS)
                                    rows.append({**base, "cell": f"{feature}-{labels}-p27", "model": f"{m}_collapsed",
                                                 "random_macro_f1_ev12": random_f1(pc.true, parent_space, ev),
                                                 "random_top1": 1 / len(parent_space),
                                                 **run_metrics(pc, parent_space, ev, att)})
                        pd.DataFrame(rows).to_csv(OUT, mode="a", header=not OUT.exists(), index=False)
                        print(s, name, "rep", r, "models", models, flush=True)


if __name__ == "__main__":
    main()

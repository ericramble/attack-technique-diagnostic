"""Random-split control (docs/diagnostic_study_plan.md section 7, item 28; post hoc).

    <python with sklearn 1.6> -m diagnostics.random_split --data-root build/retrain_data_x

Same cells as the file-level runs (deduplicated data, original labels, current and template
features, strategies A and B, sub-technique 38 classes and parent 27 classes), but the five
folds are drawn over sequences (StratifiedKFold, shuffle, seed 42) instead of source files,
so sequences of one recording sit on both sides. logreg and rf (three seeds); metrics as in
experiments/evaluate.py, compared with the file-level results in results/experiments_dedup.
Descriptive only.
Output: results/diagnostics/random_split.json
"""
from __future__ import annotations

import argparse
import json
import warnings
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold

from experiments import config as C
from experiments.data import load_cell
from experiments.evaluate import run_metrics
from experiments.models import fit_predict_sklearn

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    ap.add_argument("--labels", default="orig", help="orig (item 28) or refined_drop (item 43, 38 classes only)")
    a = ap.parse_args()
    file_level = pd.read_csv(ROOT / "results" / "experiments_dedup" / "fold_level.csv")
    rows, cells = [], {}
    for feature in ("eid", "template"):
        for classes in (("38", "p27") if a.labels == "orig" else ("38",)):
            for s in "ab":
                cell = load_cell(feature, a.labels, classes, s, a.data_root, dedup=True)
                y = np.array(cell.labels)
                small = sorted(k for k, v in Counter(y).items() if v < C.N_SPLITS)
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    folds = np.empty(len(y), dtype=int)
                    for k, (_, te) in enumerate(StratifiedKFold(C.N_SPLITS, shuffle=True, random_state=42).split(y, y)):
                        folds[te] = k
                cell.folds = folds
                # share of test sequences whose source file also has sequences in the training folds
                files = np.array(cell.files)
                train_files = {k: set(files[folds != k]) for k in range(C.N_SPLITS)}
                seen = np.mean([files[i] in train_files[folds[i]] for i in range(len(y))])
                cells[f"{cell.name}|{s}"] = {"n_sequences": len(y), "n_classes": len(cell.label_space),
                                             "classes_below_5_sequences": small,
                                             "share_test_sequences_with_file_in_training": float(seen)}
                for model in ("logreg", "rf"):
                    for seed in (C.SEEDS[:1] if model in C.DETERMINISTIC else C.SEEDS):
                        for k in range(C.N_SPLITS):
                            tr, te = cell.train_test(k)
                            pred, top5, _ = fit_predict_sklearn(model, C.SEEDS.index(seed),
                                                                [cell.tokens[i] for i in tr], list(y[tr]),
                                                                [cell.tokens[i] for i in te], cell.label_space)
                            d = pd.DataFrame({"seq_id": [cell.seq_ids[i] for i in te], "true": y[te], "pred": pred,
                                              "top5": top5})
                            rows.append({"cell": cell.name, "strategy": s, "model": model, "seed": seed, "fold": k,
                                         **run_metrics(d, cell.label_space, cell.evaluable)})
                print(cell.name, s, cells[f"{cell.name}|{s}"], flush=True)
    runs = pd.DataFrame(rows)
    fold = runs.groupby(["cell", "strategy", "model", "fold"])[["macro_f1_ev12", "top1"]].mean().reset_index()
    summ = fold.groupby(["cell", "strategy", "model"])[["macro_f1_ev12", "top1"]].agg(["mean", "std"])
    out = []
    for (cell, s, m), r in summ.iterrows():
        f = file_level[(file_level.cell == cell) & (file_level.strategy == s) & (file_level.model == m)]
        out.append({"cell": cell, "strategy": s, "model": m,
                    "random_macro_f1_ev": float(r[("macro_f1_ev12", "mean")]),
                    "random_macro_f1_ev_sd": float(r[("macro_f1_ev12", "std")]),
                    "random_top1": float(r[("top1", "mean")]), "random_top1_sd": float(r[("top1", "std")]),
                    "file_macro_f1_ev": float(f.macro_f1_ev12.mean()), "file_top1": float(f.top1.mean())})
    res = {"note": "post hoc (item 28); descriptive only", "cells": cells, "summary": out,
           "fold_level": fold.to_dict(orient="records")}
    name = "random_split.json" if a.labels == "orig" else f"random_split_{a.labels}.json"
    (ROOT / "results" / "diagnostics" / name).write_text(json.dumps(res, indent=1), encoding="utf-8")
    df = pd.DataFrame(out)
    df["ratio_f1"] = df.random_macro_f1_ev / df.file_macro_f1_ev
    pd.set_option("display.width", 200)
    print(df[["cell", "strategy", "model", "file_macro_f1_ev", "random_macro_f1_ev", "ratio_f1", "file_top1",
              "random_top1"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()

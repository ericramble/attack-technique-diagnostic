"""Metrics of the diagnostic study, computed only from saved predictions
(docs/diagnostic_study_plan.md section 2).

    python -m experiments.evaluate [--root results/experiments] [--out results/experiments/summary.json]

Per run (model, seed, fold):
  top1, top3                      over all test sequences of the cell
  macro_f1_ev12                   per-class F1 over the cell's label space, averaged over the
                                  12 evaluable techniques (same as retrain/analyze.py)
  top1_ev, macro_f1_ev12_on_ev    restricted to test sequences whose true label is one of the
                                  12 evaluable techniques; F1 over those 12 labels. This is the
                                  common yardstick for 38- vs 12-class cells (plan section 2)
  balanced_acc                    mean recall over the labels present in the test fold
  top1_att, macro_f1_ev12_att     on the attack sequences only (inside the attack process tree
                                  after phase 3 refinement): the common test set of the label
                                  factor (plan section 7, item 16). n_att, n_att_ev = their counts
  bg_precision, bg_recall         refined_bg cells only: background versus attack
Aggregation: mean over seeds within a fold, then mean and SD over the five folds.
Parent-technique cells (-p27, -p11; section 7, item 27): the "ev12" metrics use the 11
evaluable parents (config.EVALUABLE_PARENTS) instead of the 12 evaluable techniques.
fold_level also carries n_train and n_test (for the Nadeau-Bengio correction, item 25).
--exclude-leaked drops test sequences whose file's byte-identical twin sits in a training
fold (section 7, item 21; for runs trained before deduplication).
"""
from __future__ import annotations

import argparse
import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import f1_score, recall_score

ROOT = Path(__file__).resolve().parents[1]
METRICS = ("top1", "top3", "macro_f1_ev12", "top1_ev", "macro_f1_ev12_on_ev", "balanced_acc",
           "top1_att", "macro_f1_ev12_att", "n_att", "n_att_ev", "bg_precision", "bg_recall")
BACKGROUND = "__background__"
REFINED = ROOT / "data" / "variants" / "labels"


def attack_ids(strategy: str):
    """Sequence ids inside the attack process tree (None if phase 3 labels are not built)."""
    path = REFINED / f"eid_strategy_{strategy}.json"
    if not path.exists():
        return None
    return {k for k, v in json.loads(path.read_text(encoding="utf-8"))["labels"].items() if v != BACKGROUND}


def run_metrics(df: pd.DataFrame, label_space, evaluable, attack=None) -> dict:
    t, p = df["true"].to_numpy(), df["pred"].to_numpy()
    att = df[df["seq_id"].isin(attack)] if attack is not None else df.iloc[:0]
    att_ev = att[att["true"].isin(evaluable)]
    nan = float("nan")
    bg = {}
    if BACKGROUND in label_space:
        is_bg_t, is_bg_p = t == BACKGROUND, p == BACKGROUND
        bg = {"bg_precision": float((is_bg_t & is_bg_p).sum() / is_bg_p.sum()) if is_bg_p.sum() else nan,
              "bg_recall": float((is_bg_t & is_bg_p).sum() / is_bg_t.sum()) if is_bg_t.sum() else nan}
    per_class = f1_score(t, p, labels=label_space, average=None, zero_division=0)
    ev_in_space = [e for e in evaluable if e in label_space]
    ev = df[df["true"].isin(evaluable)]
    return {
        "top1": float((t == p).mean()),
        "top3": float(np.mean([a in list(b)[:3] for a, b in zip(t, df["top5"])])),
        "macro_f1_ev12": float(np.mean([per_class[label_space.index(e)] for e in ev_in_space])),
        "top1_ev": float((ev["true"] == ev["pred"]).mean()) if len(ev) else float("nan"),
        "macro_f1_ev12_on_ev": float(f1_score(ev["true"], ev["pred"], labels=evaluable, average="macro",
                                              zero_division=0)) if len(ev) else float("nan"),
        "balanced_acc": float(recall_score(t, p, labels=sorted(set(t)), average="macro", zero_division=0)),
        "top1_att": float((att["true"] == att["pred"]).mean()) if len(att) else nan,
        "macro_f1_ev12_att": float(f1_score(att_ev["true"], att_ev["pred"], labels=evaluable, average="macro",
                                            zero_division=0)) if len(att_ev) else nan,
        "n_att": float(len(att)), "n_att_ev": float(len(att_ev)),
        "bg_precision": nan, "bg_recall": nan, **bg,
    }


def evaluable_for(cell: str, evaluable):
    from experiments import config as C
    return list(C.EVALUABLE_PARENTS) if cell.rsplit("-", 1)[-1] in C.PARENT_CLASSES else evaluable


def collect(root: Path, evaluable, exclude_leaked: bool = False) -> pd.DataFrame:
    rows, attack = [], {s: attack_ids(s) for s in "ab"}
    file_fold = {}
    if exclude_leaked:
        from diagnostics.duplicate_impact import leaked_files
        fx = json.loads((ROOT / "tests" / "fixtures" / "stage2_file_folds.json").read_text())
        file_fold = {s: fx["strategies"][s]["file_fold"] for s in "ab"}
    for j in glob.glob(str(root / "*" / "strategy_*" / "*" / "seed*" / "fold_*.json")):
        meta = json.load(open(j))
        df = pd.read_parquet(Path(j).with_suffix(".parquet"))
        if exclude_leaked:
            df = df[~df["source_file"].isin(leaked_files(file_fold[meta["strategy"]], meta["fold"]))]
        rows.append({"cell": meta["cell"], "strategy": meta["strategy"], "model": meta["model"],
                     "seed": meta["seed"], "fold": meta["fold"], "n_train": meta["n_train"], "n_test": len(df),
                     **run_metrics(df, meta["label_space"], evaluable_for(meta["cell"], evaluable),
                                   attack[meta["strategy"]])})
    return pd.DataFrame(rows)


def fold_level(runs: pd.DataFrame) -> pd.DataFrame:
    """Mean over seeds within each fold."""
    return runs.groupby(["cell", "strategy", "model", "fold"])[list(METRICS) + ["n_train", "n_test"]].mean().reset_index()


def summarize(folds: pd.DataFrame) -> dict:
    out = {}
    for (cell, strategy, model), g in folds.groupby(["cell", "strategy", "model"]):
        out.setdefault(cell, {}).setdefault(f"strategy_{strategy}", {})[model] = {
            m: [float(g[m].mean()), float(g[m].std(ddof=1)), int(g[m].notna().sum())] for m in METRICS}
    return out


def paired(folds: pd.DataFrame, a: tuple, b: tuple, metric: str) -> dict:
    """Fold-level paired difference a - b; a, b = (cell, strategy, model). 95% CI, t with df = n - 1."""
    ga = folds[(folds.cell == a[0]) & (folds.strategy == a[1]) & (folds.model == a[2])].set_index("fold")[metric]
    gb = folds[(folds.cell == b[0]) & (folds.strategy == b[1]) & (folds.model == b[2])].set_index("fold")[metric]
    d = (ga - gb).dropna()
    n = len(d)
    half = stats.t.ppf(0.975, n - 1) * d.std(ddof=1) / np.sqrt(n) if n > 1 else float("nan")
    return {"a": a, "b": b, "metric": metric, "n_folds": n, "mean_diff": float(d.mean()),
            "ci95": [float(d.mean() - half), float(d.mean() + half)], "per_fold": d.round(6).tolist()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=ROOT / "results" / "experiments", type=Path)
    ap.add_argument("--out", default=None, type=Path)
    ap.add_argument("--exclude-leaked", action="store_true")
    a = ap.parse_args()
    evaluable = json.loads((ROOT / "tests" / "fixtures" / "stage2_file_folds.json").read_text())["evaluable_techniques"]
    runs = collect(a.root, evaluable, a.exclude_leaked)
    folds = fold_level(runs)
    summary = {"n_runs": int(len(runs)), "exclude_leaked": a.exclude_leaked, "metrics": list(METRICS),
               "cells": summarize(folds)}
    out = a.out or a.root / "summary.json"
    out.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    folds.to_csv(out.with_name("fold_level" + out.stem[len("summary"):] + ".csv"), index=False)
    for cell, strategies in summary["cells"].items():
        for s, models in strategies.items():
            for m, v in models.items():
                print(f"{cell:22s} {s:11s} {m:12s} top1 {v['top1'][0]:.3f}  F1ev12 {v['macro_f1_ev12'][0]:.3f}  "
                      f"top1_ev {v['top1_ev'][0]:.3f}  F1ev12_on_ev {v['macro_f1_ev12_on_ev'][0]:.3f}")
    print("written", out)


if __name__ == "__main__":
    main()

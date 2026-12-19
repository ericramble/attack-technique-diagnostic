"""Phase 1 summary: training vs test fit of the epoch-80 models, with the verdict rule of
docs/diagnostic_study_plan.md 5.1 applied mechanically.

    python diagnostics/phase1_summary.py

Inputs: results/diagnostics/phase1_train/seed*/<scenario>/fold_*.json (train side) and
results/retrain_stage2/epoch80_per_run.csv (test side, from retrain/analyze.py).
Seeds 42/43/44 correspond to seed_pos 0/1/2. Values are averaged over seeds within a
fold, then mean and SD over the five folds. Scenarios with no train-side results yet
(Mamba before the Colab run) are reported as missing.
Output: results/diagnostics/phase1_summary.json
"""
import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CEILING = {"A": 0.6934, "B": 0.7863}   # results/diagnostics/advisor_20261205.json, A_discriminability
SCENARIOS = ["A_BiLSTM", "A_Transformer", "A_Mamba", "B_BiLSTM", "B_Transformer", "B_Mamba"]
SEED_POS = {42: 0, 43: 1, 44: 2}

train = pd.DataFrame([json.load(open(f)) for f in
                      glob.glob(str(ROOT / "results" / "diagnostics" / "phase1_train" / "seed*" / "*" / "fold_*.json"))])
test = pd.read_csv(ROOT / "results" / "retrain_stage2" / "epoch80_per_run.csv")


def fold_stats(df, col):
    by_fold = df.groupby("fold")[col].mean()
    return [float(by_fold.mean()), float(by_fold.std(ddof=1))], by_fold


out = {"rule": "docs/diagnostic_study_plan.md 5.1", "scenarios": {}}
for s in SCENARIOS:
    tr = train[train.scenario == s] if len(train) else train
    te = test[test.scenario == s]
    if len(tr) != 15:
        out["scenarios"][s] = {"status": f"missing train-side results ({len(tr)}/15 runs)"}
        continue
    r = {"status": "complete"}
    for col in ("top1", "top3", "macro_f1_present", "macro_f1_evaluable12", "loss_weighted", "loss_unweighted"):
        r[f"train_{col}"], _ = fold_stats(tr, col)
    for col in ("accuracy", "top3", "macro_evaluable"):
        r[f"test_{col}"], _ = fold_stats(te, col)
    tr_top1 = tr.groupby("fold")["top1"].mean()
    te_top1 = te.groupby("fold")["accuracy"].mean()
    r["gap_top1_train_minus_test"] = [float((tr_top1 - te_top1).mean()), float((tr_top1 - te_top1).std(ddof=1))]
    r["train_top1_over_memorization_ceiling"] = r["train_top1"][0] / CEILING[s[0]]
    out["scenarios"][s] = r

done = {s: v for s, v in out["scenarios"].items() if v["status"] == "complete"}
for strategy in "AB":
    cand = {s: v for s, v in done.items() if s.startswith(strategy)}
    if not cand:
        continue
    best = max(cand, key=lambda s: cand[s]["train_top1"][0])
    tr1, te1 = cand[best]["train_top1"][0], cand[best]["test_accuracy"][0]
    if tr1 >= 0.8 and te1 <= 0.2:
        verdict = "generalization gap dominates (overfitting or train/test shift)"
    elif tr1 < 0.5:
        verdict = ("under-fitting or non-discriminable features; train Top-1 is "
                   f"{tr1 / CEILING[strategy]:.0%} of the memorization ceiling")
    else:
        verdict = "both: partial fit of the training data and a large train/test gap"
    out[f"verdict_strategy_{strategy}"] = {
        "best_scenario_by_train_top1": best, "train_top1": tr1, "test_top1": te1, "verdict": verdict,
        "scenarios_included": sorted(cand), "note": "provisional until all three models of the strategy are in"
        if len(cand) < 3 else "all three models included"}

path = ROOT / "results" / "diagnostics" / "phase1_summary.json"
path.write_text(json.dumps(out, indent=1), encoding="utf-8")
for s, v in out["scenarios"].items():
    if v["status"] != "complete":
        print(f"{s:14s} {v['status']}")
        continue
    print(f"{s:14s} train top1 {v['train_top1'][0]:.3f}  macroF1 {v['train_macro_f1_present'][0]:.3f}  "
          f"ev12 {v['train_macro_f1_evaluable12'][0]:.3f}  loss_w {v['train_loss_weighted'][0]:.2f} | "
          f"test top1 {v['test_accuracy'][0]:.3f}  ev12 {v['test_macro_evaluable'][0]:.3f}")
for k in ("verdict_strategy_A", "verdict_strategy_B"):
    if k in out:
        print(k, out[k])
print("written", path)

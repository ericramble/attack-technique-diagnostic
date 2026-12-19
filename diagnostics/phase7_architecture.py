"""Phase 7 architecture comparison (docs/diagnostic_study_plan.md 5.7) for the first-round
deep models, evaluated per section 7, item 21 (leaked test sequences excluded).

    <python with sklearn 1.6> -m diagnostics.phase7_architecture
    (after: python -m experiments.evaluate --exclude-leaked --out results/experiments/summary_leak_excluded.json)

Settings: the cells holding deep runs (current or template features, original labels,
38 or 12 classes) x strategy.
Gate (5.7): a setting qualifies when at least one model's fold-level 95% t interval
(df = 4) of Evaluable-12 Macro-F1 has its lower bound above both the majority-class
model's mean and the uniform random guess's expected value.
  Uniform random guess over K labels, per fold: precision of class e = n_e / N, recall = 1/K,
  so F1_e = 2 (n_e/N)(1/K) / (n_e/N + 1/K); classes absent from the test fold score 0.
  Top-1 of the random guess = 1/K.
Comparison (5.7): each deep model minus random forest, fold-level paired difference of
Evaluable-12 Macro-F1 and Top-1 with 95% t interval; "significantly higher" = lower
bound > 0. Deep minus logistic regression is reported as well (not part of the rule).
Output: results/diagnostics/phase7_architecture.json
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from diagnostics.duplicate_impact import leaked_files
from experiments.evaluate import paired

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results" / "experiments"
DEEP = ("BiLSTM", "Transformer", "Mamba")


def ci(x: np.ndarray) -> list:
    h = stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))
    return [float(x.mean() - h), float(x.mean() + h)]


def random_baseline(cell: str, strategy: str, fx: dict) -> tuple[float, float]:
    """Expected Evaluable-12 Macro-F1 (mean over folds) and Top-1 of a uniform random guess."""
    evaluable = fx["evaluable_techniques"]
    f1s, k = [], None
    for fold in range(5):
        j = RES / cell / f"strategy_{strategy}" / "rf" / "seed42" / f"fold_{fold}.json"
        k = len(json.load(open(j))["label_space"])
        d = pd.read_parquet(j.with_suffix(".parquet"))
        d = d[~d.source_file.isin(leaked_files(fx["strategies"][strategy]["file_fold"], fold))]
        n = len(d)
        per = []
        for e in evaluable:
            p = (d.true == e).sum() / n
            per.append(2 * p / k / (p + 1 / k) if p else 0.0)
        f1s.append(np.mean(per))
    return float(np.mean(f1s)), 1 / k


def main() -> None:
    fx = json.loads((ROOT / "tests" / "fixtures" / "stage2_file_folds.json").read_text())
    folds = pd.read_csv(RES / "fold_level_leak_excluded.csv")
    cells = sorted({c for c in folds[folds.model.isin(DEEP)].cell})
    out = []
    for cell in cells:
        for s in "ab":
            rnd_f1, rnd_top1 = random_baseline(cell, s, fx)
            g = folds[(folds.cell == cell) & (folds.strategy == s)]
            maj = g[g.model == "majority"]
            models = {}
            for m in sorted(set(g.model) - {"majority"}):
                x = g[g.model == m].sort_values("fold")
                models[m] = {"macro_f1_ev12": float(x.macro_f1_ev12.mean()), "ci95": ci(x.macro_f1_ev12.to_numpy()),
                             "top1": float(x.top1.mean()), "top1_ci95": ci(x.top1.to_numpy())}
            bar = max(rnd_f1, float(maj.macro_f1_ev12.mean()))
            above = sorted(m for m, v in models.items() if v["ci95"][0] > bar)
            comps = []
            for d in DEEP:
                for ref in ("rf", "logreg"):
                    for metric in ("macro_f1_ev12", "top1"):
                        r = paired(folds, (cell, s, d), (cell, s, ref), metric)
                        comps.append({"deep": d, "reference": ref, "metric": metric, "mean_diff": r["mean_diff"],
                                      "ci95": r["ci95"], "n_folds": r["n_folds"],
                                      "significantly_higher": bool(r["ci95"][0] > 0),
                                      "significantly_lower": bool(r["ci95"][1] < 0)})
            out.append({"cell": cell, "strategy": s, "random_macro_f1_ev12": rnd_f1, "random_top1": rnd_top1,
                        "majority_macro_f1_ev12": float(maj.macro_f1_ev12.mean()),
                        "majority_top1": float(maj.top1.mean()), "models": models,
                        "gate_models_above_baselines": above, "gate_passed": bool(above), "comparisons": comps})
            print(f"{cell:18s} {s}  random F1 {rnd_f1:.3f}  majority F1 {maj.macro_f1_ev12.mean():.3f}  "
                  f"gate {'PASS' if above else 'fail'} {above}")
            for c in comps:
                if c["reference"] == "rf":
                    print(f"    {c['deep']:11s} - rf  {c['metric']:13s} {c['mean_diff']:+.3f} "
                          f"[{c['ci95'][0]:+.3f}, {c['ci95'][1]:+.3f}]")
    (ROOT / "results" / "diagnostics" / "phase7_architecture.json").write_text(json.dumps(out, indent=1),
                                                                               encoding="utf-8")


if __name__ == "__main__":
    main()

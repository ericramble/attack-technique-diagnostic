"""Label factor (L) of the factorial design on the common attack test set
(docs/diagnostic_study_plan.md 5.6 and section 7, item 16).

    python -m experiments.compare_labels        (after python -m experiments.evaluate)

For every feature, class setting, strategy and model present in all three label
conditions: fold-level paired differences refined_drop - orig and refined_bg - orig of
top1_att and macro_f1_ev12_att, with t 95% intervals (df = folds - 1). Folds where
either side is missing (no evaluable attack sequence) are left out and counted.
Output: results/experiments/label_factor.json
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from experiments.evaluate import paired

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results" / "experiments"


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=RES, type=Path)
    res = ap.parse_args().root
    folds = pd.read_csv(res / "fold_level.csv")
    out = []
    for feature in ("eid", "template"):
        for classes in ("38", "12"):
            for strategy in ("a", "b"):
                for model in sorted(folds.model.unique()):
                    base = (f"{feature}-orig-{classes}", strategy, model)
                    have = {c for c in folds[(folds.strategy == strategy) & (folds.model == model)].cell}
                    for lab in ("refined_drop", "refined_bg"):
                        other = (f"{feature}-{lab}-{classes}", strategy, model)
                        if base[0] not in have or other[0] not in have:
                            continue
                        for metric in ("top1_att", "macro_f1_ev12_att"):
                            r = paired(folds, other, base, metric)
                            g = folds[(folds.cell == other[0]) & (folds.strategy == strategy) & (folds.model == model)]
                            b = folds[(folds.cell == base[0]) & (folds.strategy == strategy) & (folds.model == model)]
                            out.append({"feature": feature, "classes": classes, "strategy": strategy, "model": model,
                                        "labels": lab, "metric": metric, "refined_mean": float(g[metric].mean()),
                                        "orig_mean": float(b[metric].mean()), **{k: r[k] for k in
                                                                                ("n_folds", "mean_diff", "ci95")}})
    (res / "label_factor.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    df = pd.DataFrame(out)
    df["ci"] = df.ci95.map(lambda c: f"[{c[0]:+.3f}, {c[1]:+.3f}]")
    pd.set_option("display.width", 200)
    print(df[["feature", "classes", "strategy", "model", "labels", "metric", "orig_mean", "refined_mean",
              "mean_diff", "ci", "n_folds"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()

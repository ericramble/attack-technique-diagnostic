"""T1546 sensitivity of the L1 parent-technique experiment (docs/diagnostic_study_plan.md
section 7, item 50). No retraining.

    <python with sklearn 1.6> -m diagnostics.t1546_sensitivity

Under L1 only one recording of T1546 keeps sequences, so the parent is barely evaluable.
The saved L1 predictions (results/experiments_dedup, p27 cells and the 38-class cells
collapsed to parents) are re-scored with 10 evaluable parents (T1546 removed): gate
(Nadeau-Bengio, against max(random, majority)) and the fair comparison direct minus
collapsed (Holm over the gated settings x 2 models x 2 metrics), exactly as item 27
otherwise. Also run for the original labels for reference.
Output: results/diagnostics/t1546_sensitivity.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

import diagnostics.parent_technique as pt
from experiments import config as C
from experiments.evaluate import run_metrics
from experiments.stats import holm, nb

ROOT = Path(__file__).resolve().parents[1]
EV10 = [p for p in C.EVALUABLE_PARENTS if p != "T1546"]


def direct_fold_level(cell, s, model):
    rows, k = [], None
    for meta, d in pt.runs(pt.DEDUP, cell, s, model):
        k = len(meta["label_space"])
        rows.append({"fold": meta["fold"], **run_metrics(d, meta["label_space"], EV10),
                     "random": pt.random_f1(d, k, EV10)})
    return pd.DataFrame(rows).groupby("fold").mean(numeric_only=True), k


def main() -> None:
    pt.EV = EV10                     # collapsed_fold_level reads the module-level list
    folds = pd.read_csv(pt.DEDUP / "fold_level.csv")
    out = {"evaluable": EV10}
    for labels in ("refined_drop", "orig"):
        settings, comps = [], []
        for feature in ("template", "eid"):
            for s in "ab":
                cell = f"{feature}-{labels}-p27"
                g = folds[(folds.cell == cell) & (folds.strategy == s)]
                ratio = float((g.n_test / g.n_train).groupby(g.fold).first().mean())
                maj, k = direct_fold_level(cell, s, "majority")
                bar = max(float(maj.random.mean()), float(maj.macro_f1_ev12.mean()))
                models, direct = {}, {}
                for m in ("logreg", "rf"):
                    direct[m], _ = direct_fold_level(cell, s, m)
                    models[m] = nb(direct[m].macro_f1_ev12.to_numpy(), ratio)
                gated = any(v["ci95"][0] > bar for v in models.values())
                settings.append({"cell": cell, "strategy": s, "random": float(maj.random.mean()),
                                 "majority": float(maj.macro_f1_ev12.mean()), "models": models, "gate_passed": gated})
                for m in ("logreg", "rf"):
                    space = json.load(open(next(iter(sorted((pt.DEDUP / cell / f"strategy_{s}" / m).glob("seed*/fold_0.json"))))))["label_space"]
                    coll, _ = pt.collapsed_fold_level(feature, labels, s, m, space)
                    for metric in ("macro_f1_ev12", "top1"):
                        r = nb((direct[m][metric] - coll[metric]).to_numpy(), ratio)
                        comps.append({"cell": cell, "strategy": s, "model": m, "metric": metric, "gated": gated,
                                      "direct_mean": float(direct[m][metric].mean()), "collapsed_mean": float(coll[metric].mean()),
                                      **{f"diff_{a}": v for a, v in r.items()}})
        fam = [c for c in comps if c["gated"]]
        for c, p in zip(fam, holm([c["diff_p"] for c in fam])):
            c["p_holm"] = p
            c["improvement"] = bool(c["diff_mean"] > 0 and p < 0.05)
        out[labels] = {"settings": settings, "comparisons": comps, "family_size": len(fam),
                       "n_improvement": sum(c.get("improvement", False) for c in fam)}
        print(labels, "gates", [(st["cell"], st["strategy"], st["gate_passed"]) for st in settings])
        print("  family", len(fam), "improvements", out[labels]["n_improvement"],
              "min p_holm", round(min((c["p_holm"] for c in fam), default=float("nan")), 3),
              "diff range", round(min(c["diff_mean"] for c in comps), 3), round(max(c["diff_mean"] for c in comps), 3),
              "max upper", round(max(c["diff_ci95"][1] for c in fam), 3) if fam else None)
    (ROOT / "results" / "diagnostics" / "t1546_sensitivity.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

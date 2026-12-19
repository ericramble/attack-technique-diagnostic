"""Check for the rules committed together with their results (docs/diagnostic_study_plan.md
section 7, item 51): item 16 under its plausible alternative.

    <python with sklearn 1.6> -m diagnostics.time_evidence_check

Item 16 compares label conditions on the common attack test set. Alternative: compare
each condition on its own test set (L1 on its attack-only test set, orig on all test
sequences). L1 minus orig, deduplicated runs, both features, 38 and 12 classes, both
strategies, LR and RF, Evaluable-12 Macro-F1 and Top-1; Nadeau-Bengio; Holm over the 32.
Output: results/diagnostics/time_evidence_check.json
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from experiments.stats import holm, nb

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    d = pd.read_csv(ROOT / "results" / "experiments_dedup" / "fold_level.csv")
    items = []
    for f in ("template", "eid"):
        for c in ("38", "12"):
            for s in "ab":
                for m in ("logreg", "rf"):
                    o = d[(d.cell == f"{f}-orig-{c}") & (d.strategy == s) & (d.model == m)].set_index("fold").sort_index()
                    r = d[(d.cell == f"{f}-refined_drop-{c}") & (d.strategy == s) & (d.model == m)].set_index("fold").sort_index()
                    ratio = float((r.n_test / r.n_train).mean())
                    for met in ("macro_f1_ev12", "top1"):
                        items.append({"feature": f, "classes": c, "strategy": s, "model": m, "metric": met,
                                      "orig_own": float(o[met].mean()), "l1_own": float(r[met].mean()),
                                      **nb((r[met] - o[met]).dropna().to_numpy(), ratio)})
    for i, p in zip(items, holm([i["p"] for i in items])):
        i["p_holm"] = p
        i["significant_holm"] = bool(p < 0.05)
    out = {"item16_alternative_own_test_sets": items,
           "n_sig_positive": sum(i["significant_holm"] and i["mean"] > 0 for i in items),
           "n_sig_negative": sum(i["significant_holm"] and i["mean"] < 0 for i in items)}
    (ROOT / "results" / "diagnostics" / "time_evidence_check.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(out["n_sig_positive"], out["n_sig_negative"], round(min(i["mean"] for i in items), 3), round(max(i["mean"] for i in items), 3))


if __name__ == "__main__":
    main()

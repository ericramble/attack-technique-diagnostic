"""Phase 3 validation of the refined labels against the label audit
(docs/diagnostic_study_plan.md 5.3 and section 7, items 4, 9 and 10).

    python -m diagnostics.label_refine_validate

Reference: the 40 rows judged by the human second rater (binary kappa was below 0.60,
so the AI-assisted first-rater judgments are reported only as a description).
Rows judged 無法判斷 are left out. Positive class:
  primary    相關 or 可能相關   (section 5.3)
  secondary  相關 only          (section 7, item 10)
Output: results/diagnostics/label_refine_validation.json
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from diagnostics.label_audit_analyze import wilson

ROOT = Path(__file__).resolve().parents[1]
AUD = ROOT / "results" / "diagnostics" / "label_audit"
BACKGROUND = "__background__"


def scores(rows, positive):
    tp = sum(1 for kept, j in rows if kept and j in positive)
    fp = sum(1 for kept, j in rows if kept and j not in positive)
    fn = sum(1 for kept, j in rows if not kept and j in positive)
    tn = len(rows) - tp - fp - fn
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": tp / (tp + fp) if tp + fp else None, "precision_wilson95": wilson(tp, tp + fp),
            "recall": tp / (tp + fn) if tp + fn else None, "recall_wilson95": wilson(tp, tp + fn),
            "agreement": (tp + tn) / len(rows) if rows else None}


def main() -> None:
    refined = json.loads((ROOT / "data" / "variants" / "labels" / "eid_strategy_a.json").read_text(encoding="utf-8"))["labels"]
    sample = {r["audit_id"]: r for r in csv.DictReader(open(AUD / "sample.csv", encoding="utf-8"))}
    kept = {i: refined[f"a:{r['seq_index']}"] != BACKGROUND for i, r in sample.items()}
    out = {"reference": "human second rater, 40 rows (primary)", "excluded": "無法判斷"}
    for who, fname in (("human_second_rater", "second_rater_judgments.csv"),
                       ("ai_assisted_first_rater_descriptive_only", "first_rater_judgments.csv")):
        judg = {r["audit_id"]: r["judgment"] for r in csv.DictReader(open(AUD / fname, encoding="utf-8"))}
        rows = [(kept[i], j) for i, j in judg.items() if j != "無法判斷"]
        out[who] = {"n": len(rows), "n_kept_by_rule": sum(k for k, _ in rows),
                    "primary_related_or_possibly": scores(rows, {"相關", "可能相關"}),
                    "secondary_related_only": scores(rows, {"相關"})}
    path = ROOT / "results" / "diagnostics" / "label_refine_validation.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()

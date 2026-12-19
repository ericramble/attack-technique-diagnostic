"""Technique-ID residue in the features (docs/diagnostic_study_plan.md section 7, item 47).

    <python with sklearn 1.6> -m diagnostics.tid_residue --data-root build/retrain_data_x

Scans every token of both features and both strategies (all 61 files, original labels)
for an ATT&CK technique ID. Reports the sequences that contain one, their technique, and
whether the ID in the token matches the label (exact or same parent).
Output: results/diagnostics/tid_residue.json
"""
from __future__ import annotations

import argparse
import collections
import json
import re
from pathlib import Path

from experiments import config as C
from experiments.data import load_cell

ROOT = Path(__file__).resolve().parents[1]
TID = re.compile(r"(?i)(?<![0-9a-z])t[0-9]{4}(\.[0-9]{3})?(?![0-9])")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()
    out = {"pattern": TID.pattern, "results": []}
    for feature in C.FEATURES:
        for s in "ab":
            cell = load_cell(feature, "orig", "38", s, a.data_root)
            hits, examples, by_tech = 0, [], collections.Counter()
            match_exact = match_parent = 0
            for sid, f, y, toks in zip(cell.seq_ids, cell.files, cell.labels, cell.tokens):
                found = sorted({m.group(0).upper() for t in toks for m in TID.finditer(t)})
                if not found:
                    continue
                hits += 1
                by_tech[y] += 1
                match_exact += y in found
                match_parent += any(C.parent(x) == C.parent(y) for x in found)
                if len(examples) < 30:
                    tok = next(t for t in toks if TID.search(t))
                    examples.append({"seq_id": sid, "file": f, "label": y, "ids": found, "token": tok[:200]})
            out["results"].append({"feature": feature, "strategy": s, "n_sequences": len(cell.labels),
                                   "n_with_tid": hits, "n_label_exact": match_exact, "n_label_same_parent": match_parent,
                                   "by_label": dict(by_tech.most_common()), "examples": examples})
            print(feature, s, len(cell.labels), hits, match_exact, match_parent)
    (ROOT / "results" / "diagnostics" / "tid_residue.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

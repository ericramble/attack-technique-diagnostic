"""Unseen templates at test time (docs/diagnostic_study_plan.md section 7, item 46).

    <python> -m diagnostics.unseen_templates --data-root build/retrain_data_x

Template features, original labels, deduplicated data, frozen file-level folds. For every
strategy and fold, test tokens absent from the training vocabulary are counted; counts are
summed over the five folds. The 50 most frequent unseen templates per strategy are listed
and classified by fixed regular expressions written before looking at the list:
  residual_identifier  a run-specific value survived masking: long alphanumeric strings
                       mixing letters and digits (>= 6 chars), dotted numeric versions,
                       dates or times, random-looking file names (8+ hex/alnum before an
                       extension), or user/host-like segments not covered by <id>/<user>
  other                everything else (candidate "new behaviour"; the author confirms)
The author then confirms each classification in the output list.
Output: results/diagnostics/unseen_templates.json
"""
from __future__ import annotations

import argparse
import collections
import json
import re
from pathlib import Path

from experiments.data import load_cell

ROOT = Path(__file__).resolve().parents[1]
RULES = {
    "mixed_alnum_string": re.compile(r"(?<![a-z0-9<])(?=[a-z0-9]*[a-z])(?=[a-z0-9]*[0-9])[a-z0-9]{6,}(?![a-z0-9>])"),
    "dotted_version": re.compile(r"\b\d+\.\d+(\.\d+)+\b"),
    "date_or_time": re.compile(r"\b(19|20)\d{2}[-_/]?\d{2}[-_/]?\d{2}\b|\b\d{1,2}:\d{2}(:\d{2})?\b"),
    "random_file_name": re.compile(r"[\\/][a-z0-9_-]{8,}\.(?:tmp|ps1|psm1|bat|exe|dll|log|txt|etl|dat)\b"),
}


def classify(token: str) -> list:
    return [k for k, rx in RULES.items() if rx.search(token)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()
    out = {"rules": {k: v.pattern for k, v in RULES.items()}, "strategies": {}}
    for s in "ab":
        cell = load_cell("template", "orig", "38", s, a.data_root, dedup=True)
        unseen, total_test, total_unseen = collections.Counter(), 0, 0
        files_of = collections.defaultdict(set)
        for k in range(5):
            train_vocab = {t for toks, f in zip(cell.tokens, cell.folds) if f != k for t in toks}
            for toks, f, src in zip(cell.tokens, cell.folds, cell.files):
                if f != k:
                    continue
                for t in toks:
                    total_test += 1
                    if t not in train_vocab:
                        total_unseen += 1
                        unseen[t] += 1
                        files_of[t].add(src)
        top = unseen.most_common(50)
        listed = [{"token": t[:300], "count": n, "n_files": len(files_of[t]), "rules": classify(t),
                   "auto_class": "residual_identifier" if classify(t) else "other"} for t, n in top]
        cls_all = collections.Counter("residual_identifier" if classify(t) else "other" for t in unseen.elements())
        out["strategies"][s] = {"test_tokens": total_test, "unseen_tokens": total_unseen,
                                "unseen_share": total_unseen / total_test, "distinct_unseen": len(unseen),
                                "auto_class_share_all_unseen": {k: v / total_unseen for k, v in cls_all.items()},
                                "top50": listed,
                                "top50_auto_class_share": {k: sum(x["count"] for x in listed if x["auto_class"] == k) /
                                                           sum(x["count"] for x in listed) for k in ("residual_identifier", "other")}}
        print(s, "unseen share", round(total_unseen / total_test, 3), "distinct", len(unseen),
              "auto all", {k: round(v, 3) for k, v in out["strategies"][s]["auto_class_share_all_unseen"].items()},
              "top50", {k: round(v, 3) for k, v in out["strategies"][s]["top50_auto_class_share"].items()})
    (ROOT / "results" / "diagnostics" / "unseen_templates.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

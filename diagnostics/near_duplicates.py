"""Near-duplicate recordings (docs/diagnostic_study_plan.md section 7, item 26).

    python -m diagnostics.near_duplicates --raw-dir <61 raw Mordor files>

Primary: event overlap. An event's identity is its full content (JSON with sorted keys).
For every pair of raw files: shared distinct events / distinct events of the smaller file.
Descriptive: Jaccard similarity of the files' sets of distinct template sequences
(data/variants/template/strategy_{a,b}.pkl), which background activity of a shared lab
environment inflates.
Rule: overlap >= 0.5 -> near-duplicate; 0 < overlap < 0.5 in different folds -> listed,
with the test sequences holding shared events counted for a sensitivity analysis.
The byte-identical pairs of item 19 must show overlap 1.0.
Output: results/diagnostics/near_duplicates.json
"""
from __future__ import annotations

import argparse
import itertools
import json
import pickle
from pathlib import Path

from src.preprocessing.event_iterator import iter_events

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", required=True, type=Path)
    a = ap.parse_args()
    fx = json.loads((ROOT / "tests" / "fixtures" / "stage2_file_folds.json").read_text())
    events, row_keys, row = {}, {}, 0          # file -> set of keys; global row -> key (same order as refine_labels)
    for path in sorted(a.raw_dir.glob("*.json")):
        keys = set()
        for ev in iter_events(path):
            k = json.dumps(ev, sort_keys=True, ensure_ascii=False)
            keys.add(k)
            row_keys[row] = k
            row += 1
        events[path.name] = keys
    template = {s: pickle.load(open(ROOT / "data" / "variants" / "template" / f"strategy_{s}.pkl", "rb")) for s in "ab"}
    seqsets = {s: {} for s in "ab"}
    for s in "ab":
        for x in template[s]:
            seqsets[s].setdefault(x["source_file"], set()).add("\x1f".join(x["tokens"]))
    pairs = []
    for f, g in itertools.combinations(sorted(events), 2):
        shared = events[f] & events[g]
        rec = {"file_a": f, "file_b": g, "n_events_a": len(events[f]), "n_events_b": len(events[g]),
               "n_shared_events": len(shared), "event_overlap": len(shared) / min(len(events[f]), len(events[g]))}
        for s in "ab":
            A, B = seqsets[s].get(f, set()), seqsets[s].get(g, set())
            rec[f"template_jaccard_{s}"] = len(A & B) / len(A | B) if A | B else 0.0
            ff = fx["strategies"][s]["file_fold"]
            rec[f"same_fold_{s}"] = ff[f] == ff[g]
        if shared:
            for s in "ab":                  # test sequences that hold a shared event
                rec[f"sequences_with_shared_events_{s}"] = sorted(
                    x["seq_id"] for x in template[s] if x["source_file"] in (f, g)
                    and any(row_keys[r] in shared for r in x["raw_rows"]))
        pairs.append(rec)
    near = [p for p in pairs if p["event_overlap"] >= 0.5]
    partial = [p for p in pairs if 0 < p["event_overlap"] < 0.5]
    out = {"n_files": len(events), "n_pairs": len(pairs), "near_duplicates": near, "partial_overlaps": partial,
           "top_template_jaccard": {s: sorted(({k: p[k] for k in ("file_a", "file_b", f"template_jaccard_{s}",
                                                                     "event_overlap")} for p in pairs),
                                              key=lambda r: -r[f"template_jaccard_{s}"])[:15] for s in "ab"}}
    (ROOT / "results" / "diagnostics" / "near_duplicates.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("pairs", len(pairs), "| overlap >= 0.5:", len(near), "| partial:", len(partial))
    for p in near + partial:
        print(f"  {p['event_overlap']:.3f} shared {p['n_shared_events']:6d}  same fold a/b {p['same_fold_a']}/"
              f"{p['same_fold_b']}  {p['file_a']}  ~  {p['file_b']}")
    for s in "ab":
        print(s, "highest template Jaccard:")
        for r in out["top_template_jaccard"][s][:8]:
            print(f"  {r[f'template_jaccard_{s}']:.3f} (event overlap {r['event_overlap']:.3f})  {r['file_a']}  ~  {r['file_b']}")


if __name__ == "__main__":
    main()

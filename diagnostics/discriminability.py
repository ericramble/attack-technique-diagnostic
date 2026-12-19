"""Phase 5: discriminability of a token representation, measured before any training
(docs/diagnostic_study_plan.md 5.5). Compares the current (Event ID, channel) tokens
with the event-template tokens on exactly the same sequences.

    python diagnostics/discriminability.py --data-root <extracted retrain_data.zip>

Per strategy and feature:
  distinct_tokens, share_sequences_shared_with_another_technique,
  top1_ceiling_memorize_exact_sequence_pooled, top1_ceiling_bag_of_events_pooled
    (as in advisor_diagnostics.py, section A)
  test_token_oov_share   per fold, share of test tokens absent from the fold-local
                         vocabulary (training files only, min count 2), then averaged
  distinct_sequences_per_technique (median)
Output: results/diagnostics/phase5_discriminability.json
"""
from __future__ import annotations

import argparse
import collections
import json
import statistics as st
from pathlib import Path

from experiments.data import build_vocab, load_cell

ROOT = Path(__file__).resolve().parents[1]


def measure(cell) -> dict:
    key2 = collections.defaultdict(collections.Counter)
    bag2 = collections.defaultdict(collections.Counter)
    for toks, lab in zip(cell.tokens, cell.labels):
        k = tuple(toks)
        key2[k][lab] += 1
        bag2[tuple(sorted(collections.Counter(k).items()))][lab] += 1
    n = len(cell.labels)
    oov = []
    for fold in range(5):
        tr, te = cell.train_test(fold)
        vocab = build_vocab([cell.tokens[i] for i in tr])
        test_toks = [t for i in te for t in cell.tokens[i]]
        oov.append(sum(t not in vocab for t in test_toks) / max(1, len(test_toks)))
    per_tid = collections.defaultdict(set)
    for toks, lab in zip(cell.tokens, cell.labels):
        per_tid[lab].add(tuple(toks))
    return {
        "n_sequences": n,
        "distinct_tokens": len({t for s in cell.tokens for t in s}),
        "share_sequences_shared_with_another_technique": sum(sum(c.values()) for c in key2.values() if len(c) > 1) / n,
        "top1_ceiling_memorize_exact_sequence_pooled": sum(max(c.values()) for c in key2.values()) / n,
        "top1_ceiling_bag_of_events_pooled": sum(max(c.values()) for c in bag2.values()) / n,
        "test_token_oov_share_per_fold": oov,
        "test_token_oov_share_mean": sum(oov) / 5,
        "distinct_sequences_per_technique_median": st.median(len(v) for v in per_tid.values()),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()
    out = {}
    for s in "ab":
        for feature in ("eid", "template"):
            for classes in ("38", "12"):
                cell = load_cell(feature, "orig", classes, s, a.data_root)
                out[f"strategy_{s}/{feature}/{classes}"] = m = measure(cell)
                print(f"{s} {feature:8s} {classes}: tokens {m['distinct_tokens']:6d}  shared "
                      f"{m['share_sequences_shared_with_another_technique']:.3f}  ceiling "
                      f"{m['top1_ceiling_memorize_exact_sequence_pooled']:.3f}  bag "
                      f"{m['top1_ceiling_bag_of_events_pooled']:.3f}  OOV {m['test_token_oov_share_mean']:.3f}")
    path = ROOT / "results" / "diagnostics" / "phase5_discriminability.json"
    path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("written", path)


if __name__ == "__main__":
    main()

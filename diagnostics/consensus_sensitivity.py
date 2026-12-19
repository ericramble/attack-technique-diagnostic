"""Sensitivity of the consensus noise estimate to the 3 author-decided rows
(docs/diagnostic_study_plan.md section 7, item 66; descriptive only).

    python -m diagnostics.consensus_sensitivity --data-root build/retrain_data_x

Only the author-decided rows change; the other 37 keep the consensus label (item 63).
Scenarios: all 8 combinations of unrelated / not unrelated for the 3 rows (min and max),
the 3 rows taken from lab member 1, and from lab member 2. Weights as in item 63.
Output: results/diagnostics/label_audit/consensus_sensitivity.json
"""
from __future__ import annotations

import argparse
import collections
import csv
import itertools
import json
import pickle
from pathlib import Path

from statistics import NormalDist

OUT = Path(__file__).resolve().parents[1] / "results" / "diagnostics" / "label_audit"
_Z = NormalDist().inv_cdf(0.975)   # same z as scipy norm.ppf(0.975) in label_audit_analyze.wilson


def wilson(k, n, z=_Z):
    """Same formula as diagnostics.label_audit_analyze.wilson (that module needs scipy)."""
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5 / (1 + z * z / n)
    return [c - h, c + h]

UNREL = "無關"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()
    read = lambda n: {int(r["audit_id"]): r for r in csv.DictReader(open(OUT / n, encoding="utf-8"))}
    h1, h2 = read("second_rater_judgments.csv"), read("third_rater_judgments.csv")
    cons = read("consensus_judgments.csv")
    ids = sorted(cons)
    decided = [i for i in ids if cons[i]["author_decided"] == "True"]

    # weights: identical to diagnostics/consensus_estimate.py
    sample = {int(r["audit_id"]): r for r in csv.DictReader(open(OUT / "sample.csv", encoding="utf-8"))}
    seqs = pickle.load(open(a.data_root / "strategy_a" / "sequences.pkl", "rb"))
    pop = collections.Counter(s["label_technique_id"] for s in seqs)
    n_tid = collections.Counter(r["technique_id"] for r in sample.values())
    w = {i: pop[sample[i]["technique_id"]] / n_tid[sample[i]["technique_id"]] for i in sample}
    grp_n = collections.Counter(sample[i]["group"] for i in sample)
    grp_k = collections.Counter(sample[i]["group"] for i in ids)
    w2 = {i: w[i] * grp_n[sample[i]["group"]] / grp_k[sample[i]["group"]] for i in ids}
    tot = sum(w2.values())

    def est(unrel: dict) -> dict:
        k = sum(unrel[i] for i in ids)
        return {"n_unrelated": k, "share": k / len(ids), "wilson95": wilson(k, len(ids)),
                "weighted_to_strategy_A": sum(w2[i] for i in ids if unrel[i]) / tot}

    base = {i: cons[i]["judgment"] == UNREL for i in ids}
    combos = []
    for bits in itertools.product([False, True], repeat=len(decided)):
        u = dict(base)
        u.update(dict(zip(decided, bits)))
        combos.append(est(u))
    out = {
        "author_decided_ids": decided,
        "author_decided_labels": {str(i): {"consensus": cons[i]["judgment"], "member1": h1[i]["judgment"],
                                           "member2": h2[i]["judgment"]} for i in decided},
        "consensus": est(base),
        "range_all_combinations": {"min": min(combos, key=lambda c: c["n_unrelated"]),
                                   "max": max(combos, key=lambda c: c["n_unrelated"])},
        "decided_rows_from_member1": est({**base, **{i: h1[i]["judgment"] == UNREL for i in decided}}),
        "decided_rows_from_member2": est({**base, **{i: h2[i]["judgment"] == UNREL for i in decided}}),
        "consensus_equals_member2_on_all_disagreements": all(
            cons[i]["judgment"] == h2[i]["judgment"] for i in ids if h1[i]["judgment"] != h2[i]["judgment"]),
    }
    (OUT / "consensus_sensitivity.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""Consensus noise estimate on the 40 audit rows (docs/diagnostic_study_plan.md section 7,
item 48).

    <python with scipy> -m diagnostics.consensus_estimate --workbook <completed consensus workbook> --data-root build/retrain_data_x

Rows where the two lab members agreed keep their label; the disagreeing rows take the
consensus label from the completed worksheet (diagnostics/consensus_workbook.py). Reports
the category shares with Wilson 95% intervals, the share weighted to Strategy A (weights as
in item 9), the two members' own estimates for comparison, and how many rows the author
had to decide.
Output: results/diagnostics/label_audit/consensus_summary.json and consensus_judgments.csv
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pickle
from pathlib import Path

from openpyxl import load_workbook

from diagnostics.label_audit_analyze import CATS, OUT, wilson


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workbook", required=True, type=Path)
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()
    read = lambda n: {int(r["audit_id"]): r for r in csv.DictReader(open(OUT / n, encoding="utf-8"))}
    h1, h2 = read("second_rater_judgments.csv"), read("third_rater_judgments.csv")
    ids = sorted(h1)
    rows = list(load_workbook(a.workbook, data_only=True)["分歧條目"].iter_rows(values_only=True))
    head = rows[0]
    ci, ri, ai = head.index("共識判讀"), head.index("共識理由"), head.index("作者裁定 (是／否)")
    cons = {}
    for r in rows[1:]:
        i = int(r[0])
        if r[ci] not in CATS:
            raise SystemExit(f"row {i}: no valid consensus label ({r[ci]!r})")
        if h1[i]["judgment"] == h2[i]["judgment"]:
            raise SystemExit(f"row {i} was not a disagreement")
        cons[i] = {"judgment": r[ci], "reason": r[ri] or "", "author_decided": r[ai] == "是"}
    if set(cons) != {i for i in ids if h1[i]["judgment"] != h2[i]["judgment"]}:
        raise SystemExit("consensus rows do not match the disagreements")
    final = {i: (cons[i]["judgment"] if i in cons else h1[i]["judgment"]) for i in ids}

    sample = {int(r["audit_id"]): r for r in csv.DictReader(open(OUT / "sample.csv", encoding="utf-8"))}
    seqs = pickle.load(open(a.data_root / "strategy_a" / "sequences.pkl", "rb"))
    pop = collections.Counter(s["label_technique_id"] for s in seqs)
    n_tid = collections.Counter(r["technique_id"] for r in sample.values())
    w = {i: pop[sample[i]["technique_id"]] / n_tid[sample[i]["technique_id"]] for i in sample}
    grp_n = collections.Counter(sample[i]["group"] for i in sample)
    grp_k = collections.Counter(sample[i]["group"] for i in ids)
    w2 = {i: w[i] * grp_n[sample[i]["group"]] / grp_k[sample[i]["group"]] for i in ids}
    tot = sum(w2.values())

    def est(jd):
        c = collections.Counter(jd[i] for i in ids)
        return {"unweighted": {k: {"n": c[k], "share": c[k] / len(ids), "wilson95": wilson(c[k], len(ids))} for k in CATS},
                "weighted_to_strategy_A": {k: sum(w2[i] for i in ids if jd[i] == k) / tot for k in CATS}}

    out = {"n": len(ids), "n_disagreements": len(cons), "n_author_decided": sum(v["author_decided"] for v in cons.values()),
           "consensus": est(final), "member1": est({i: h1[i]["judgment"] for i in ids}),
           "member2": est({i: h2[i]["judgment"] for i in ids}),
           "consensus_changes": {f"{h1[i]['judgment']}|{h2[i]['judgment']}->{cons[i]['judgment']}": 0 for i in cons}}
    ch = collections.Counter(f"{h1[i]['judgment']}|{h2[i]['judgment']}->{cons[i]['judgment']}" for i in cons)
    out["consensus_changes"] = dict(ch.most_common())
    (OUT / "consensus_summary.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    with open(OUT / "consensus_judgments.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["audit_id", "judgment", "source", "author_decided", "reason"])
        for i in ids:
            if i in cons:
                wr.writerow([i, final[i], "consensus", cons[i]["author_decided"], cons[i]["reason"]])
            else:
                wr.writerow([i, final[i], "agreed", False, ""])


if __name__ == "__main__":
    main()

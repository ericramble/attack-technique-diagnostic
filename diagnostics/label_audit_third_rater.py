"""Human-to-human agreement on the 40 label-audit rows (docs/diagnostic_study_plan.md
section 7, items 24 and 33).

    <python with openpyxl and scipy> diagnostics/label_audit_third_rater.py \
        --third <completed workbook of the second lab member> --data-root <retrain data>

Raters on the same 40 rows (results/diagnostics/label_audit/second_rater_ids.csv):
  * first rater: AI-assisted judgments (first_rater_judgments.csv)
  * human 1: first lab member (second_rater_judgments.csv, item 9)
  * human 2: second lab member (this script's input; no AI tool, blind to the others)

Reports, for human 1 versus human 2 (primary) and for the AI-assisted first rater versus
human 2 (descriptive): Cohen's kappa on four categories, binary (無關 versus the rest, with a
bootstrap 95% interval as in label_audit_analyze.py) and binary (相關 versus the rest), raw
agreement with Wilson 95% intervals, and the confusion table. Also human 2's category shares
with Wilson intervals, unweighted and weighted to Strategy A the same way as item 9.
Output: results/diagnostics/label_audit/third_rater_summary.json and third_rater_judgments.csv.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pickle
from pathlib import Path

import numpy as np

from diagnostics.label_audit_analyze import CATS, OUT, kappa, read, wilson


def compare(j1, j2, seed):
    n = len(j1)
    k4, po4 = kappa(j1, j2, CATS)
    b1 = ["無關" if x == "無關" else "其他" for x in j1]
    b2 = ["無關" if x == "無關" else "其他" for x in j2]
    k2, po2 = kappa(b1, b2, ["無關", "其他"])
    rng = np.random.default_rng(seed)
    boot = []
    for _ in range(2000):
        idx = rng.integers(0, n, n)
        kb = kappa([b1[i] for i in idx], [b2[i] for i in idx], ["無關", "其他"])[0]
        if kb == kb:
            boot.append(kb)
    r1 = ["相關" if x == "相關" else "其他" for x in j1]
    r2 = ["相關" if x == "相關" else "其他" for x in j2]
    kr, por = kappa(r1, r2, ["相關", "其他"])
    return {"n": n,
            "kappa_4cat": k4, "agreement_4cat": po4, "agreement_4cat_wilson95": wilson(round(po4 * n), n),
            "kappa_binary_unrelated": k2, "agreement_binary_unrelated": po2,
            "agreement_binary_unrelated_wilson95": wilson(round(po2 * n), n),
            "kappa_binary_unrelated_bootstrap95": [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))],
            "kappa_binary_related": kr, "agreement_binary_related": por,
            "agreement_binary_related_wilson95": wilson(round(por * n), n),
            "confusion_row_by_col": {f"{x}|{y}": c for (x, y), c in sorted(collections.Counter(zip(j1, j2)).items())}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--third", required=True, type=Path)
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()

    ids = [int(r["audit_id"]) for r in csv.DictReader(open(OUT / "second_rater_ids.csv", encoding="utf-8"))]
    third, head = read(a.third)
    if sorted(third) != sorted(ids):
        raise SystemExit("the workbook does not hold exactly the frozen 40 rows")
    h1 = {int(r["audit_id"]): r["judgment"] for r in csv.DictReader(open(OUT / "second_rater_judgments.csv", encoding="utf-8"))}
    ai = {int(r["audit_id"]): r["judgment"] for r in csv.DictReader(open(OUT / "first_rater_judgments.csv", encoding="utf-8"))}
    h1_reason = {int(r["audit_id"]): r["reason"] for r in csv.DictReader(open(OUT / "second_rater_judgments.csv", encoding="utf-8"))}
    same_reason = sum((third[i].get(head[12]) or "") == h1_reason[i] for i in ids)
    if same_reason:
        raise SystemExit(f"{same_reason} reasons are identical to the first lab member's; not an independent rating")

    j3 = [third[i]["judgment"] for i in ids]
    res = {"rows": ids,
           "human1_vs_human2": compare([h1[i] for i in ids], j3, 20261211),
           "ai_assisted_first_vs_human2_descriptive": compare([ai[i] for i in ids], j3, 20261211),
           "ai_assisted_first_vs_human1_reference_item9": compare([ai[i] for i in ids], [h1[i] for i in ids], 20261207)}

    sample = {int(r["audit_id"]): r for r in csv.DictReader(open(OUT / "sample.csv", encoding="utf-8"))}
    seqs = pickle.load(open(a.data_root / "strategy_a" / "sequences.pkl", "rb"))
    pop = collections.Counter(s["label_technique_id"] for s in seqs)
    n_tid = collections.Counter(r["technique_id"] for r in sample.values())
    w = {i: pop[sample[i]["technique_id"]] / n_tid[sample[i]["technique_id"]] for i in sample}
    grp_n = collections.Counter(sample[i]["group"] for i in sample)
    grp_k = collections.Counter(sample[i]["group"] for i in ids)
    w2 = {i: w[i] * grp_n[sample[i]["group"]] / grp_k[sample[i]["group"]] for i in ids}
    tot = sum(w2.values())
    for name, jd in (("human2", dict(zip(ids, j3))), ("human1", h1)):
        c = collections.Counter(jd[i] for i in ids)
        res[f"{name}_estimate"] = {
            "unweighted": {k: {"n": c[k], "share": c[k] / len(ids), "wilson95": wilson(c[k], len(ids))} for k in CATS},
            "weighted_to_strategy_A": {k: sum(w2[i] for i in ids if jd[i] == k) / tot for k in CATS}}

    with open(OUT / "third_rater_judgments.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["audit_id", "judgment", "reason"])
        for i in ids:
            wr.writerow([i, third[i]["judgment"], third[i].get(head[12]) or ""])
    (OUT / "third_rater_summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

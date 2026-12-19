"""Phase 2 analysis: label-noise estimate and inter-rater agreement
(docs/diagnostic_study_plan.md 5.2).

    <python with openpyxl and scipy> diagnostics/label_audit_analyze.py \
        --first <completed full workbook> [--second <completed second-rater workbook>] \
        --data-root <extracted retrain_data.zip>

Reports
  * share of each category (相關 / 可能相關 / 無關 / 無法判斷), overall and per technique,
    with Wilson 95% intervals
  * the same, weighted to Strategy A as a whole (sampling fractions differ by technique:
    weight = sequences of the technique / sampled sequences of the technique)
  * agreement of the "background process" proxy of the preliminary diagnostics with the
    manual judgment
  * Cohen's kappa between raters on the 40 shared rows: four categories, and binary
    (無關 versus the rest)
Output: results/diagnostics/label_audit/audit_summary.json and the two completed
workbooks copied as CSV next to it.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import ntpath
import pickle
from pathlib import Path

import numpy as np
from openpyxl import load_workbook
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "diagnostics" / "label_audit"
CATS = ["相關", "可能相關", "無關", "無法判斷"]
BACKGROUND = {
    "svchost.exe", "system", "conhost.exe", "wmiprvse.exe", "lsass.exe", "services.exe", "runtimebroker.exe",
    "taskhostw.exe", "ctfmon.exe", "backgroundtaskhost.exe", "csrss.exe", "logonui.exe", "sppsvc.exe",
    "trustedinstaller.exe", "compattelrunner.exe", "officeclicktorun.exe", "ngen.exe", "mscorsvw.exe",
    "networkwatcheragent.exe", "searchindexer.exe", "searchprotocolhost.exe", "searchfilterhost.exe", "dns.exe",
    "microsoft.activedirectory.webservices.exe", "sihost.exe", "dllhost.exe", "spoolsv.exe", "smss.exe",
    "wininit.exe", "winlogon.exe", "msmpeng.exe", "tiworker.exe", "sdxhelper.exe", "explorer.exe"}


def wilson(k, n, z=norm.ppf(0.975)):
    if n == 0:
        return [float("nan")] * 2
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [float(c - h), float(c + h)]


def read(path):
    ws = load_workbook(path, read_only=True)["audit"]
    rows = list(ws.iter_rows(values_only=True))
    head = rows[0]
    out = {}
    for r in rows[1:]:
        rec = dict(zip(head, r))
        j = rec[head[11]]
        if j not in CATS:
            raise SystemExit(f"{path}: audit_id {rec['audit_id']} has no valid judgment ({j!r})")
        out[int(rec["audit_id"])] = {**rec, "judgment": j}
    return out, head


def kappa(a, b, cats):
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = collections.Counter(a), collections.Counter(b)
    pe = sum(ca[c] * cb[c] for c in cats) / (n * n)
    return float((po - pe) / (1 - pe)) if pe < 1 else float("nan"), float(po)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--first", required=True, type=Path)
    ap.add_argument("--second", type=Path)
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()

    first, head = read(a.first)
    sample = {int(r["audit_id"]): r for r in csv.DictReader(open(OUT / "sample.csv", encoding="utf-8"))}
    if set(first) != set(sample):
        raise SystemExit("the first-rater workbook does not hold exactly the frozen sample")
    seqs = pickle.load(open(a.data_root / "strategy_a" / "sequences.pkl", "rb"))
    pop = collections.Counter(s["label_technique_id"] for s in seqs)
    n_tid = collections.Counter(r["technique_id"] for r in sample.values())

    res = {"n_judged": len(first), "categories": CATS}
    counts = collections.Counter(r["judgment"] for r in first.values())
    res["overall_unweighted"] = {c: {"n": counts[c], "share": counts[c] / len(first),
                                     "wilson95": wilson(counts[c], len(first))} for c in CATS}
    w = {i: pop[sample[i]["technique_id"]] / n_tid[sample[i]["technique_id"]] for i in first}
    tot = sum(w.values())
    res["overall_weighted_to_strategy_A"] = {c: sum(w[i] for i, r in first.items() if r["judgment"] == c) / tot
                                             for c in CATS}
    per = collections.defaultdict(collections.Counter)
    for i, r in first.items():
        per[sample[i]["technique_id"]][r["judgment"]] += 1
    res["per_technique"] = {t: {"group": next(s["group"] for s in sample.values() if s["technique_id"] == t),
                                "n": sum(c.values()), **{k: c[k] for k in CATS},
                                "unrelated_wilson95": wilson(c["無關"], sum(c.values()))}
                            for t, c in sorted(per.items())}
    for g in ("multi", "single"):
        ids = [i for i in first if sample[i]["group"] == g]
        k = sum(first[i]["judgment"] == "無關" for i in ids)
        res[f"unrelated_{g}"] = {"n": len(ids), "k": k, "share": k / len(ids), "wilson95": wilson(k, len(ids))}

    proxy = {i: ntpath.basename((sample[i]["image"] or "system").lower()) in BACKGROUND for i in first}
    tab = collections.Counter((proxy[i], first[i]["judgment"]) for i in first)
    res["background_proxy_vs_judgment"] = {f"proxy_{'bg' if p else 'non_bg'}": {c: tab[(p, c)] for c in CATS}
                                           for p in (True, False)}

    if a.second:
        second, _ = read(a.second)
        shared = sorted(set(second) & set(first))
        ids = [int(r["audit_id"]) for r in csv.DictReader(open(OUT / "second_rater_ids.csv", encoding="utf-8"))]
        if shared != sorted(ids):
            raise SystemExit("second-rater rows differ from the frozen 40")
        j1 = [first[i]["judgment"] for i in shared]
        j2 = [second[i]["judgment"] for i in shared]
        k4, po4 = kappa(j1, j2, CATS)
        b1 = ["無關" if x == "無關" else "其他" for x in j1]
        b2 = ["無關" if x == "無關" else "其他" for x in j2]
        k2, po2 = kappa(b1, b2, ["無關", "其他"])
        rng = np.random.default_rng(20261207)
        boot = []
        for _ in range(2000):
            idx = rng.integers(0, len(b1), len(b1))
            kb = kappa([b1[i] for i in idx], [b2[i] for i in idx], ["無關", "其他"])[0]
            if kb == kb:
                boot.append(kb)
        r1 = ["相關" if x == "相關" else "其他" for x in j1]
        r2 = ["相關" if x == "相關" else "其他" for x in j2]
        k_rel, po_rel = kappa(r1, r2, ["相關", "其他"])
        res["agreement"] = {"n": len(shared), "kappa_4cat": k4, "agreement_4cat": po4,
                            "kappa_binary_unrelated": k2, "agreement_binary": po2,
                            "kappa_binary_unrelated_bootstrap95": [float(np.percentile(boot, 2.5)),
                                                                   float(np.percentile(boot, 97.5))],
                            "acceptance_rule": "binary kappa >= 0.60 (section 7, item 4)",
                            "accepted": k2 >= 0.60,
                            "confusion_first_by_second": {f"{x}|{y}": n for (x, y), n
                                                          in collections.Counter(zip(j1, j2)).items()},
                            "exploratory_not_preregistered": {
                                "kappa_binary_related": k_rel, "agreement_binary_related": po_rel,
                                "note": "相關 versus the rest; defined after seeing the disagreements"}}
        # Human-only estimate (used when kappa < 0.60). The 40 rows are a random subsample of the
        # 172 within each group, so each row's weight is its sample weight times the group's
        # subsampling factor (120/28 multi, 52/12 single).
        grp_n = collections.Counter(sample[i]["group"] for i in sample)
        grp_k = collections.Counter(sample[i]["group"] for i in shared)
        w2 = {i: w[i] * grp_n[sample[i]["group"]] / grp_k[sample[i]["group"]] for i in shared}
        tot2 = sum(w2.values())
        c2 = collections.Counter(j2)
        res["human_rater_estimate"] = {
            "n": len(shared),
            "unweighted": {c: {"n": c2[c], "share": c2[c] / len(shared), "wilson95": wilson(c2[c], len(shared))}
                           for c in CATS},
            "weighted_to_strategy_A": {c: sum(w2[i] for i in shared if second[i]["judgment"] == c) / tot2
                                       for c in CATS},
            "first_rater_on_same_rows": {c: collections.Counter(j1)[c] for c in CATS}}
        with open(OUT / "second_rater_judgments.csv", "w", newline="", encoding="utf-8") as fh:
            wr = csv.writer(fh)
            wr.writerow(["audit_id", "judgment", "reason"])
            for i in shared:
                wr.writerow([i, second[i]["judgment"], second[i].get(head[12]) or ""])

    with open(OUT / "first_rater_judgments.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["audit_id", "technique_id", "judgment", "reason"])
        for i in sorted(first):
            wr.writerow([i, sample[i]["technique_id"], first[i]["judgment"], first[i].get(head[12]) or ""])
    (OUT / "audit_summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "per_technique"}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()

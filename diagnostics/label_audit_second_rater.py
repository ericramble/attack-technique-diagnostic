"""Phase 2: choose the 40 sequences for the second rater and build a blank copy of
the workbook containing only those rows (docs/diagnostic_study_plan.md 5.2).

    <python with openpyxl> diagnostics/label_audit_second_rater.py

Selection (fixed before any judgment): random, seed 20261206, stratified by group in
proportion to the sample (28 of the 120 multi-source rows, 12 of the 52 single-source
rows). Reads build/label_audit/label_audit_workbook.xlsx as produced by
label_audit_sample.py, before any judgment is entered, and writes
  results/diagnostics/label_audit/second_rater_ids.csv
  build/label_audit/label_audit_second_rater.xlsx   (same columns, judgment columns empty)
"""
from __future__ import annotations

import csv
import random
from copy import copy
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "build" / "label_audit" / "label_audit_workbook.xlsx"
OUT = ROOT / "build" / "label_audit" / "label_audit_second_rater.xlsx"
IDS = ROOT / "results" / "diagnostics" / "label_audit" / "second_rater_ids.csv"
SEED, N_MULTI, N_SINGLE = 20261206, 28, 12

with open(ROOT / "results" / "diagnostics" / "label_audit" / "sample.csv", encoding="utf-8") as fh:
    rows = list(csv.DictReader(fh))
rng = random.Random(SEED)
multi = [r["audit_id"] for r in rows if r["group"] == "multi"]
single = [r["audit_id"] for r in rows if r["group"] == "single"]
chosen = sorted(map(int, rng.sample(multi, N_MULTI) + rng.sample(single, N_SINGLE)))
with open(IDS, "w", newline="", encoding="utf-8") as fh:
    csv.writer(fh).writerows([["audit_id"]] + [[i] for i in chosen])

wb = load_workbook(SRC)
ws = wb["audit"]
judged = [r for r in ws.iter_rows(min_row=2) if r[11].value not in (None, "")]
if judged:
    raise SystemExit("the source workbook already has judgments; build the second-rater copy from a blank one")
keep = set(chosen)
for r in range(ws.max_row, 1, -1):
    if ws.cell(r, 1).value not in keep:
        ws.delete_rows(r)
dv = list(ws.data_validations.dataValidation)
for v in dv:
    v.sqref = copy(v.sqref).__class__(f"L2:L{len(chosen) + 1}")
wb.save(OUT)
print(f"{len(chosen)} rows -> {OUT}; ids -> {IDS}")

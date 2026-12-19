"""Phase 2 (docs/diagnostic_study_plan.md 5.2): draw the label-audit sample and build the
annotation workbook.

    <python with openpyxl> diagnostics/label_audit_sample.py --data-root <extracted retrain_data.zip> \
        [--raw data/raw/mordor]   (default: src/paths.py MORDOR_RAW_DIR)

Sample (fixed by the protocol): Strategy A sequences, stratified by technique;
10 per multi-source technique, 2 per single-source technique (all if fewer),
random seed 20261205. Strategy A is used because each sequence is one process
(ProcessGuid), so it can be traced in the raw log.

Outputs:
  results/diagnostics/label_audit/sample.csv     frozen sample list (commit before judging)
  build/label_audit/label_audit_workbook.xlsx     annotation workbook:
     - "audit": one row per sampled sequence, the process's own events read back
       from the raw Mordor file, and empty judgment columns
     - "file_context": per source file, every process-creation event in time
       order, to locate the attack commands
     - "codebook": the three categories of the protocol
The workbook shows no model predictions.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pickle
import random
import re
from pathlib import Path
from src.paths import MORDOR_RAW_DIR

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
SEED = 20261205
PER_MULTI, PER_SINGLE = 10, 2
FIELDS = ["Image", "ParentImage", "CommandLine", "ParentCommandLine", "TargetObject", "Details",
          "TargetFilename", "DestinationIp", "DestinationPort", "DestinationHostname", "SourceImage",
          "TargetImage", "GrantedAccess", "QueryName", "ImageLoaded", "PipeName", "ScriptBlockText"]
CATEGORIES = ["相關", "可能相關", "無關", "無法判斷"]


def flatten(d, prefix=""):
    """Flatten nested dicts; keep the last path component as the key (schema-agnostic)."""
    out = {}
    for k, v in d.items():
        if isinstance(v, dict):
            out.update(flatten(v, k + "."))
        else:
            out[k.split(".")[-1]] = v
            out[(prefix + k)] = v
    return out


def norm_key(rec, *names):
    low = {k.lower(): v for k, v in rec.items()}
    for n in names:
        for cand in (n.lower(), n.lower().replace("_", "")):
            if cand in low and low[cand] not in (None, ""):
                return low[cand]
    return None


def event_id(rec):
    v = norm_key(rec, "EventID", "event_id", "code")
    try:
        return int(v)
    except (TypeError, ValueError):
        return v


def timestamp(rec):
    return str(norm_key(rec, "UtcTime", "TimeCreated", "@timestamp", "EventTime", "timestamp") or "")


def short(v, n):
    s = re.sub(r"\s+", " ", str(v))
    return s if len(s) <= n else s[:n] + "…"


def describe(rec):
    parts = [f"EID {event_id(rec)}", timestamp(rec)[:23]]
    for f in FIELDS:
        v = norm_key(rec, f)
        if v is not None:
            parts.append(f"{f}={short(v, 300 if 'CommandLine' in f or f == 'ScriptBlockText' else 120)}")
    return " | ".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    ap.add_argument("--raw", default=MORDOR_RAW_DIR, type=Path)
    ap.add_argument("--sample-out", default=ROOT / "results" / "diagnostics" / "label_audit" / "sample.csv", type=Path)
    ap.add_argument("--workbook", default=ROOT / "build" / "label_audit" / "label_audit_workbook.xlsx", type=Path)
    a = ap.parse_args()

    seqs = pickle.load(open(a.data_root / "strategy_a" / "sequences.pkl", "rb"))
    by_tid = collections.defaultdict(list)
    files = collections.defaultdict(set)
    for i, s in enumerate(seqs):
        by_tid[s["label_technique_id"]].append(i)
        files[s["label_technique_id"]].add(s["source_file"])
    rng = random.Random(SEED)
    sample = []
    for tid in sorted(by_tid):
        k = PER_MULTI if len(files[tid]) >= 2 else PER_SINGLE
        idx = sorted(by_tid[tid])
        picked = sorted(rng.sample(idx, min(k, len(idx))))
        sample += [(tid, i, "multi" if len(files[tid]) >= 2 else "single") for i in picked]

    a.sample_out.parent.mkdir(parents=True, exist_ok=True)
    with open(a.sample_out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["audit_id", "technique_id", "group", "seq_index", "source_file", "process_guid", "image", "n_tokens"])
        for n, (tid, i, g) in enumerate(sample, 1):
            s = seqs[i]
            w.writerow([n, tid, g, i, s["source_file"], s["process_guid"], s["metadata"].get("image"), len(s["tokens"])])
    print(f"sample: {len(sample)} sequences -> {a.sample_out}")

    # ---- read raw events per sampled file
    needed = collections.defaultdict(set)
    for tid, i, g in sample:
        needed[seqs[i]["source_file"]].add(str(seqs[i]["process_guid"]).strip("{}").lower())
    events_by_guid, proc_creates = collections.defaultdict(list), collections.defaultdict(list)
    for sf, guids in sorted(needed.items()):
        path = a.raw / sf
        if not path.exists():
            raise SystemExit(f"raw file missing: {path}")
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                low = line.lower()
                hit = [g for g in guids if g and g in low]
                is_create = '"eventid":1,' in low.replace(" ", "") or '"event_id":1,' in low.replace(" ", "")
                if not hit and not is_create:
                    continue
                rec = flatten(json.loads(line))
                if is_create or event_id(rec) == 1:
                    if str(norm_key(rec, "Channel", "channel", "log_name") or "").lower().find("sysmon") >= 0 or event_id(rec) == 1:
                        proc_creates[sf].append((timestamp(rec), norm_key(rec, "Image"), norm_key(rec, "ParentImage"),
                                                 norm_key(rec, "CommandLine")))
                for g in hit:
                    pg = str(norm_key(rec, "ProcessGuid") or "").strip("{}").lower()
                    if pg == g or g in str(norm_key(rec, "SourceProcessGUID", "SourceProcessGuid") or "").lower():
                        events_by_guid[(sf, g)].append(rec)

    # ---- workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "audit"
    head = ["audit_id", "technique_id", "technique_name", "group", "source_file", "process_image", "n_tokens",
            "first_time", "events_found_in_raw", "process_and_parent (EID 1 of this process)", "event_details (up to 25)",
            "判讀 (相關/可能相關/無關/無法判斷)", "依據 (簡述)"]
    ws.append(head)
    for n, (tid, i, g) in enumerate(sample, 1):
        s = seqs[i]
        g_key = (s["source_file"], str(s["process_guid"]).strip("{}").lower())
        evs = sorted(events_by_guid.get(g_key, []), key=timestamp)
        create = next((e for e in evs if event_id(e) == 1), None)
        proc = (f"Image={norm_key(create, 'Image')} | Parent={norm_key(create, 'ParentImage')} | "
                f"Cmd={short(norm_key(create, 'CommandLine'), 400)} | ParentCmd={short(norm_key(create, 'ParentCommandLine'), 300)}"
                if create else "(no process-creation event for this process in the file)")
        seen, details = set(), []
        for e in evs:
            d = describe(e)
            key = re.sub(r"\d{4}-\d\d-\d\d[ T][\d:.]+", "", d)
            if key not in seen:
                seen.add(key)
                details.append(d)
        ws.append([n, tid, s.get("label_technique_name"), g, s["source_file"], s["metadata"].get("image"),
                   len(s["tokens"]), s["metadata"].get("first_timestamp"), len(evs), proc,
                   "\n".join(details[:25]), "", ""])
    widths = [8, 11, 28, 7, 34, 34, 8, 22, 9, 60, 110, 16, 30]
    for col, wdt in zip("ABCDEFGHIJKLM", widths):
        ws.column_dimensions[col].width = wdt
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDEBF7")
    dv = DataValidation(type="list", formula1='"' + ",".join(CATEGORIES) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"L2:L{len(sample) + 1}")
    ws.freeze_panes = "B2"

    ctx = wb.create_sheet("file_context")
    ctx.append(["source_file", "time", "Image", "ParentImage", "CommandLine"])
    for sf in sorted(proc_creates):
        for t, img, par, cmd in sorted(proc_creates[sf], key=lambda r: r[0]):
            ctx.append([sf, t, img, par, short(cmd, 500) if cmd else ""])
    for col, wdt in zip("ABCDE", [40, 24, 45, 45, 120]):
        ctx.column_dimensions[col].width = wdt
    ctx.freeze_panes = "B2"

    cb = wb.create_sheet("codebook")
    for row in [["類別", "定義"],
                ["相關", "序列包含該技術的執行動作或其直接結果"],
                ["可能相關", "屬於攻擊程序樹，或時間上緊鄰攻擊指令，但看不出直接對應技術的動作"],
                ["無關", "與攻擊無關的系統或背景活動"],
                ["無法判斷", "原始日誌中找不到足夠資訊 (例如找不到該程序的事件)；請在「依據」說明"],
                [],
                ["規則", "判讀時不看任何模型預測；先看 audit 表的程序與事件，再到 file_context 表找同檔案的攻擊指令與時間"]]:
        cb.append(row)
    cb.column_dimensions["A"].width = 12
    cb.column_dimensions["B"].width = 90
    a.workbook.parent.mkdir(parents=True, exist_ok=True)
    wb.save(a.workbook)
    found = sum(1 for tid, i, g in sample
                if events_by_guid.get((seqs[i]["source_file"], str(seqs[i]["process_guid"]).strip("{}").lower())))
    print(f"workbook: {a.workbook}; raw events found for {found}/{len(sample)} sampled sequences")


if __name__ == "__main__":
    main()

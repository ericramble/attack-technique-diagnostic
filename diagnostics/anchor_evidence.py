"""Raw-event evidence for the anchors the author could not decide from the review workbook
(docs/diagnostic_study_plan.md section 7, item 24). Lists facts only: no judgment.

    <python> -m diagnostics.anchor_evidence --raw <raw data dir>

For each case it writes build/label_refine/anchor_evidence/<no>_<file>.txt with
  A. every candidate process (anchored or the alternative named in the drafting note):
     image, host, pid, first and last time, event counts by channel and ID, and its events
     except image loads (Sysmon 7, summarized as a module list)
  B. the events in the whole file that record the technique itself (registry Run keys,
     WMI subscriptions, task scheduler, audio), with the process that produced them
  C. all processes on the same host with the same image as a candidate, so alternatives
     can be compared.
"""
from __future__ import annotations

import argparse
import collections
import re
from pathlib import Path

from src.preprocessing.event_iterator import iter_events

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "label_refine" / "anchor_evidence"

CASES = [
    {"no": 33, "file": "empire_persistence_registry_modification_run_keys_standard_user_2020-09-04030609.json",
     "anchored": ["e699-5f51-4601"], "alternatives": ["e68f"],
     "technique": lambda e, s: (e.get("EventID") in (12, 13, 14, 4657) and "\\currentversion\\run" in s)},
    {"no": 48, "file": "empire_wmi_local_event_subscriptions_elevated_user_2020-09-04164306.json",
     "anchored": ["a695-5f52-5501", "a672-5f52-4b01"], "alternatives": [],
     "technique": lambda e, s: (e.get("EventID") in (19, 20, 21) or "wmi-activity" in s.split("|")[0]
                                or re.search(r"eventfilter|eventconsumer|filtertoconsumer", s) is not None)},
    {"no": 49, "file": "msf_record_mic_2020-06-09225055.json",
     "anchored": ["4a2d-5ee0-0104"], "alternatives": [],
     "technique": lambda e, s: ("audiodg" in s or "microphone" in s or "audio" in s)},
    {"no": 61, "file": "schtask_modification_2020-12-1907505969.json",
     "anchored": ["f705-5fdd-a797", "f6d1-5fdd-a497"], "alternatives": [],
     "technique": lambda e, s: ("taskscheduler" in s.split("|")[0] or e.get("EventID") in (4698, 4699, 4700, 4701, 4702)
                                or "\\windows\\system32\\tasks\\" in s or "taskcache" in s)},
]
GUID_FIELDS = ("ProcessGuid", "SourceProcessGuid", "SourceProcessGUID", "TargetProcessGuid", "TargetProcessGUID",
               "ParentProcessGuid")
SHOW = ("ExecutionProcessID", "ProcessID", "ClientProcessId", "CommandLine", "Payload", "ScriptBlockText", "ContextInfo", "ParentImage", "TargetObject", "Details", "EventType", "TargetFilename", "DestinationIp",
        "DestinationPort", "DestinationHostname", "QueryName", "TargetImage", "SourceImage", "GrantedAccess",
        "PipeName", "Operation", "Consumer", "Filter", "Query", "Destination", "Name", "TaskName", "ActionName",
        "UserName", "SubjectUserName", "ObjectName", "EventType", "Message")


def when(e):
    return str(e.get("UtcTime") or e.get("@timestamp") or e.get("TimeCreated") or "")[:23].replace("T", " ")


def frag(g):
    return str(g or "").lower().strip("{}")


def line(e, own=None):
    parts = [when(e), str(e.get("Hostname") or "").split(".")[0], f"{e.get('Channel', '')}:{e.get('EventID')}",
             str(e.get("Image") or e.get("ProcessName") or e.get("NewProcessName") or "").split("\\")[-1]]
    if own is not None:
        parts.append(f"[{own}]")
    shown = 0
    for k in SHOW:
        v = e.get(k)
        if v in (None, "", "-") or k == "EventType" or (k == "Message" and shown)                 or (k == "ExecutionProcessID" and "sysmon" in str(e.get("Channel", "")).lower()):  # Sysmon's own pid
            continue
        parts.append(f"{k}={' '.join(str(v).split())[:300 if k == 'Message' else 220]}")
        shown += k != "Message"
    return " | ".join(parts)


def collapse(ls):
    """Merge runs of lines that differ only in the timestamp: '(xN, until <time>)'."""
    out, prev, n, last = [], None, 0, ""
    for l in ls + [None]:
        key = l.split(" | ", 1)[1] if l else None
        if key is not None and key == prev:
            n, last = n + 1, l[:23]
            continue
        if prev is not None:
            out[-1] += f"   (x{n}, until {last})" if n > 1 else ""
        if l is not None:
            out.append("  " + l)
        prev, n, last = key, 1, (l or "")[:23]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True, type=Path)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for c in CASES:
        ev = list(iter_events(a.raw / c["file"]))
        ev.sort(key=lambda e: str(e.get("@timestamp") or e.get("TimeCreated") or when(e)))  # log order; Sysmon 22 UtcTime can precede the process
        procs = collections.defaultdict(list)  # ProcessGuid -> its own events
        for e in ev:
            procs[frag(e.get("ProcessGuid") or e.get("SourceProcessGuid") or e.get("SourceProcessGUID"))].append(e)

        def match(f):
            return [g for g in procs if g and f in g]

        lines = [f"# {c['no']}  {c['file']}  ({len(ev)} events)",
                 "# 事件依記錄順序排列；顯示的時間為事件本身的 UtcTime。連續且只差時間的事件合併為 (xN)。", ""]
        cands = [(f, "錨定") for f in c["anchored"]] + [(f, "未納入的對照") for f in c["alternatives"]]
        images = set()
        lines.append("## A. 候選程序")
        for f, role in cands:
            gs = match(f)
            if not gs:
                lines.append(f"\n### {f} ({role}): 檔案中找不到")
                continue
            for g in gs:
                own = procs[g]
                img = next((str(x.get("Image")) for x in own if x.get("Image")), "?")
                images.add((img.lower(), str(own[0].get("Hostname") or "").lower()))
                cnt = collections.Counter(f"{x.get('Channel', '').split('/')[0].split('-')[-1]}:{x.get('EventID')}" for x in own)
                lines += [f"\n### {f} ({role})  guid={g}",
                          f"image={img}  host={own[0].get('Hostname')}  pid={own[0].get('ProcessId')}  "
                          f"first={min(map(when, own))}  last={max(map(when, own))}  events={len(own)}",
                          "event counts: " + ", ".join(f"{k}={v}" for k, v in cnt.most_common())]
                mods = collections.Counter(str(x.get("ImageLoaded", "")).split("\\")[-1].lower() for x in own if x.get("EventID") == 7)
                if mods:
                    lines.append("loaded modules (Sysmon 7): " + ", ".join(sorted(mods)))
                children = [x for x in ev if x.get("EventID") == 1 and f in frag(x.get("ParentProcessGuid"))]
                for x in children:
                    lines.append("  child: " + line(x))
                lines += collapse([line(x) for x in own if x.get("EventID") != 7])
                targeted = [x for x in ev if x not in own and any(f in frag(x.get(k)) for k in ("TargetProcessGuid", "TargetProcessGUID"))]
                lines += ["  (其他程序對它的動作) " + l.strip() for l in collapse([line(x) for x in targeted])]
        lines += ["", "## B. 整個檔案中記錄此技術本身的事件 (含產生事件的程序 guid)"]
        hits = [e for e in ev if c["technique"](e, " | ".join([str(e.get("Channel", "")).lower()] + [str(v).lower() for v in e.values()]))]
        lines.append("# [ ] 內為產生事件的程序 guid 片段；空白表示該事件本身沒有程序欄位 (例如 Sysmon 19/20/21)。"
                     "PowerShell 與 WMI 記錄的 ExecutionProcessID 是執行該動作的程序 pid，可對照 A、C 節的 pid")
        lines += collapse([line(e, frag(e.get("ProcessGuid") or e.get("SourceProcessGuid"))[9:23]) for e in hits]) or ["(無)"]
        lines += ["", "## C. 同主機、同映像檔的所有程序 (比較用)"]
        for g, own in procs.items():
            img = next((str(x.get("Image")) for x in own if x.get("Image")), "")
            if g and (img.lower(), str(own[0].get("Hostname") or "").lower()) in images:
                cnt = collections.Counter(x.get("EventID") for x in own)
                lines.append(f"{g[9:23]}  {img.split(chr(92))[-1]}  pid={own[0].get('ProcessId')}  first={min(map(when, own))}  "
                             f"last={max(map(when, own))}  events={len(own)}  ids={dict(cnt.most_common(8))}")
        (OUT / f"{c['no']:02d}_{c['file'].replace('.json', '.txt')}").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(c["no"], len(ev), len(hits))


if __name__ == "__main__":
    main()

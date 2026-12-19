"""Data audit of the two Covenant files without any anchor (docs/diagnostic_study_plan.md
section 7, item 49). Facts only.

    <python> -m diagnostics.covenant_audit --raw-dir <61 raw Mordor files>

For covenant_persiststartup and covenant_persistwmi, and for comparison the anchored
Covenant recording of the same day (covenant_psremoting_grunt_2019-12-05): time span,
hosts, events per channel and ID, process images, and every event that could carry the
attack: Sysmon 1 process creations, PowerShell 4103/4104, Sysmon 3 network connections,
file writes to a Startup folder (Sysmon 11), Run-key and WMI-repository registry writes
(Sysmon 12/13), WMI subscription events (Sysmon 19-21, WMI-Activity 5857-5861).
Output: results/diagnostics/covenant_audit.json
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

from src.preprocessing.event_iterator import iter_events

ROOT = Path(__file__).resolve().parents[1]
FILES = ["covenant_persiststartup_2019-12-05044154.json", "covenant_persistwmi_2019-12-05044734.json",
         "covenant_psremoting_grunt_2019-12-05014931.json"]


def when(e):
    return str(e.get("UtcTime") or e.get("@timestamp") or e.get("TimeCreated") or "")[:23].replace("T", " ")


def short(e, keys):
    return {k: str(e.get(k))[:200] for k in keys if e.get(k) not in (None, "", "-")}


def audit(path: Path) -> dict:
    ev = list(iter_events(path))
    ch = collections.Counter(f"{e.get('Channel')}:{e.get('EventID')}" for e in ev)
    hosts = collections.Counter(str(e.get("Hostname") or "").split(".")[0] for e in ev)
    images = collections.Counter(str(e.get("Image") or e.get("ProcessName") or e.get("NewProcessName") or "").split("\\")[-1].lower()
                                 for e in ev)
    times = sorted(t for t in map(when, ev) if t)
    sysmon = lambda e: "sysmon" in str(e.get("Channel", "")).lower()
    eid = lambda e: str(e.get("EventID"))
    keys = ["Hostname", "Image", "CommandLine", "ParentImage", "TargetFilename", "TargetObject", "Details",
            "DestinationIp", "DestinationPort", "Operation", "Consumer", "Filter", "Query", "Destination", "Message"]
    pick = {
        "sysmon1_process_creation": [e for e in ev if sysmon(e) and eid(e) == "1"],
        "security4688_process_creation": [e for e in ev if eid(e) == "4688"],
        "powershell_4103_4104": [e for e in ev if eid(e) in ("4103", "4104")],
        "sysmon3_network": [e for e in ev if sysmon(e) and eid(e) == "3"],
        "startup_folder_writes": [e for e in ev if sysmon(e) and eid(e) == "11" and "startup" in str(e.get("TargetFilename", "")).lower()],
        "run_key_or_wmi_registry": [e for e in ev if sysmon(e) and eid(e) in ("12", "13") and
                                    any(x in str(e.get("TargetObject", "")).lower() for x in ("\\currentversion\\run", "wbem"))],
        "wmi_subscription_events": [e for e in ev if (sysmon(e) and eid(e) in ("19", "20", "21")) or
                                    ("wmi-activity" in str(e.get("Channel", "")).lower() and eid(e) in ("5857", "5858", "5859", "5860", "5861"))],
    }
    return {"file": path.name, "n_events": len(ev), "first": times[0] if times else None, "last": times[-1] if times else None,
            "hosts": dict(hosts.most_common()), "channels": dict(ch.most_common()), "images": dict(images.most_common(40)),
            "evidence_counts": {k: len(v) for k, v in pick.items()},
            "evidence": {k: [{"time": when(e), **short(e, keys)} for e in v[:25]] for k, v in pick.items()}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", required=True, type=Path)
    a = ap.parse_args()
    out = [audit(a.raw_dir / f) for f in FILES]
    for r in out:
        print(r["file"], r["n_events"], r["first"], r["last"], r["hosts"], r["evidence_counts"])
    (ROOT / "results" / "diagnostics" / "covenant_audit.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

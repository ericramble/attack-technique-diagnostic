"""Phase 3 preparation: per-file process listing used to write the anchor table
(docs/diagnostic_study_plan.md 5.3). Reads only the raw logs and the published
Strategy A sequences; never the label-audit judgments.

    <python> -m diagnostics.label_refine_survey \
        --raw-dir "D:/Research Project/paper1-bilstm-transformer-attack-prediction/data/raw" \
        --data-root build/retrain_data_x

Writes build/label_refine/survey/<file>.txt: every process-creation event (Sysmon 1)
with time, host, image, parent and command line; every ProcessGuid that forms a
Strategy A sequence without a creation event in the file; Sysmon 8 (CreateRemoteThread)
edges; and the PowerShell script-block cmdlets per host and PID.
"""
from __future__ import annotations

import argparse
import collections
import ntpath
import pickle
from pathlib import Path

from experiments.templates import _flat, _get
from src.preprocessing.event_iterator import iter_events

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "label_refine" / "survey"


def raw_events(raw_dir: Path):
    """(file name, global row, flattened event) in the order the template build used."""
    row = 0
    for path in sorted(raw_dir.glob("*.json")):
        for ev in iter_events(path):
            yield path.name, row, _flat(ev)
            row += 1


def eid_of(r):
    try:
        return int(_get(r, "EventID", "event_id"))
    except (TypeError, ValueError):
        return -1


def ts_of(r):
    return str(_get(r, "UtcTime", "@timestamp", "TimeCreated") or "")[:23]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", required=True, type=Path)
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()
    seqs = pickle.load(open(a.data_root / "strategy_a" / "sequences.pkl", "rb"))
    seq_guids = collections.defaultdict(collections.Counter)
    for s in seqs:
        seq_guids[s["source_file"]][str(s["process_guid"]).lower()] += len(s["tokens"])
    label = {s["source_file"]: s["label_technique_id"] for s in seqs}

    by_file = collections.defaultdict(lambda: {"create": [], "images": {}, "inject": [], "ps": collections.Counter()})
    for name, row, r in raw_events(a.raw_dir):
        f = by_file[name]
        eid = eid_of(r)
        ch = str(_get(r, "Channel", "log_name") or "").lower()
        g = str(_get(r, "ProcessGuid") or "").lower()
        if g and g not in f["images"]:
            f["images"][g] = (ntpath.basename(str(_get(r, "Image") or "")), str(_get(r, "Hostname", "Computer") or ""),
                              ts_of(r), str(_get(r, "ProcessId") or ""))
        if "sysmon" in ch and eid == 1:
            f["create"].append((ts_of(r), str(_get(r, "Hostname", "Computer") or "").split(".")[0], g,
                                str(_get(r, "ProcessId") or ""), ntpath.basename(str(_get(r, "Image") or "")),
                                ntpath.basename(str(_get(r, "ParentImage") or "")),
                                str(_get(r, "ParentProcessGuid") or "").lower(),
                                " ".join(str(_get(r, "CommandLine") or "").split())[:300]))
        elif "sysmon" in ch and eid == 8:
            f["inject"].append((ts_of(r), ntpath.basename(str(_get(r, "SourceImage") or "")),
                                str(_get(r, "SourceProcessGuid") or "").lower(),
                                ntpath.basename(str(_get(r, "TargetImage") or "")),
                                str(_get(r, "TargetProcessGuid") or "").lower()))
        elif "powershell" in ch and eid == 4104:
            pid = _get(r, "ExecutionProcessID", "process_id")
            txt = " ".join(str(_get(r, "ScriptBlockText") or "").split())[:120]
            f["ps"][(str(_get(r, "Hostname", "Computer") or "").split(".")[0], str(pid), txt)] += 1

    OUT.mkdir(parents=True, exist_ok=True)
    for name, f in sorted(by_file.items()):
        lines = [f"# {name}  label={label.get(name)}  A-sequences={len(seq_guids[name])}", "",
                 "## Sysmon 1 (time | host | guid | pid | image <- parent [parent guid] | command line)"]
        created = set()
        for t, h, g, pid, img, par, pg, cmd in sorted(f["create"]):
            created.add(g)
            mark = "*" if g in seq_guids[name] else " "
            lines.append(f"{mark} {t} | {h} | {g[10:24]} | {pid} | {img} <- {par} [{pg[10:24]}] | {cmd}")
        lines += ["", "## Sequence processes without a creation event (guid | image | host | first time | pid | tokens)"]
        for g, n in seq_guids[name].most_common():
            if g not in created:
                img, h, t, pid = f["images"].get(g, ("?", "?", "?", "?"))
                lines.append(f"  {g[10:24]} | {img} | {h.split('.')[0]} | {t} | {pid} | {n}")
        if f["inject"]:
            lines += ["", "## Sysmon 8 (time | source [guid] -> target [guid])"]
            lines += [f"  {t} | {si} [{sg[10:24]}] -> {ti} [{tg[10:24]}]" for t, si, sg, ti, tg in f["inject"]]
        if f["ps"]:
            lines += ["", "## PowerShell 4104 (host | pid | count | script block start), first 25"]
            lines += [f"  {h} | {pid} | {n} | {txt}" for (h, pid, txt), n in f["ps"].most_common(25)]
        (OUT / (name[:-5] + ".txt")).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(by_file)} files -> {OUT}")


if __name__ == "__main__":
    main()

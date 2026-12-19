"""Phase 3 label refinement: command anchoring + process-tree propagation
(docs/diagnostic_study_plan.md 5.3 and section 7, items 11-14).

    .venv/Scripts/python.exe -m experiments.refine_labels \
        --raw-dir "D:/Research Project/paper1-bilstm-transformer-attack-prediction/data/raw" \
        --data-root build/retrain_data_x

Inputs: experiments/label_anchors.json (hand-written anchor table), the 61 raw files,
the published sequences (strategy_{a,b}/sequences.pkl) and the template variant
(data/variants/template/strategy_{a,b}.pkl, for the raw rows of each sequence).
Output: data/variants/labels/{eid,template}_strategy_{a,b}.json (not in git; rebuilt
from the anchor table) and results/diagnostics/label_refine_report.json. Sequence membership never changes; only the
label of a sequence outside the attack process tree becomes __background__.
"""
from __future__ import annotations

import argparse
import collections
import json
import pickle
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

from experiments.config import BACKGROUND
from experiments.templates import _flat, _get
from src.preprocessing.event_iterator import iter_events

ROOT = Path(__file__).resolve().parents[1]
ANCHORS = ROOT / "experiments" / "label_anchors.json"
OUT = ROOT / "data" / "variants" / "labels"
PID_LEAD = timedelta(seconds=5)       # a PID may be seen up to 5 s before its first Sysmon event


def short_host(h) -> str:
    return str(h or "").split(".")[0].lower()


def guid(v) -> str:
    return str(v or "").strip().lower()


def parse_ts(r) -> Optional[datetime]:
    v = _get(r, "UtcTime", "@timestamp")
    if v is None:
        return None
    s = str(v).replace("T", " ").replace("Z", "")[:23]
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    return None


def parse_pid(v) -> Optional[int]:
    if v in (None, "", "-"):
        return None
    try:
        s = str(v).strip()
        return int(s, 16) if s.lower().startswith("0x") else int(s)
    except ValueError:
        return None


def event_id(r) -> int:
    try:
        return int(_get(r, "EventID", "event_id"))
    except (TypeError, ValueError):
        return -1


class FileIndex:
    """Process facts of one raw file."""

    def __init__(self) -> None:
        self.cmd: Dict[str, List[Tuple[str, str]]] = collections.defaultdict(list)   # guid -> [(host, cmdline)]
        self.children: Dict[str, Set[str]] = collections.defaultdict(set)
        self.inject: Dict[str, Set[str]] = collections.defaultdict(set)
        self.host: Dict[str, str] = {}
        self.pid_seen: Dict[Tuple[str, int], Dict[str, datetime]] = collections.defaultdict(dict)  # -> guid: first ts
        self.rows: Dict[int, Tuple[str, Optional[int], Optional[datetime]]] = {}  # row -> (host, pid, ts), no-guid events

    def see_pid(self, host: str, pid: Optional[int], g: str, ts: Optional[datetime]) -> None:
        if pid is None or not g or ts is None:
            return
        d = self.pid_seen[(host, pid)]
        if g not in d or ts < d[g]:
            d[g] = ts

    def add(self, row: int, r: dict) -> None:
        r = _flat(r)
        eid = event_id(r)
        ch = str(_get(r, "Channel", "log_name") or "").lower()
        host = short_host(_get(r, "Hostname", "Computer", "computer_name"))
        ts = parse_ts(r)
        g = guid(_get(r, "ProcessGuid"))
        if "sysmon" in ch:
            if g:
                self.host.setdefault(g, host)
                self.see_pid(host, parse_pid(r.get("processid")), g, ts)
            if eid == 1:
                pg = guid(_get(r, "ParentProcessGuid"))
                self.cmd[g].append((host, " ".join(str(_get(r, "CommandLine") or "").lower().split())))
                if pg:
                    self.children[pg].add(g)
                    self.host.setdefault(pg, host)
                    self.see_pid(host, parse_pid(_get(r, "ParentProcessId")), pg, ts)
            elif eid == 8:
                s, t = guid(_get(r, "SourceProcessGuid")), guid(_get(r, "TargetProcessGuid"))
                if s and t:
                    self.inject[s].add(t)
                    self.host.setdefault(t, host)
            return
        if "powershell" in ch:
            pid = parse_pid(_get(r, "ExecutionProcessID", "process_id"))
        elif ch == "security":
            pid = parse_pid(_get(r, "NewProcessId")) if eid == 4688 else parse_pid(r.get("processid"))
        else:
            pid = None
        self.rows[row] = (host, pid, ts)

    def owner(self, row: int) -> Optional[str]:
        """Process (guid) of an event without ProcessGuid, via (host, PID) and time."""
        host, pid, ts = self.rows.get(row, ("", None, None))
        if pid is None or ts is None:
            return None
        cands = [(t0, g) for g, t0 in self.pid_seen.get((host, pid), {}).items() if t0 <= ts + PID_LEAD]
        return max(cands)[1] if cands else None


def raw_index(raw_dir: Path) -> Tuple[Dict[str, FileIndex], Dict[int, str]]:
    files: Dict[str, FileIndex] = collections.defaultdict(FileIndex)
    row_file: Dict[int, str] = {}
    row = 0
    for path in sorted(raw_dir.glob("*.json")):
        for ev in iter_events(path):
            files[path.name].add(row, ev)
            row_file[row] = path.name
            row += 1
    return files, row_file


def anchor_guids(spec: dict, fx: FileIndex, all_guids: Iterable[str]) -> Tuple[Set[str], List[dict]]:
    found: Set[str] = set()
    detail = []
    for a in spec["anchors"]:
        want_host = short_host(a.get("host"))
        if a["type"] == "cmd":
            v = " ".join(a["value"].lower().split())
            hit = {g for g, xs in fx.cmd.items() for h, c in xs if v in c and (not want_host or h == want_host)}
        elif a["type"] == "guid":
            v = a["value"].lower()
            hit = {g for g in all_guids if v in g and (not want_host or fx.host.get(g, want_host) == want_host)}
            if len(hit) != 1:
                raise SystemExit(f"guid anchor {a} matches {len(hit)} processes")
        else:
            raise SystemExit(f"unknown anchor type {a}")
        if not hit:
            raise SystemExit(f"anchor {a} matches nothing")
        detail.append({**a, "n_matched": len(hit)})
        found |= hit
    return found, detail


def closure(seeds: Set[str], fx: FileIndex) -> Set[str]:
    tree, todo = set(seeds), list(seeds)
    while todo:
        g = todo.pop()
        for nxt in fx.children.get(g, set()) | fx.inject.get(g, set()):
            if nxt not in tree:
                tree.add(nxt)
                todo.append(nxt)
    return tree


def refine(raw_dir: Path, data_root: Path, anchors: dict):
    files, _ = raw_index(raw_dir)
    published = {s: pickle.load(open(data_root / f"strategy_{s}" / "sequences.pkl", "rb")) for s in "ab"}
    template = {s: pickle.load(open(ROOT / "data" / "variants" / "template" / f"strategy_{s}.pkl", "rb")) for s in "ab"}
    names = {x["source_file"] for x in published["a"]}
    if set(anchors) != names:
        raise SystemExit(f"anchor table files differ from the data: missing {sorted(names - set(anchors))[:3]}, "
                         f"extra {sorted(set(anchors) - names)[:3]}")
    trees, report = {}, {"files": {}}
    for name in sorted(names):
        fx = files[name]
        seq_guids = {guid(x["process_guid"]) for s in "ab" for x in published[s]
                     if x["source_file"] == name and x.get("process_guid")}
        if anchors[name]["technique"] != next(x["label_technique_id"] for x in published["a"] if x["source_file"] == name):
            raise SystemExit(f"{name}: anchor table technique differs from the published label")
        seeds, detail = anchor_guids(anchors[name], fx, seq_guids | set(fx.host))
        trees[name] = closure(seeds, fx)
        report["files"][name] = {"technique": anchors[name]["technique"], "confidence": anchors[name]["confidence"],
                                 "anchors": detail, "n_anchor_processes": len(seeds), "n_tree_processes": len(trees[name])}

    labels = {}
    for s in "ab":
        assert [x["source_file"] for x in published[s]] == [x["source_file"] for x in template[s]]
        out, n_win, n_att, n_rows = {}, 0, 0, 0
        for i, (p, t) in enumerate(zip(published[s], template[s])):
            sid, name = f"{s}:{i}", p["source_file"]
            assert t["seq_id"] == sid
            if p.get("process_guid"):
                inside = guid(p["process_guid"]) in trees[name]
            else:
                n_win += 1
                owners = [files[name].owner(r) for r in t["raw_rows"]]
                n_rows += len(owners)
                n_att += sum(o is not None for o in owners)
                inside = any(o in trees[name] for o in owners if o)
            out[sid] = p["label_technique_id"] if inside else BACKGROUND
        labels[s] = out
        kept = collections.Counter(p["source_file"] for p, (sid, lab) in zip(published[s], out.items()) if lab != BACKGROUND)
        total = collections.Counter(p["source_file"] for p in published[s])
        for name in names:
            report["files"][name][f"strategy_{s}"] = {"kept": kept[name], "total": total[name]}
        report[f"strategy_{s}"] = {"n_sequences": len(out), "n_kept": sum(kept.values()),
                                   "kept_share": sum(kept.values()) / len(out),
                                   "n_time_window_sequences": n_win,
                                   "time_window_event_attribution_rate": (n_att / n_rows) if n_rows else None,
                                   "techniques_with_no_kept_sequence": sorted(
                                       {p["label_technique_id"] for p in published[s]} -
                                       {lab for lab in out.values() if lab != BACKGROUND})}
    return labels, report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", required=True, type=Path)
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()
    anchors = json.loads(ANCHORS.read_text(encoding="utf-8"))["files"]
    labels, report = refine(a.raw_dir, a.data_root, anchors)
    OUT.mkdir(parents=True, exist_ok=True)
    for s, lab in labels.items():
        for feature in ("eid", "template"):
            (OUT / f"{feature}_strategy_{s}.json").write_text(
                json.dumps({"strategy": s, "feature": feature, "background": BACKGROUND, "labels": lab}, indent=0),
                encoding="utf-8")
    (ROOT / "results" / "diagnostics" / "label_refine_report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "files"}, indent=1))


if __name__ == "__main__":
    main()

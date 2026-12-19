"""Unit tests of the phase 3 refinement rules (experiments/refine_labels.py)."""
import pytest

from experiments.refine_labels import FileIndex, anchor_guids, closure

SYS = "Microsoft-Windows-Sysmon/Operational"


def ev(eid, **kw):
    return {"EventID": eid, "Channel": SYS, "Hostname": "WS5.corp.local", "UtcTime": "2020-09-21 23:26:20.000", **kw}


def build():
    fx = FileIndex()
    fx.add(0, ev(1, ProcessGuid="{h-agent-child}", ParentProcessGuid="{h-agent}", ParentProcessId="7456",
                 CommandLine="C:\\windows\\system32\\net.exe user"))
    fx.add(1, ev(1, ProcessGuid="{h-net1}", ParentProcessGuid="{h-agent-child}", CommandLine="net1 user"))
    fx.add(2, ev(1, ProcessGuid="{h-wmi}", ParentProcessGuid="{h-svchost}", CommandLine="wmiprvse.exe -Embedding"))
    fx.add(3, ev(8, SourceProcessGuid="{h-net1}", TargetProcessGuid="{h-notepad}"))
    fx.add(4, ev(10, ProcessGuid="{h-agent}", SourceProcessGuid="{h-agent}", TargetProcessGuid="{h-lsass}"))
    fx.add(5, {"EventID": 4104, "Channel": "Microsoft-Windows-PowerShell/Operational", "Hostname": "WS5.corp.local",
               "UtcTime": "2020-09-21 23:26:25.000", "ExecutionProcessID": 7456, "ScriptBlockText": "x"})
    fx.add(6, {"EventID": 4104, "Channel": "Microsoft-Windows-PowerShell/Operational", "Hostname": "WS5.corp.local",
               "UtcTime": "2020-09-21 23:26:25.000", "ExecutionProcessID": 999, "ScriptBlockText": "x"})
    return fx


def test_descendants_and_injection_targets_join_the_tree_but_not_parents():
    fx = build()
    seeds, _ = anchor_guids({"anchors": [{"type": "cmd", "value": "NET.EXE USER"}]}, fx, set(fx.host))
    assert seeds == {"{h-agent-child}"}
    tree = closure(seeds, fx)
    assert tree == {"{h-agent-child}", "{h-net1}", "{h-notepad}"}      # parent agent and wmiprvse stay out


def test_process_access_does_not_propagate():
    fx = build()
    tree = closure({"{h-agent}"}, fx)
    assert "{h-lsass}" not in tree and "{h-net1}" in tree


def test_guid_anchor_must_be_unique_and_host_filter_applies():
    fx = build()
    seeds, _ = anchor_guids({"anchors": [{"type": "guid", "value": "agent-child", "host": "ws5"}]}, fx, set(fx.host))
    assert seeds == {"{h-agent-child}"}
    with pytest.raises(SystemExit):
        anchor_guids({"anchors": [{"type": "guid", "value": "h-", "host": "ws5"}]}, fx, set(fx.host))
    with pytest.raises(SystemExit):
        anchor_guids({"anchors": [{"type": "cmd", "value": "net1 user", "host": "dc01"}]}, fx, set(fx.host))


def test_powershell_event_is_attributed_by_pid():
    fx = build()
    assert fx.owner(5) == "{h-agent}"          # pid 7456 learned from the child's ParentProcessId
    assert fx.owner(6) is None

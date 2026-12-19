"""Event-template tokens for Windows event logs (docs/diagnostic_study_plan.md 5.5 and
section 7, 2026-12-05 template specification).

event_template(raw_event) -> str maps one raw event (any of the four schemas) to a
token that keeps the event's security meaning and masks values that change from run
to run or identify the environment. Following Drain, DeepLog, LogRobust and Khan et
al. (2024): constant parts are kept, variable parameters are masked or abstracted.
Pure functions only; no state, no vocabulary.
"""
from __future__ import annotations

import ntpath
import re
from typing import Any, Dict, Optional

MAX_CMD_TOKENS = 12          # command-line templates keep the first 12 whitespace tokens
MAX_CMDLETS = 5              # PowerShell script blocks: up to 5 distinct cmdlet names

_GUID = re.compile(r"\{?[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\}?")
_SID = re.compile(r"s-1-[0-9]+(?:-[0-9]+){1,14}")
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IPV6 = re.compile(r"\b(?:[0-9a-f]{1,4}:){2,7}[0-9a-f]{1,4}\b")
_B64 = re.compile(r"(?=[a-z0-9+/]*[0-9+/])[a-z0-9+/]{24,}={0,2}")   # must contain a digit, + or /
_HEX = re.compile(r"\b0x[0-9a-f]+\b|\b[0-9a-f]{8,}\b")
_NUM = re.compile(r"\b\d+\b")
_USERDIR = re.compile(r"(c:\\users\\)[^\\\s\"']+")
_TEMPNAME = re.compile(r"(\\temp\\)[^\\\s\"']+")
_LOCALDOM = re.compile(r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:local|lan|corp|internal)\b")
_TID = re.compile(r"(?<![0-9a-z])t[0-9]{4}(?:\.[0-9]{3})?(?![0-9])")   # ATT&CK IDs in names (item 47)
_CMDLET = re.compile(r"\b(?:get|set|new|remove|add|invoke|start|stop|out|import|export|convertto|convertfrom|"
                     r"write|read|test|enable|disable|register|copy|move|select|where|foreach)-[a-z][a-z0-9]+")


def mask(text: Any) -> str:
    """Lower-case and mask run-specific values (order matters: GUID before hex, etc.)."""
    s = str(text).lower()
    s = _TID.sub("<tid>", s)
    s = _GUID.sub("<guid>", s)
    s = _SID.sub("<sid>", s)
    s = _IPV4.sub("<ip>", s)
    s = _IPV6.sub("<ip>", s)
    s = _USERDIR.sub(r"\1<user>", s)
    s = _TEMPNAME.sub(r"\1<tmp>", s)
    s = _LOCALDOM.sub("<domain>", s)
    s = _B64.sub("<b64>", s)
    s = _HEX.sub("<hex>", s)
    s = _NUM.sub("<num>", s)
    return re.sub(r"\s+", " ", s).strip()


def mask_identifiers(token: str, pattern: Optional["re.Pattern[str]"]) -> str:
    """Replace host and account names seen in the corpus (built by the caller) with <id>."""
    return pattern.sub("<id>", token) if pattern is not None else token


def identifier_pattern(names) -> Optional["re.Pattern[str]"]:
    names = sorted({n.lower() for n in names if n and len(n) >= 3}, key=len, reverse=True)
    if not names:
        return None
    return re.compile(r"(?<![a-z0-9_])(?:" + "|".join(map(re.escape, names)) + r")(?![a-z0-9_])")


def base(path: Any) -> str:
    """Executable or file name only, lower case; '' if absent."""
    if path in (None, "", "-"):
        return ""
    return mask(ntpath.basename(str(path).strip().strip('"')))


def cmd_template(cmd: Any) -> str:
    if cmd in (None, "", "-"):
        return ""
    toks = mask(cmd).split(" ")
    if toks:
        toks[0] = ntpath.basename(toks[0].strip('"'))
    return " ".join(toks[:MAX_CMD_TOKENS])


def dir_class(path: Any) -> str:
    p = str(path or "").lower()
    for key, name in (("\\windows\\system32", "system32"), ("\\windows\\syswow64", "syswow64"),
                      ("\\windows\\temp", "wintemp"), ("\\appdata\\local\\temp", "usertemp"),
                      ("\\appdata", "appdata"), ("\\users\\public", "public"), ("\\users\\", "userdir"),
                      ("\\programdata", "programdata"), ("\\program files", "programfiles"),
                      ("\\windows\\", "windows"), ("\\\\", "unc")):
        if key in p:
            return name
    return "other" if p else ""


def ext(path: Any) -> str:
    name = ntpath.basename(str(path or "")).lower()
    return name.rsplit(".", 1)[1][:8] if "." in name else ""


def reg_key(key: Any, depth: int = 3) -> str:
    s = mask(key or "")
    for hive, short in (("hkey_local_machine", "hklm"), ("hkey_current_user", "hkcu"), ("hkey_users", "hku"),
                        ("\\registry\\machine", "hklm"), ("\\registry\\user", "hku")):
        if s.startswith(hive):
            s = short + s[len(hive):]
    parts = [p for p in s.split("\\") if p]
    if parts and parts[0] == "hku" and len(parts) > 1:
        parts[1] = "<sid>"                      # per-user hive: drop the user
    return "\\".join(parts[:depth + 1])


def port_class(port: Any) -> str:
    try:
        p = int(port)
    except (TypeError, ValueError):
        return ""
    known = {22, 53, 80, 88, 135, 139, 389, 443, 445, 636, 1433, 3268, 3389, 5985, 5986, 8080}
    return str(p) if p in known else ("eph" if p >= 49152 else "other")


def _flat(d: Dict[str, Any], out: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    out = {} if out is None else out
    for k, v in d.items():
        if isinstance(v, dict):
            _flat(v, out)
        else:
            out.setdefault(k.lower(), v)
    return out


def _get(r: Dict[str, Any], *names: str):
    for n in names:
        v = r.get(n.lower())
        if v not in (None, "", "-"):
            return v
    return None


def event_template(raw: Dict[str, Any]) -> str:
    """Template token of one raw event; ATT&CK technique IDs anywhere in it become <tid>
    (docs/diagnostic_study_plan.md section 7, item 47: Atomic-style file names such as
    t1055.dll or t1218.003_uacbypass.inf would otherwise carry the label)."""
    return _TID.sub("<tid>", _event_template(raw))


def _event_template(raw: Dict[str, Any]) -> str:
    r = _flat(raw)
    eid = _get(r, "EventID", "event_id")
    try:
        eid = int(eid)
    except (TypeError, ValueError):
        eid = -1
    ch = str(_get(r, "Channel", "log_name") or "").lower()
    img = base(_get(r, "Image"))

    if "sysmon" in ch:
        if eid == 1:
            return f"S1|{img}|{base(_get(r, 'ParentImage'))}|{cmd_template(_get(r, 'CommandLine'))}"
        if eid == 3:
            out = str(_get(r, "Initiated") or "").lower()
            return f"S3|{img}|{'out' if out == 'true' else 'in' if out == 'false' else ''}|" \
                   f"{port_class(_get(r, 'DestinationPort'))}"
        if eid in (2, 11, 23, 26):
            tf = _get(r, "TargetFilename")
            return f"S{eid}|{img}|{dir_class(tf)}|{ext(tf)}"
        if eid == 7:
            return f"S7|{img}|{base(_get(r, 'ImageLoaded'))}"
        if eid in (8, 10):
            return f"S{eid}|{base(_get(r, 'SourceImage'))}|{base(_get(r, 'TargetImage'))}|" \
                   f"{str(_get(r, 'GrantedAccess') or '').lower()}"
        if eid in (12, 13, 14):
            return f"S{eid}|{img}|{mask(_get(r, 'EventType') or '')}|{reg_key(_get(r, 'TargetObject'))}"
        if eid in (17, 18):
            return f"S{eid}|{img}|{mask(_get(r, 'PipeName') or '')}"
        if eid == 22:
            q = mask(_get(r, "QueryName") or "")
            q = ".".join(q.split(".")[-2:]) if "<domain>" not in q else "<domain>"
            return f"S22|{img}|{q}"
        return f"S{eid}|{img}"

    if ch == "security":
        proc = base(_get(r, "ProcessName", "NewProcessName", "Application"))
        if eid == 4688:
            return f"4688|{base(_get(r, 'NewProcessName'))}|{base(_get(r, 'ParentProcessName'))}|" \
                   f"{cmd_template(_get(r, 'CommandLine'))}"
        if eid in (4656, 4658, 4661, 4663, 4690):
            on = _get(r, "ObjectName")
            target = reg_key(on) if str(on or "").lower().startswith("\\registry") else \
                f"{dir_class(on)}:{ext(on)}" if on else ""
            return f"{eid}|{proc}|{mask(_get(r, 'ObjectType') or '')}|{target}"
        if eid in (4624, 4625, 4634, 4627):
            return f"{eid}|logon{_get(r, 'LogonType') or ''}"
        if eid == 5145:
            return f"5145|{mask(_get(r, 'ShareName') or '')}|{ext(_get(r, 'RelativeTargetName'))}"
        if eid in (5154, 5156, 5158):
            direction = mask(_get(r, "Direction") or "")
            return f"{eid}|{proc}|{direction}|{port_class(_get(r, 'DestPort'))}"
        if eid in (4673, 4674, 4703):
            return f"{eid}|{proc}|{mask(_get(r, 'PrivilegeList', 'EnabledPrivilegeList') or '')[:60]}"
        return f"{eid}|security|{proc}"

    if "powershell" in ch:
        if eid == 4104:
            sb = str(_get(r, "ScriptBlockText") or "").lower()
            cmdlets = sorted(set(_CMDLET.findall(sb)))[:MAX_CMDLETS]
            return f"P4104|{','.join(cmdlets)}"
        if eid == 4103:
            m = re.search(r"commandinvocation\(([^)]+)\)", str(_get(r, "Payload", "Message") or "").lower())
            return f"P4103|{m.group(1) if m else ''}"
        return f"P{eid}"

    return f"{eid}|{ch.split('/')[0][-40:]}"

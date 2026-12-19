"""Unit tests of the event-template rules (experiments/templates.py)."""
from experiments.templates import (cmd_template, event_template, identifier_pattern, mask, mask_identifiers,
                                   port_class, reg_key)


def test_mask_run_specific_values():
    s = mask(r"C:\Users\pgustavo\AppData\Local\Temp\abc123.ps1 {029F9482-BF96-5F84-0100-000000000400} "
             r"S-1-5-21-2511471446-1103646877-3980648787-1106 10.0.10.106 0x1fffff 4242 dc01.theshire.local")
    assert "pgustavo" not in s and "<user>" in s
    assert "<guid>" in s and "<sid>" in s and "<ip>" in s and "<hex>" in s and "<num>" in s and "<domain>" in s
    assert "\\temp\\<tmp>" in s


def test_command_line_template_keeps_tool_and_flags():
    t = cmd_template(r'"C:\Windows\System32\cmd.exe" /c whoami /priv > C:\Users\bob\out_4711.txt')
    assert t.startswith("cmd.exe /c whoami /priv") and "bob" not in t


def test_sysmon_process_access_keeps_granted_access():
    ev = {"EventID": 10, "Channel": "Microsoft-Windows-Sysmon/Operational",
          "SourceImage": r"C:\Windows\System32\rundll32.exe", "TargetImage": r"C:\Windows\system32\lsass.exe",
          "GrantedAccess": "0x1FFFFF"}
    assert event_template(ev) == "S10|rundll32.exe|lsass.exe|0x1fffff"


def test_nested_schema_is_read():
    ev = {"event_id": 1, "log_name": "Microsoft-Windows-Sysmon/Operational",
          "event_data": {"Image": r"C:\Windows\System32\mshta.exe", "ParentImage": r"C:\Windows\explorer.exe",
                         "CommandLine": "mshta vbscript:Execute(\"x\")"}}
    assert event_template(ev).startswith("S1|mshta.exe|explorer.exe|mshta vbscript:execute")


def test_registry_key_depth_and_user_hive():
    assert reg_key(r"HKU\S-1-5-21-1-2-3-1106\Software\Microsoft\Windows\CurrentVersion\Run\x") == \
        "hku\\<sid>\\software\\microsoft"
    assert reg_key(r"HKLM\SYSTEM\CurrentControlSet\Services\evil\ImagePath") == "hklm\\system\\currentcontrolset\\services"


def test_port_class():
    assert port_class(445) == "445" and port_class(51234) == "eph" and port_class(8443) == "other" and port_class(None) == ""


def test_identifier_masking():
    pat = identifier_pattern({"workstation5", "pgustavo", "ab"})
    assert mask_identifiers(r"S3|net.exe|\\workstation5\c$ pgustavo", pat) == r"S3|net.exe|\\<id>\c$ <id>"
    assert mask_identifiers("svchost.exe", pat) == "svchost.exe"


def test_long_words_are_not_base64():
    assert mask("SeAssignPrimaryTokenPrivilege SeSecurityPrivilege") == "seassignprimarytokenprivilege sesecurityprivilege"
    assert mask("powershell -enc SQBFAFgAIAAoAE4AZQB3AC0ATwBiAGoAZQBjAHQA") == "powershell -enc <b64>"


def test_technique_ids_are_masked():
    # plan section 7, item 47: Atomic-style names carry the label
    assert mask(r"cmstp.exe /s c:\programdata\t1218.003_uacbypass.inf /au") == r"cmstp.exe /s c:\programdata\<tid>_uacbypass.inf /au"
    assert "t1543" not in mask("write-host 't1543.003 test'")
    ev = {"EventID": 7, "Channel": "Microsoft-Windows-Sysmon/Operational",
          "Image": r"C:\Windows\notepad.exe", "ImageLoaded": r"C:\ProgramData\T1055.dll"}
    assert event_template(ev) == "S7|notepad.exe|<tid>.dll"
    assert mask("st1234x") == "st1234x"          # not a standalone ID

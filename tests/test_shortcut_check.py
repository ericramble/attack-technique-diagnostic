"""Executable-name masking of the shortcut check (diagnostics/shortcut_check.py)."""
from diagnostics.shortcut_check import mask_exe


def test_executables_and_system_image_are_masked_behaviour_kept():
    assert mask_exe("S1|powershell.exe|cmd.exe|powershell.exe -nop -enc <b64>") == "S1|<exe>|<exe>|<exe> -nop -enc <b64>"
    assert mask_exe("S3|system|out|445") == "S3|<exe>|out|445"
    assert mask_exe("S7|svchost.exe|amsi.dll") == "S7|<exe>|amsi.dll"
    assert mask_exe("S1|systeminfo.exe|cmd.exe|systeminfo") == "S1|<exe>|<exe>|systeminfo"

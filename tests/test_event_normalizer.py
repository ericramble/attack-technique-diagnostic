# -*- coding: utf-8 -*-
"""B2 event_normalizer unit + sanity tests (Phase 1.3 Step 1.3.26).

覆蓋面:
  - winlogbeat 6.x 3 欄位提升驗證 (ProcessGuid / UtcTime / Image)
  - winlogbeat 6.x 3 欄位皆缺場景 (PowerShell 4103 事件) → top-level 不新增
  - winlogbeat 6.x event_data dict 保留不動 + 非提升欄位 (CommandLine) 不重複至 top-level
  - 其他 3 schema (nxlog_hybrid / otrf_flat_v2 / otrf_flat) no-op 透傳 (deep-equal)
  - 不 mutate input (winlogbeat 6.x + flat 3 schema 皆驗)
  - Schema 範圍外 (ECS 7.x 名 / 任意字串) raise ValueError
  - Mordor 實檔 sanity (4 個 Step 1.3.23 修正後樣本, 含 pytest.skipif)
  - 端到端整合: winlogbeat 6.x Sysmon 1 事件 dispatch + normalize 後
    paper 1 builder 風格 ev.get('ProcessGuid') 可拿到 value (對齊裁示 2)
"""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from src.preprocessing.event_iterator import iter_events
from src.preprocessing.event_normalizer import (
    WINLOGBEAT_PROMOTED_FIELDS,
    _normalize_winlogbeat_6x,
    normalize,
)
from src.preprocessing.schema_dispatcher import (
    SCHEMA_NXLOG_HYBRID,
    SCHEMA_OTRF_FLAT,
    SCHEMA_OTRF_FLAT_V2,
    SCHEMA_WINLOGBEAT_6X,
    dispatch,
)


MORDOR_DIR = Path(r'D:/Research Project/Mamba/mamba-ssm/data/raw/mordor')
SAMPLES = {
    SCHEMA_NXLOG_HYBRID:    'covenant_psremoting_command_2020-08-06115603.json',
    SCHEMA_OTRF_FLAT_V2:    'cmd_bitsadmin_download_psh_script_2020-10-2302365189.json',
    SCHEMA_OTRF_FLAT:       'psh_lsass_memory_dump_comsvcs_2020-10-18T19500924.json',
    SCHEMA_WINLOGBEAT_6X:   'empire_invoke_runas_2019-05-18204300.json',
}


# --------------------------------------------------------------------------- #
# winlogbeat 6.x 3 欄位提升驗證
# --------------------------------------------------------------------------- #
def test_winlogbeat_promote_processguid():
    """Sysmon 1/3/5/7/9/11/12/13/17/18 等事件 event_data 含 ProcessGuid."""
    ev = {
        'event_id': 1,
        'event_data': {'ProcessGuid': '{03ba39f5-6e77-5ce0-0000-001012345678}',
                       'CommandLine': 'cmd.exe /c x'},
    }
    out = normalize(ev, SCHEMA_WINLOGBEAT_6X)
    assert out['ProcessGuid'] == '{03ba39f5-6e77-5ce0-0000-001012345678}'


def test_winlogbeat_promote_utctime():
    """Sysmon 事件 event_data 含 UtcTime."""
    ev = {
        'event_id': 3,
        'event_data': {'UtcTime': '2019-05-07 11:56:15.761'},
    }
    out = normalize(ev, SCHEMA_WINLOGBEAT_6X)
    assert out['UtcTime'] == '2019-05-07 11:56:15.761'


def test_winlogbeat_promote_image():
    """Sysmon 事件 event_data 含 Image."""
    ev = {
        'event_id': 1,
        'event_data': {'Image': 'C:\\Windows\\System32\\cmd.exe'},
    }
    out = normalize(ev, SCHEMA_WINLOGBEAT_6X)
    assert out['Image'] == 'C:\\Windows\\System32\\cmd.exe'


def test_winlogbeat_promote_all_three_at_once():
    """Sysmon 1 通常 3 欄位齊全."""
    ev = {
        'event_id': 1,
        'event_data': {
            'ProcessGuid': '{abc}',
            'UtcTime': '2019-05-18 20:42:59.034',
            'Image': 'C:\\foo.exe',
            'CommandLine': 'foo.exe arg',
        },
    }
    out = normalize(ev, SCHEMA_WINLOGBEAT_6X)
    assert out['ProcessGuid'] == '{abc}'
    assert out['UtcTime'] == '2019-05-18 20:42:59.034'
    assert out['Image'] == 'C:\\foo.exe'


def test_winlogbeat_no_promote_when_all_three_missing():
    """PowerShell 4103 事件: event_data 只有 ContextInfo + Payload, 3 欄位皆缺."""
    ev = {
        'event_id': 4103,
        'event_data': {'ContextInfo': 'severity=info', 'Payload': 'invoke X'},
    }
    out = normalize(ev, SCHEMA_WINLOGBEAT_6X)
    for f in WINLOGBEAT_PROMOTED_FIELDS:
        assert f not in out, f'expected {f!r} not in top-level (PowerShell 4103)'


def test_winlogbeat_no_event_data_dict():
    """event_data 鍵缺失或非 dict → 透傳, 不新增任何 top-level."""
    ev = {'event_id': 5858}  # 子任務 2 揭露 5858 event_data fields=0
    out = normalize(ev, SCHEMA_WINLOGBEAT_6X)
    for f in WINLOGBEAT_PROMOTED_FIELDS:
        assert f not in out


# --------------------------------------------------------------------------- #
# event_data 保留 + 非提升欄位不重複
# --------------------------------------------------------------------------- #
def test_winlogbeat_event_data_preserved():
    """normalize 後 event_data dict 仍存在, 內容完整."""
    ev = {
        'event_id': 1,
        'event_data': {
            'ProcessGuid': '{abc}',
            'CommandLine': 'cmd.exe /c x',
            'Image': 'C:\\foo.exe',
            'ParentProcessGuid': '{def}',
        },
    }
    out = normalize(ev, SCHEMA_WINLOGBEAT_6X)
    assert 'event_data' in out
    assert out['event_data']['ProcessGuid'] == '{abc}'
    assert out['event_data']['CommandLine'] == 'cmd.exe /c x'
    assert out['event_data']['Image'] == 'C:\\foo.exe'
    assert out['event_data']['ParentProcessGuid'] == '{def}'


def test_winlogbeat_commandline_not_promoted_to_toplevel():
    """裁示 1 明定: 不展開 3 欄位之外的 event_data 欄位.

    CommandLine 仍只在 event_data 內, 不重複出現於 top-level.
    """
    ev = {
        'event_id': 1,
        'event_data': {'ProcessGuid': '{abc}', 'CommandLine': 'cmd.exe',
                       'ParentProcessGuid': '{def}'},
    }
    out = normalize(ev, SCHEMA_WINLOGBEAT_6X)
    assert 'CommandLine' not in out
    assert 'ParentProcessGuid' not in out
    assert out['event_data']['CommandLine'] == 'cmd.exe'


# --------------------------------------------------------------------------- #
# 其他 3 schema no-op 透傳
# --------------------------------------------------------------------------- #
def test_nxlog_hybrid_noop():
    """NXLog hybrid 本就 flat, normalize 前後 deep-equal."""
    ev = {
        '@version': '1',
        'EventReceivedTime': '2020-08-06 11:56:07',
        'EventID': 1,
        'Channel': 'Microsoft-Windows-Sysmon/Operational',
        'ProcessGuid': '{49a15388-281e-5f2c-4205-000000000400}',
        'Image': 'C:\\Windows\\System32\\taskhostw.exe',
        'CommandLine': 'taskhostw.exe Install',
        'UtcTime': '2020-08-06 15:56:04.866',
    }
    out = normalize(ev, SCHEMA_NXLOG_HYBRID)
    assert out == ev


def test_otrf_flat_v2_noop():
    ev = {
        '@timestamp': '2020-10-23T02:36:43.542Z',
        'EventID': 4688,
        'Channel': 'Security',
        'CommandLine': 'bitsadmin.exe /transfer',
        'SubjectUserName': 'wardog',
        'NewProcessName': 'C:\\Windows\\System32\\bitsadmin.exe',
    }
    out = normalize(ev, SCHEMA_OTRF_FLAT_V2)
    assert out == ev


def test_otrf_flat_noop():
    ev = {
        'EventID': 4689,
        'Channel': 'Security',
        'SubjectUserName': 'wardog',
        'ProcessName': 'C:\\Windows\\System32\\wbem\\WmiPrvSE.exe',
        'TimeCreated': '2020-10-18T19:50:09.247Z',
    }
    out = normalize(ev, SCHEMA_OTRF_FLAT)
    assert out == ev


# --------------------------------------------------------------------------- #
# 不 mutate input
# --------------------------------------------------------------------------- #
def test_no_mutate_input_winlogbeat():
    ev = {
        'event_id': 1,
        'event_data': {'ProcessGuid': '{abc}', 'CommandLine': 'cmd.exe',
                       'Image': 'foo.exe'},
    }
    snapshot = copy.deepcopy(ev)
    _ = normalize(ev, SCHEMA_WINLOGBEAT_6X)
    assert ev == snapshot, 'normalize 不應 mutate input event'


def test_no_mutate_input_flat_schemas():
    ev = {'EventID': 4688, 'CommandLine': 'foo'}
    snapshot = copy.deepcopy(ev)
    for schema in (SCHEMA_NXLOG_HYBRID, SCHEMA_OTRF_FLAT_V2, SCHEMA_OTRF_FLAT):
        _ = normalize(ev, schema)
        assert ev == snapshot, f'normalize({schema}) 不應 mutate input event'


# --------------------------------------------------------------------------- #
# Schema 範圍外
# --------------------------------------------------------------------------- #
def test_normalize_rejects_non_dict():
    with pytest.raises(ValueError):
        normalize('not a dict', SCHEMA_WINLOGBEAT_6X)  # type: ignore[arg-type]


def test_normalize_rejects_out_of_pool_schema():
    """ECS 7.x 或任意未知 schema 名: fail-fast (B1 應已攔截, B2 為防呆)."""
    with pytest.raises(ValueError):
        normalize({'EventID': 1}, 'ecs_7x')
    with pytest.raises(ValueError):
        normalize({'EventID': 1}, 'unknown_schema')


# --------------------------------------------------------------------------- #
# Mordor 實檔 sanity test (規則 16)
# --------------------------------------------------------------------------- #
@pytest.mark.skipif(
    not MORDOR_DIR.exists(),
    reason=f'Mordor dir not found: {MORDOR_DIR}',
)
def test_real_winlogbeat_dispatch_normalize_sysmon1_has_processguid():
    """端到端 sanity: 找一個 winlogbeat 6.x Sysmon 1 事件 (含 ProcessGuid in
    event_data), dispatch + normalize 後 top-level 有 ProcessGuid (對齊裁示 2).
    """
    path = MORDOR_DIR / SAMPLES[SCHEMA_WINLOGBEAT_6X]
    found = False
    for ev in iter_events(path):
        if ev.get('event_id') != 1:
            continue
        if not isinstance(ev.get('event_data'), dict):
            continue
        if 'ProcessGuid' not in ev['event_data']:
            continue
        schema_name, _projected = dispatch(ev)
        assert schema_name == SCHEMA_WINLOGBEAT_6X
        out = normalize(ev, schema_name)
        assert 'ProcessGuid' in out
        assert out['ProcessGuid'] == ev['event_data']['ProcessGuid']
        # event_data 保留
        assert out['event_data']['ProcessGuid'] == ev['event_data']['ProcessGuid']
        found = True
        break
    assert found, (
        'winlogbeat 6.x 樣本未找到 Sysmon 1 含 ProcessGuid 之事件 — '
        '樣本可能變更 (對齊 Step 1.3.24 子任務 2 揭露)'
    )


@pytest.mark.skipif(
    not MORDOR_DIR.exists(),
    reason=f'Mordor dir not found: {MORDOR_DIR}',
)
@pytest.mark.parametrize('schema_name', [
    SCHEMA_NXLOG_HYBRID,
    SCHEMA_OTRF_FLAT_V2,
    SCHEMA_OTRF_FLAT,
])
def test_real_flat_schema_dispatch_normalize_noop(schema_name):
    """3 個 flat schema 樣本第 1 事件: dispatch 後 normalize 與原 event deep-equal.

    (對齊裁示 1: 其他 3 schema 本就 flat, B2 no-op 透傳.)
    """
    path = MORDOR_DIR / SAMPLES[schema_name]
    ev = next(iter_events(path))
    detected, _ = dispatch(ev)
    assert detected == schema_name
    out = normalize(ev, schema_name)
    assert out == ev


@pytest.mark.skipif(
    not MORDOR_DIR.exists(),
    reason=f'Mordor dir not found: {MORDOR_DIR}',
)
def test_real_winlogbeat_powershell_event_no_promotion():
    """winlogbeat 6.x PowerShell 4103/800 事件 event_data 只有 ContextInfo/Payload
    /param1-3, 3 欄位皆缺, normalize 後 top-level 不應出現 ProcessGuid/UtcTime/Image.
    (對齊 Step 1.3.24 子任務 2.b 統計揭露.)
    """
    path = MORDOR_DIR / SAMPLES[SCHEMA_WINLOGBEAT_6X]
    found = False
    for ev in iter_events(path):
        eid = ev.get('event_id')
        if eid not in (800, 4103):
            continue
        ed = ev.get('event_data')
        if not isinstance(ed, dict):
            continue
        if any(f in ed for f in WINLOGBEAT_PROMOTED_FIELDS):
            continue
        out = normalize(ev, SCHEMA_WINLOGBEAT_6X)
        for f in WINLOGBEAT_PROMOTED_FIELDS:
            assert f not in out, (
                f'PowerShell event (EID={eid}) 不應出現 top-level {f!r}'
            )
        found = True
        break
    assert found, 'winlogbeat 6.x 樣本未找到 PowerShell 800/4103 事件 — 樣本可能變更'

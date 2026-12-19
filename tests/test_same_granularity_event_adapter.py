# -*- coding: utf-8 -*-
"""same_granularity_event_adapter unit + sanity tests (Phase 1.3 Step 1.3.44).

覆蓋面:
  - winlogbeat 6.x 3 個 rename 驗證 (event_id/log_name/host.name 各 1)
  - winlogbeat 6.x Hostname beat.hostname fallback (當 host.name 缺)
  - winlogbeat 6.x 8 欄位端到端完整性 (inline Sysmon 1 event)
  - 3 flat schema no-op 驗證 (NXLog hybrid / OTRF flat v2 / OTRF flat 各 1)
  - 不 mutate input (winlogbeat 6.x + flat schema)
  - 範圍外 schema (ECS 7.x) fail-fast (由上游 dispatch 攔截)
  - Mordor 實檔 sanity (4 個 Step 1.3.23 修正後樣本, 含 pytest.skipif)
  - 端到端 同粒度 baseline builder ev.get(...) 8 個呼叫: 對 winlogbeat 6.x Sysmon 1
    至少 EventID/Channel/Hostname/@timestamp/ProcessGuid/UtcTime/Image 7 個非 None
"""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from src.preprocessing.event_iterator import iter_events
from src.preprocessing.same_granularity_event_adapter import adapt_for_same_granularity_builder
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

# 同粒度 baseline builder load_events_dataframe 的 8 個 top-level 欄位 (Step 1.3.25 驗證)
SAME_GRANULARITY_BUILDER_FIELDS = (
    'EventID', 'Channel', 'ProcessGuid', '@timestamp',
    'UtcTime', 'TimeCreated', 'Hostname', 'Image',
)


def _make_winlogbeat_6x_event(**event_data_extra: object) -> dict:
    """Construct a minimal winlogbeat 6.x event passing dispatcher's rule 2.

    Rule 2: '@metadata' + 'event_id' + 'event_data' top-level keys.
    """
    return {
        '@metadata': {'beat': 'winlogbeat', 'version': '6.7.0'},
        '@timestamp': '2019-05-18T20:42:59.034Z',
        'event_id': 1,
        'log_name': 'Microsoft-Windows-Sysmon/Operational',
        'host': {'name': 'WECserver'},
        'event_data': {
            'ProcessGuid': '{03ba39f5-6e77-5ce0-0000-001000000001}',
            'UtcTime': '2019-05-18 20:42:59.034',
            'Image': 'C:\\Windows\\System32\\cmd.exe',
            **event_data_extra,
        },
    }


# --------------------------------------------------------------------------- #
# 群組 1: winlogbeat 6.x 3 個 rename
# --------------------------------------------------------------------------- #
def test_winlogbeat_rename_event_id_to_EventID():
    ev = _make_winlogbeat_6x_event()
    out = adapt_for_same_granularity_builder(ev)
    assert out['EventID'] == 1
    # 原 event_id 鍵保留 (B2 normalize shallow copy + adapter 僅新增)
    assert out['event_id'] == 1


def test_winlogbeat_rename_log_name_to_Channel():
    ev = _make_winlogbeat_6x_event()
    out = adapt_for_same_granularity_builder(ev)
    assert out['Channel'] == 'Microsoft-Windows-Sysmon/Operational'


def test_winlogbeat_rename_host_name_to_Hostname():
    ev = _make_winlogbeat_6x_event()
    out = adapt_for_same_granularity_builder(ev)
    assert out['Hostname'] == 'WECserver'


def test_winlogbeat_hostname_falls_back_to_beat_hostname():
    """當 host.name 缺時, 用 beat.hostname (Step 1.3.22 揭露兩者皆有)."""
    ev = _make_winlogbeat_6x_event()
    # 移除 host.name, 加 beat.hostname
    del ev['host']
    ev['beat'] = {'hostname': 'beat-fallback-host', 'version': '6.7.0'}
    out = adapt_for_same_granularity_builder(ev)
    assert out['Hostname'] == 'beat-fallback-host'


# --------------------------------------------------------------------------- #
# 群組 2: winlogbeat 6.x 8 欄位端到端完整性
# --------------------------------------------------------------------------- #
def test_winlogbeat_all_eight_same_granularity_fields_via_ev_get():
    """模擬 同粒度 baseline builder 的 8 個 ev.get(...) 呼叫.

    對 winlogbeat 6.x Sysmon 1 event (內容完整, 含 event_data 3 欄位),
    adapt 後 7 個欄位應非 None (TimeCreated 預期 None — winlogbeat 6.x 無此欄位).
    """
    ev = _make_winlogbeat_6x_event()
    out = adapt_for_same_granularity_builder(ev)

    # 7 個必有 (對應 8 欄位中 winlogbeat 6.x 可提供的)
    assert out.get('EventID') == 1
    assert out.get('Channel') == 'Microsoft-Windows-Sysmon/Operational'
    assert out.get('ProcessGuid') == '{03ba39f5-6e77-5ce0-0000-001000000001}'
    assert out.get('@timestamp') == '2019-05-18T20:42:59.034Z'
    assert out.get('UtcTime') == '2019-05-18 20:42:59.034'
    assert out.get('Hostname') == 'WECserver'
    assert out.get('Image') == 'C:\\Windows\\System32\\cmd.exe'

    # 1 個預期 None (winlogbeat 6.x 無 TimeCreated, 同粒度 baseline builder fallback chain 處理)
    assert out.get('TimeCreated') is None


# --------------------------------------------------------------------------- #
# 群組 3: 3 flat schema no-op 驗證
# --------------------------------------------------------------------------- #
def test_nxlog_hybrid_noop():
    """NXLog hybrid 8 欄位本就 top-level, adapt 應 deep-equal raw event."""
    ev = {
        '@version': '1',
        'EventReceivedTime': '2020-08-06 11:56:07',
        'EventID': 1,
        'Channel': 'Microsoft-Windows-Sysmon/Operational',
        'ProcessGuid': '{49a15388-281e-5f2c-4205-000000000400}',
        '@timestamp': '2020-08-06T15:56:07.158Z',
        'UtcTime': '2020-08-06 15:56:04.866',
        'Hostname': 'MORDORDC',
        'Image': 'C:\\Windows\\System32\\taskhostw.exe',
    }
    out = adapt_for_same_granularity_builder(ev)
    assert out == ev


def test_otrf_flat_v2_noop():
    ev = {
        '@timestamp': '2020-10-23T02:36:43.542Z',
        'EventID': 4688,
        'Channel': 'Security',
        'Hostname': 'WORKSTATION5',
        'CommandLine': 'bitsadmin.exe /transfer',
        'SubjectUserName': 'wardog',
    }
    out = adapt_for_same_granularity_builder(ev)
    assert out == ev


def test_otrf_flat_noop():
    ev = {
        'EventID': 4689,
        'Channel': 'Security',
        'Hostname': 'WORKSTATION5',
        'TimeCreated': '2020-10-18T19:50:09.247Z',
        'ProcessName': 'C:\\Windows\\System32\\wbem\\WmiPrvSE.exe',
    }
    out = adapt_for_same_granularity_builder(ev)
    assert out == ev


# --------------------------------------------------------------------------- #
# 群組 4: 不 mutate input
# --------------------------------------------------------------------------- #
def test_no_mutate_input_winlogbeat():
    ev = _make_winlogbeat_6x_event()
    snapshot = copy.deepcopy(ev)
    _ = adapt_for_same_granularity_builder(ev)
    assert ev == snapshot, 'adapt 不應 mutate input winlogbeat 6.x event'
    # 額外: 原 event 不應因 rename 而新增 EventID/Channel/Hostname top-level
    assert 'EventID' not in ev
    assert 'Channel' not in ev
    assert 'Hostname' not in ev


def test_no_mutate_input_flat_schemas():
    ev = {
        '@version': '1',
        'EventReceivedTime': '2020-08-06 11:56:07',
        'EventID': 1,
        'Channel': 'Security',
    }
    snapshot = copy.deepcopy(ev)
    _ = adapt_for_same_granularity_builder(ev)
    assert ev == snapshot, 'adapt 不應 mutate input flat schema event'


# --------------------------------------------------------------------------- #
# 群組 5: UNKNOWN 容錯 (Step 1.3.46 揭露 winlogbeat 6.x system internal events)
# --------------------------------------------------------------------------- #
def test_unknown_event_returns_shallow_copy():
    """無 event_data 的 winlogbeat-like system internal event 應退回 shallow copy.

    對齊 Step 1.3.46 揭露: 部分 winlogbeat 6.x events (EID 5857 service state /
    40961 + 40962 PowerShell engine state / 5858 / 20523 等, 佔 < 2%) 無
    ``event_data`` top-level 鍵, B1 ``dispatch`` 對其 raise ValueError.
    adapter 容錯: 返回 shallow copy, 不 raise. 同粒度 baseline builder 後續用
    ``df[df['EventID'].notna()]`` 自然 drop (與 1.3.38 行為一致, 不貢獻 sequences).
    """
    # 模擬 winlogbeat 6.x system event (有 @metadata + event_id 但無 event_data)
    ev = {
        '@metadata': {'beat': 'winlogbeat'},
        '@timestamp': '2019-05-18T20:42:59Z',
        'event_id': 5857,           # service state event, 無 event_data
        'host': {'name': 'WECserver'},
        'log_name': 'System',
    }
    out = adapt_for_same_granularity_builder(ev)
    assert out is not ev, 'UNKNOWN 容錯應返回新 dict (shallow copy)'
    assert out.get('event_id') == 5857, 'raw event 鍵應保留'
    assert out.get('EventID') is None, 'UNKNOWN 不執行 rename (B1 未識別 winlogbeat 6.x)'


def test_rejects_ecs_7x_via_dispatch_now_returns_shallow_copy():
    """ECS 7.x: B1 dispatch raise ValueError, adapter 容錯返回 shallow copy.

    對齊 Step 1.3.46 對 ECS 7.x 行為的明示: 與 winlogbeat 6.x system internal events
    同樣以「退回 raw event, 由 builder 自然 drop」處理 (因為 ECS 7.x 屬論文 3 範圍,
    paper 2 訓練 pool 外, builder 無相關欄位提取).
    """
    ev = {'winlog': {'event_id': 1}, 'ecs': {'version': '1.0'}}
    out = adapt_for_same_granularity_builder(ev)
    assert isinstance(out, dict)
    assert out.get('EventID') is None
    assert out.get('winlog') == {'event_id': 1}


# --------------------------------------------------------------------------- #
# 群組 6: Mordor 實檔 sanity (規則 16)
# --------------------------------------------------------------------------- #
@pytest.mark.skipif(
    not MORDOR_DIR.exists(),
    reason=f'Mordor dir not found: {MORDOR_DIR}',
)
@pytest.mark.parametrize('schema_name', [
    SCHEMA_NXLOG_HYBRID,
    SCHEMA_OTRF_FLAT_V2,
    SCHEMA_OTRF_FLAT,
    SCHEMA_WINLOGBEAT_6X,
])
def test_real_mordor_sample_adapt_returns_dict(schema_name):
    """4 schema 樣本第 1 事件 adapt 不 raise, 返回 dict."""
    path = MORDOR_DIR / SAMPLES[schema_name]
    ev = next(iter_events(path))
    detected, _ = dispatch(ev)
    assert detected == schema_name
    out = adapt_for_same_granularity_builder(ev)
    assert isinstance(out, dict)


@pytest.mark.skipif(
    not MORDOR_DIR.exists(),
    reason=f'Mordor dir not found: {MORDOR_DIR}',
)
def test_real_winlogbeat_sysmon_event_eventid_not_none():
    """winlogbeat 6.x Sysmon 1 事件 adapt 後 EventID 必須非 None.

    這是 CAV-013 對策的核心驗證: 同粒度 baseline builder 對 winlogbeat 6.x 原本因
    EventID None 而 100% drop, adapt 後應可拿到 value (Step 1.3.38 揭露根因).
    """
    path = MORDOR_DIR / SAMPLES[SCHEMA_WINLOGBEAT_6X]
    found = False
    for ev in iter_events(path):
        if ev.get('event_id') != 1:
            continue
        out = adapt_for_same_granularity_builder(ev)
        assert out.get('EventID') == 1, 'Sysmon 1 event adapt 後 EventID 必須是 1'
        assert out.get('Channel') is not None
        assert out.get('Hostname') is not None
        assert out.get('@timestamp') is not None
        found = True
        break
    assert found, '樣本檔未找到 Sysmon 1 (event_id=1) 事件'


@pytest.mark.skipif(
    not MORDOR_DIR.exists(),
    reason=f'Mordor dir not found: {MORDOR_DIR}',
)
def test_real_flat_schema_eventid_preserved():
    """3 個 flat schema 樣本: adapt 不應丟失原本 top-level EventID/Channel."""
    for schema_name in (SCHEMA_NXLOG_HYBRID, SCHEMA_OTRF_FLAT_V2, SCHEMA_OTRF_FLAT):
        path = MORDOR_DIR / SAMPLES[schema_name]
        ev = next(iter_events(path))
        out = adapt_for_same_granularity_builder(ev)
        # 3 flat schema 樣本第 1 事件 EventID 皆非 None
        assert out.get('EventID') is not None, (
            f'{schema_name}: adapt 後 EventID 不應是 None (flat schema 本就 top-level)'
        )

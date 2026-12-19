# -*- coding: utf-8 -*-
"""B1 schema_dispatcher unit + sanity tests。

覆蓋面:
  - classify_schema 4 schema 各 1 正例 (inline 最小 dict, 不依賴實檔)
  - classify_schema fallback (ECS 7.x + UNKNOWN 都 raise ValueError)
  - project_to_unified_schema 4 schema 各驗 5 統一欄位投影
  - dispatch 整合 (classify + project 一次完成)
  - Mordor 實檔 sanity test (4 個 Step 1.3.22 樣本, 含 pytest.skipif)
"""
from __future__ import annotations

from pathlib import Path

import pytest

from src.preprocessing.event_iterator import iter_events
from src.preprocessing.schema_dispatcher import (
    SCHEMA_NXLOG_HYBRID,
    SCHEMA_OTRF_FLAT,
    SCHEMA_OTRF_FLAT_V2,
    SCHEMA_WINLOGBEAT_6X,
    TRAINING_POOL_SCHEMAS,
    UNIFIED_FIELDS,
    classify_schema,
    dispatch,
    project_to_unified_schema,
)


MORDOR_DIR = Path(r'D:/Research Project/Mamba/mamba-ssm/data/raw/mordor')
SAMPLES = {
    SCHEMA_NXLOG_HYBRID:    'covenant_psremoting_command_2020-08-06115603.json',
    # OTRF_flat_v2: 樣本從 cmd_lsass... 修正為 cmd_bitsadmin... (Step 1.3.23 修正)
    # cmd_lsass 第 1 事件無 @timestamp, survey 全檔分類實際是 OTRF_flat 而非 v2;
    # cmd_bitsadmin 第 1 事件 11 top-keys 含 @timestamp + EventID, 命中規則 5。
    SCHEMA_OTRF_FLAT_V2:    'cmd_bitsadmin_download_psh_script_2020-10-2302365189.json',
    SCHEMA_OTRF_FLAT:       'psh_lsass_memory_dump_comsvcs_2020-10-18T19500924.json',
    SCHEMA_WINLOGBEAT_6X:   'empire_invoke_runas_2019-05-18204300.json',
}


# --------------------------------------------------------------------------- #
# classify_schema — 4 schema 各 1 正例 (inline dict)
# --------------------------------------------------------------------------- #
def test_classify_nxlog_hybrid():
    ev = {
        '@version': '1',
        'EventReceivedTime': '2020-08-06 11:56:07',
        'EventID': 18,
        'Hostname': 'MORDORDC',
        '@timestamp': '2020-08-06T15:56:07.158Z',
    }
    assert classify_schema(ev) == SCHEMA_NXLOG_HYBRID


def test_classify_otrf_flat_v2():
    ev = {
        '@timestamp': '2020-10-18T10:56:18.799',
        'EventID': 5156,
        'TimeCreated': '2020-10-18 10:56:18.799',
        'Channel': 'Security',
    }
    assert classify_schema(ev) == SCHEMA_OTRF_FLAT_V2


def test_classify_otrf_flat():
    ev = {
        'EventID': 4689,
        'TimeCreated': '2020-10-18 07:50:06.220',
        'Channel': 'Security',
        'Hostname': 'WORKSTATION5',
    }
    assert classify_schema(ev) == SCHEMA_OTRF_FLAT


def test_classify_winlogbeat_6x():
    ev = {
        '@metadata': {'beat': 'winlogbeat', 'version': '6.7.0'},
        '@timestamp': '2019-05-18T20:42:59.034Z',
        'event_id': 800,
        'event_data': {'param1': 'foo'},
        'log_name': 'Windows PowerShell',
    }
    assert classify_schema(ev) == SCHEMA_WINLOGBEAT_6X


# --------------------------------------------------------------------------- #
# classify_schema — fallback (ECS 7.x + UNKNOWN)
# --------------------------------------------------------------------------- #
def test_classify_ecs_7x_raises():
    """ECS 7.x (winlog 或 ecs key) 屬論文 3 範圍, 應 raise ValueError。"""
    ev_winlog = {'winlog': {'channel': 'Security'}, '@timestamp': '...'}
    with pytest.raises(ValueError, match='ECS 7.x'):
        classify_schema(ev_winlog)

    ev_ecs = {'ecs': {'version': '1.0'}, '@timestamp': '...'}
    with pytest.raises(ValueError, match='ECS 7.x'):
        classify_schema(ev_ecs)


def test_classify_unknown_raises():
    """4 schema 都不符 (空 dict / 無關欄位) 應 raise ValueError。"""
    with pytest.raises(ValueError, match='none of the 4'):
        classify_schema({})
    with pytest.raises(ValueError, match='none of the 4'):
        classify_schema({'unrelated_key': 'foo'})


def test_classify_rejects_non_dict():
    with pytest.raises(ValueError, match='expects dict'):
        classify_schema('not a dict')  # type: ignore[arg-type]


# --------------------------------------------------------------------------- #
# project_to_unified_schema — 4 schema 各驗 5 統一欄位
# --------------------------------------------------------------------------- #
def test_project_nxlog_hybrid_all_5_fields():
    ev = {
        '@version': '1',
        'EventReceivedTime': '...',
        '@timestamp': '2020-08-06T15:56:07.158Z',
        'EventID': 18,
        'Hostname': 'MORDORDC.theshire.local',
        'Channel': 'Microsoft-Windows-Sysmon/Operational',
        'ProcessGuid': '{9f85ce58-59ed-5f2b-5000-000000000400}',
        'extra_field': 'should-pass-through-in-raw',
    }
    unified = project_to_unified_schema(ev, SCHEMA_NXLOG_HYBRID)
    assert unified['EventID'] == 18
    assert unified['Hostname'] == 'MORDORDC.theshire.local'
    assert unified['Channel'] == 'Microsoft-Windows-Sysmon/Operational'
    assert unified['Timestamp'] == '2020-08-06T15:56:07.158Z'
    assert unified['ProcessGuid'] == '{9f85ce58-59ed-5f2b-5000-000000000400}'
    assert unified['schema'] == SCHEMA_NXLOG_HYBRID
    assert unified['raw'] is ev  # 不複製, 取 reference (B2 / builder 可取深層欄位)
    assert unified['raw']['extra_field'] == 'should-pass-through-in-raw'


def test_project_otrf_flat_v2_processguid_is_none():
    """OTRF flat v2 (Security 事件無 ProcessGuid), 應設 None。"""
    ev = {
        '@timestamp': '2020-10-18T10:56:18.799',
        'EventID': 5156,
        'TimeCreated': '2020-10-18 10:56:18.799',
        'Hostname': 'WORKSTATION5',
        'Channel': 'Security',
    }
    unified = project_to_unified_schema(ev, SCHEMA_OTRF_FLAT_V2)
    assert unified['EventID'] == 5156
    assert unified['Hostname'] == 'WORKSTATION5'
    assert unified['Channel'] == 'Security'
    assert unified['Timestamp'] == '2020-10-18 10:56:18.799'
    assert unified['ProcessGuid'] is None
    assert unified['schema'] == SCHEMA_OTRF_FLAT_V2


def test_project_otrf_flat_processguid_is_none():
    ev = {
        'EventID': 4689,
        'TimeCreated': '2020-10-18 07:50:06.220',
        'Hostname': 'WORKSTATION5',
        'Channel': 'Security',
    }
    unified = project_to_unified_schema(ev, SCHEMA_OTRF_FLAT)
    assert unified['EventID'] == 4689
    assert unified['Hostname'] == 'WORKSTATION5'
    assert unified['Channel'] == 'Security'
    assert unified['Timestamp'] == '2020-10-18 07:50:06.220'
    assert unified['ProcessGuid'] is None


def test_project_winlogbeat_6x_nested_hostname_and_lowercase_event_id():
    """winlogbeat 6.x: event_id / log_name / @timestamp 命名統一, host.name nested 提取。"""
    ev = {
        '@metadata': {'beat': 'winlogbeat'},
        '@timestamp': '2019-05-18T20:42:59.034Z',
        'event_id': 800,
        'event_data': {'param1': 'foo'},
        'log_name': 'Windows PowerShell',
        'host': {'name': 'WECserver'},
        'beat': {'hostname': 'WECserver-beat-fallback'},
    }
    unified = project_to_unified_schema(ev, SCHEMA_WINLOGBEAT_6X)
    assert unified['EventID'] == 800
    assert unified['Hostname'] == 'WECserver'  # host.name 優先
    assert unified['Channel'] == 'Windows PowerShell'
    assert unified['Timestamp'] == '2019-05-18T20:42:59.034Z'
    assert unified['ProcessGuid'] is None  # B2 範圍


def test_project_winlogbeat_6x_hostname_fallback_to_beat_hostname():
    """host.name 缺失時 fallback 到 beat.hostname。"""
    ev = {
        '@metadata': {'beat': 'winlogbeat'},
        '@timestamp': '...',
        'event_id': 1,
        'event_data': {},
        'log_name': 'Sysmon',
        'beat': {'hostname': 'fallback-host'},  # 無 host key
    }
    unified = project_to_unified_schema(ev, SCHEMA_WINLOGBEAT_6X)
    assert unified['Hostname'] == 'fallback-host'


def test_project_rejects_unknown_schema_name():
    with pytest.raises(ValueError, match='not in training pool'):
        project_to_unified_schema({'EventID': 1}, 'ecs_7x')


# --------------------------------------------------------------------------- #
# dispatch — classify + project 整合
# --------------------------------------------------------------------------- #
def test_dispatch_integration_nxlog():
    ev = {
        '@version': '1',
        'EventReceivedTime': '...',
        '@timestamp': '...',
        'EventID': 18,
        'Hostname': 'h',
        'Channel': 'c',
        'ProcessGuid': 'pg',
    }
    schema, unified = dispatch(ev)
    assert schema == SCHEMA_NXLOG_HYBRID
    assert unified['schema'] == SCHEMA_NXLOG_HYBRID
    assert unified['EventID'] == 18


# --------------------------------------------------------------------------- #
# Mordor 實檔 sanity test (對齊 A4 風格, 含 pytest.skipif)
# --------------------------------------------------------------------------- #
@pytest.mark.skipif(
    not MORDOR_DIR.exists(),
    reason=f'Mordor dir 不存在: {MORDOR_DIR} (跨 repo 路徑, CI 環境會 skip)'
)
@pytest.mark.parametrize('expected_schema,filename', list(SAMPLES.items()))
def test_dispatch_on_real_mordor_samples(expected_schema, filename):
    """對 4 個 Step 1.3.22 樣本檔的第 1 事件跑 dispatch, 確認 schema + 統一欄位。"""
    path = MORDOR_DIR / filename
    if not path.exists():
        pytest.skip(f'sample 不存在: {path}')

    first_event = None
    for ev in iter_events(path):
        first_event = ev
        break
    assert first_event is not None, f'{filename} 內無事件'

    schema, unified = dispatch(first_event)
    assert schema == expected_schema, (
        f'{filename} 預期 {expected_schema}, 實際 {schema}'
    )
    # 5 統一欄位皆存在 (值可為 None, 但 key 必存在)
    for f in UNIFIED_FIELDS:
        assert f in unified, f'{filename} unified dict 缺 {f}'
    # schema + raw key 存在
    assert unified['schema'] == expected_schema
    assert unified['raw'] is first_event
    # EventID 必有值 (4 schema 都揭露第 1 事件有 EventID)
    assert unified['EventID'] is not None, (
        f'{filename} EventID 為 None, 與 Step 1.3.22 揭露不符'
    )

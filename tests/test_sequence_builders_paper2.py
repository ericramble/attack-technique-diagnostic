# -*- coding: utf-8 -*-
"""A4 sequence_builders sanity test — import 成功 + 對 1 個 Mordor 樣本檔
跑 build_sequences_processguid + build_sequences_hybrid 成功。

Mordor 原始資料在 `D:/Research Project/Mamba/mamba-ssm/data/raw/mordor/`
(跨論文共用路徑, 不在論文 2 repo 內)。若該路徑不存在 (CI 環境 / 論文 1 / Mamba
env 未掛載), test skip — 避免環境依賴錯誤。
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest


MORDOR_SAMPLE_PATH = Path(
    r'D:/Research Project/Mamba/mamba-ssm/data/raw/mordor/'
    r'cmd_lsass_memory_dumpert_syscalls_2020-10-1822561997.json'
)


# --------------------------------------------------------------------------- #
# Test 1: 兩個 builder 都 import 成功 (確認 event_iterator 替換邏輯通過)
# --------------------------------------------------------------------------- #
def test_builders_import_successful():
    """import 兩個 builder, 確認 from .event_iterator import iter_events 解析成功。"""
    from src.preprocessing.sequence_builder_a import (  # noqa: F401
        PREFIXES as PREFIXES_A,
        build_sequences_processguid,
        get_tool_prefix as get_tool_prefix_a,
        load_events_dataframe as load_events_a,
    )
    from src.preprocessing.sequence_builder_b import (  # noqa: F401
        PREFIXES as PREFIXES_B,
        build_sequences_hybrid,
        get_tool_prefix as get_tool_prefix_b,
        load_events_dataframe as load_events_b,
    )

    expected_prefixes = ['cmd', 'psh', 'msf', 'covenant', 'proxylogon',
                         'rdp', 'schtask', 'credential']
    # 確認 PREFIXES 暫不擴充 empire (Phase 2 再決定)
    assert PREFIXES_A == expected_prefixes
    assert PREFIXES_B == expected_prefixes
    # get_tool_prefix 對 empire_* 仍歸 'other'
    assert get_tool_prefix_a('empire_launcher_vbs.json') == 'other'
    assert get_tool_prefix_b('empire_launcher_vbs.json') == 'other'


# --------------------------------------------------------------------------- #
# Test 2: 對 1 個 Mordor 樣本檔跑 builder_a + builder_b, 輸出至少 1 sequence
# --------------------------------------------------------------------------- #
@pytest.mark.skipif(
    not MORDOR_SAMPLE_PATH.exists(),
    reason=f'Mordor sample 不存在: {MORDOR_SAMPLE_PATH} (跨 repo 路徑, CI 環境會 skip)'
)
def test_builders_run_on_mordor_sample(tmp_path):
    """對 cmd_lsass_memory_dumpert_syscalls 樣本檔跑兩個 builder, 輸出至少 1 sequence
    且 metadata.tool_prefix 為 'cmd' (PREFIXES 內的合法分類)。"""
    from src.preprocessing.sequence_builder_a import (
        build_sequences_processguid,
        load_events_dataframe as load_events_a,
    )
    from src.preprocessing.sequence_builder_b import build_sequences_hybrid

    # 複製樣本檔到 tmp_path/raw/, builder 才能 glob 到
    raw_dir = tmp_path / 'raw'
    raw_dir.mkdir()
    sample_copy = raw_dir / MORDOR_SAMPLE_PATH.name
    sample_copy.write_bytes(MORDOR_SAMPLE_PATH.read_bytes())

    events = load_events_a(raw_dir)
    assert len(events) > 0, '樣本檔解析後 events DataFrame 為空'
    assert 'tool_prefix' in events.columns
    assert (events['tool_prefix'] == 'cmd').all(), (
        '樣本為 cmd_ 開頭, tool_prefix 應全為 cmd'
    )

    seqs_a = build_sequences_processguid(events)
    assert len(seqs_a) >= 1, 'builder_a 在 cmd_lsass 樣本上應輸出至少 1 sequence'
    assert seqs_a[0]['metadata']['tool_prefix'] == 'cmd'

    seqs_b = build_sequences_hybrid(events)
    assert len(seqs_b) >= 1, 'builder_b 在 cmd_lsass 樣本上應輸出至少 1 sequence'
    # builder_b 的 metadata 含 grouping_method 欄位
    methods = {s['metadata']['grouping_method'] for s in seqs_b}
    assert methods <= {'processguid', 'time_window', 'time_window_split'}

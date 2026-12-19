# -*- coding: utf-8 -*-
"""A2 apply_labels sanity test — 對 paper 2 61-entry label_mapping.json 驗證
load_label_mapping + find_label 行為 (longest-prefix + 邊界檢查)。

完整的演算法行為已在 paper 1 tests/test_phase_4_data_freeze.py 驗過,
本 test 只做 paper 2 端的 sanity check, 確保:
  (1) 61-entry mapping 可載入
  (2) paper 1 歷史 36 prefix 中任挑 3 個查得到正確 entry
  (3) paper 2 新增 25 empire_* prefix 中任挑 3 個查得到正確 entry
  (4) 未匹配 prefix 回 None (寬鬆模式, 對齊 find_label 設計)
"""
from __future__ import annotations

from pathlib import Path

import pytest

from src.preprocessing.apply_labels import find_label, load_label_mapping


REPO_ROOT = Path(__file__).resolve().parents[1]
LABEL_MAPPING_PATH = REPO_ROOT / 'data' / 'processed' / 'labels' / 'label_mapping.json'


def test_load_label_mapping_has_61_entries():
    """61-entry mapping 可由 load_label_mapping 載入,回 prefix → label dict。"""
    mapping = load_label_mapping(LABEL_MAPPING_PATH)
    assert isinstance(mapping, dict)
    assert len(mapping) == 61, (
        f'B4-α 後 mapping entries 應為 61, 實際 {len(mapping)}'
    )
    # 每個 entry 三欄結構驗證
    for prefix, entry in mapping.items():
        assert 'technique_id' in entry, f'{prefix} 缺 technique_id'
        assert 'technique_name' in entry, f'{prefix} 缺 technique_name'
        assert 'tactic' in entry, f'{prefix} 缺 tactic'


def test_find_label_paper1_prefixes():
    """paper 1 歷史 36 prefix 任挑 3 個 (覆蓋 3 個工具系列 + 3 個 tactic) 查得到正確 entry。"""
    mapping = load_label_mapping(LABEL_MAPPING_PATH)

    # source_file 含 .json 副檔名 (對齊 sequences.pkl 的 source_file 欄位實際格式)
    cases = [
        ('cmd_lsass_memory_dumpert_syscalls.json', 'T1003.001', 'Credential Access'),
        ('psh_powershell_httplistener.json',       'T1071.001', 'Command and Control'),
        ('covenant_persiststartup.json',           'T1547.001', 'Persistence'),
    ]
    for src, expected_tid, expected_tactic in cases:
        entry = find_label(src, mapping)
        assert entry is not None, f'{src} 未匹配'
        assert entry['technique_id'] == expected_tid, (
            f'{src} technique_id 不符: 預期 {expected_tid}, 實際 {entry["technique_id"]}'
        )
        assert entry['tactic'] == expected_tactic


def test_find_label_paper2_empire_prefixes():
    """paper 2 新增 25 empire_* prefix 任挑 3 個查得到正確 entry。"""
    mapping = load_label_mapping(LABEL_MAPPING_PATH)

    cases = [
        ('empire_launcher_vbs.json',                    'T1059.005', 'Execution'),
        ('empire_mimikatz_extract_keys.json',           'T1003.001', 'Credential Access'),
        ('empire_uac_shellapi_fodhelper.json',          'T1548.002', 'Privilege Escalation'),
    ]
    for src, expected_tid, expected_tactic in cases:
        entry = find_label(src, mapping)
        assert entry is not None, f'{src} 未匹配'
        assert entry['technique_id'] == expected_tid, (
            f'{src} technique_id 不符: 預期 {expected_tid}, 實際 {entry["technique_id"]}'
        )
        assert entry['tactic'] == expected_tactic


def test_find_label_unmatched_returns_none():
    """未匹配 prefix 回 None (寬鬆模式)。"""
    mapping = load_label_mapping(LABEL_MAPPING_PATH)
    # 與所有 61 prefix 都不對應的虛構 source_file
    assert find_label('nonexistent_prefix_for_test.json', mapping) is None
    assert find_label('caldera_001_some_step.json', mapping) is None
    # 邊界檢查: 'cmd' 不應誤中 'cmd_bitsadmin_...' (因為下一字元 '_' 才算合法邊界)
    # 此處 src 為 'cmd.json', base='cmd', 沒有任何 mapping key 為 'cmd', 應回 None
    assert find_label('cmd.json', mapping) is None

"""Tests for src/preprocessing/pre_sub_mapper.py.

對齊論文 1 設計哲學:
  - lookup 寬鬆 (未知回 None)
  - batch 嚴格 (任一未知即 raise RuntimeError 含 top-10 診斷)
  - status C 不視為 unknown,結果中保留 needs_per_step_resolution=True

資料層 freeze 由 tests/test_pre_sub_mapping_frozen.py 負責。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from src.preprocessing.pre_sub_mapper import (
    load_mapping,
    lookup,
    lookup_batch,
)


MAPPING_PATH = (
    Path(__file__).resolve().parents[1]
    / 'data' / 'processed' / 'labels' / 'pre_sub_to_v15_mapping.json'
)


@pytest.fixture(scope='module')
def mapping():
    """載入 38-entry mapping JSON 一次,各測試共用。"""
    return load_mapping(MAPPING_PATH)


# --------------------------------------------------------------------------- #
# 載入層
# --------------------------------------------------------------------------- #
def test_load_mapping_has_38_entries(mapping):
    assert 'mappings' in mapping
    assert len(mapping['mappings']) == 38


# --------------------------------------------------------------------------- #
# Lookup 層 — Status A (unchanged, 25 個中的代表)
# --------------------------------------------------------------------------- #
def test_lookup_status_a_unchanged(mapping):
    entry = lookup('T1018', mapping)
    assert entry is not None
    assert entry['v15_tid'] == 'T1018'
    assert entry['v15_name'] == 'Remote System Discovery'
    assert entry['deprecation_status'] == 'unchanged'
    assert entry['source_method'] == 'active page (no deprecation)'
    assert 'needs_per_step_resolution' not in entry


# --------------------------------------------------------------------------- #
# Lookup 層 — Status B (deprecated_to_subtechnique, 9 個中的代表)
# --------------------------------------------------------------------------- #
def test_lookup_status_b_deprecated_to_sub(mapping):
    entry = lookup('T1077', mapping)
    assert entry is not None
    assert entry['v15_tid'] == 'T1021.002'
    assert entry['v15_name'] == 'Remote Services: SMB/Windows Admin Shares'
    assert entry['deprecation_status'] == 'deprecated_to_subtechnique'
    assert entry['source_method'] == 'meta-refresh redirect'
    assert 'needs_per_step_resolution' not in entry


# --------------------------------------------------------------------------- #
# Lookup 層 — Status C (deprecated_to_parent, 3 個全測)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    'pre_sub,expected_v15,expected_subs_count,expected_method',
    [
        ('T1002', 'T1560', 3, 'meta-refresh redirect'),
        ('T1032', 'T1573', 2, 'meta-refresh redirect'),
        ('T1064', 'T1059', 13, 'inline banner'),
    ],
)
def test_lookup_status_c_deprecated_to_parent(
    mapping, pre_sub, expected_v15, expected_subs_count, expected_method
):
    entry = lookup(pre_sub, mapping)
    assert entry is not None
    assert entry['v15_tid'] == expected_v15
    assert entry['deprecation_status'] == 'deprecated_to_parent'
    assert entry['source_method'] == expected_method
    assert entry['needs_per_step_resolution'] is True
    assert 'v15_subs_available' in entry
    assert len(entry['v15_subs_available']) == expected_subs_count
    # subs 應全部以 v15_tid + '.' 開頭
    for sub in entry['v15_subs_available']:
        assert sub.startswith(f'{expected_v15}.'), (
            f'sub {sub} does not start with {expected_v15}.'
        )


# --------------------------------------------------------------------------- #
# Lookup 層 — Status D (deprecated_to_leaf, 唯一 1 個)
# --------------------------------------------------------------------------- #
def test_lookup_status_d_deprecated_to_leaf(mapping):
    entry = lookup('T1043', mapping)
    assert entry is not None
    assert entry['v15_tid'] == 'T1571'
    assert entry['v15_name'] == 'Non-Standard Port'
    assert entry['deprecation_status'] == 'deprecated_to_leaf'
    assert entry['source_method'] == 'inline banner'
    assert 'needs_per_step_resolution' not in entry


# --------------------------------------------------------------------------- #
# Lookup 層 — Unknown TID 回 None,不 raise
# --------------------------------------------------------------------------- #
def test_lookup_unknown_returns_none(mapping):
    assert lookup('T9999', mapping) is None
    assert lookup('T1234', mapping) is None      # 不在 38 內
    assert lookup('', mapping) is None            # 空字串
    assert lookup('not-a-tid', mapping) is None   # 格式錯誤


# --------------------------------------------------------------------------- #
# Batch 層 — Happy path (全部已知)
# --------------------------------------------------------------------------- #
def test_lookup_batch_all_known(mapping):
    tids = ['T1018', 'T1077', 'T1043']  # status A + B + D
    results = lookup_batch(tids, mapping)
    assert set(results.keys()) == set(tids)
    assert results['T1018']['v15_tid'] == 'T1018'
    assert results['T1077']['v15_tid'] == 'T1021.002'
    assert results['T1043']['v15_tid'] == 'T1571'


# --------------------------------------------------------------------------- #
# Batch 層 — Status C 不被視為 unknown
# --------------------------------------------------------------------------- #
def test_lookup_batch_status_c_not_treated_as_unknown(mapping):
    tids = ['T1002', 'T1032', 'T1064']  # 全部 status C
    results = lookup_batch(tids, mapping)  # 不該 raise
    assert len(results) == 3
    for tid in tids:
        assert results[tid]['needs_per_step_resolution'] is True
        assert 'v15_subs_available' in results[tid]


# --------------------------------------------------------------------------- #
# Batch 層 — 含 unknown,raise RuntimeError
# --------------------------------------------------------------------------- #
def test_lookup_batch_single_unknown_raises(mapping):
    tids = ['T1018', 'T9999']
    with pytest.raises(RuntimeError) as exc_info:
        lookup_batch(tids, mapping)
    msg = str(exc_info.value)
    assert 'T9999' in msg
    assert '發現 1 個' in msg          # 總數
    assert '唯一未知 TID(1 個)' in msg  # unique 數


def test_lookup_batch_top_10_truncation_marker(mapping):
    """超過 10 個 unique unknown,訊息只列前 10 並加 '...' 截斷標記。"""
    unknown_tids = [f'T{9000 + i}' for i in range(15)]  # 15 個 unique unknown
    tids = ['T1018'] + unknown_tids
    with pytest.raises(RuntimeError) as exc_info:
        lookup_batch(tids, mapping)
    msg = str(exc_info.value)
    assert '發現 15 個' in msg
    assert '唯一未知 TID(15 個)' in msg
    assert '...' in msg
    # 排序後前 10 個 (T9000-T9009) 應在訊息內
    for i in range(10):
        assert f'T{9000 + i}' in msg, f'top-10 missing T{9000 + i}'
    # 排序後第 11 個之後 (T9010-T9014) 應被截斷
    for i in range(10, 15):
        assert f'T{9000 + i}' not in msg, f'truncated TID T{9000 + i} should not appear'


def test_lookup_batch_unknown_dedupe(mapping):
    """重複出現的 unknown TID 在 unique 集合中只算一次。"""
    tids = ['T9999', 'T9999', 'T9999']
    with pytest.raises(RuntimeError) as exc_info:
        lookup_batch(tids, mapping)
    msg = str(exc_info.value)
    assert '發現 3 個' in msg          # 總計 3 個出現
    assert '唯一未知 TID(1 個)' in msg  # unique 1 個
    assert msg.count('T9999') == 1     # 訊息只列一次


# --------------------------------------------------------------------------- #
# Batch 層 — 空輸入
# --------------------------------------------------------------------------- #
def test_lookup_batch_empty_input_returns_empty(mapping):
    """空清單應回空 dict,不 raise。"""
    assert lookup_batch([], mapping) == {}

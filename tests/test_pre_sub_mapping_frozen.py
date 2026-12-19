"""資料層凍結測試 — pre_sub_to_v15_mapping.json 的 6 個關鍵不變項。

對齊論文 1 tests/test_phase_4_data_freeze.py::test_label_mapping_is_phase_1_3_frozen
的設計理念:資料層在 Phase 1.3 Step 1.3.7a 凍結 (38 entries,2026-05-10 verified)
後,任何意外修改應立即被測試捕捉,避免靜默資料漂移。
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest


MAPPING_PATH = (
    Path(__file__).resolve().parents[1]
    / 'data' / 'processed' / 'labels' / 'pre_sub_to_v15_mapping.json'
)


@pytest.fixture(scope='module')
def data():
    """直接以 json.load 讀取,不經 src/ 模組,確保 freeze test 不依賴 lookup 層實作。"""
    assert MAPPING_PATH.exists(), f'mapping JSON 不存在: {MAPPING_PATH}'
    with open(MAPPING_PATH, 'r', encoding='utf-8') as f:
        return json.load(f)


# --------------------------------------------------------------------------- #
# Freeze 1: total entries = 38
# --------------------------------------------------------------------------- #
def test_total_entries_is_38(data):
    assert len(data['mappings']) == 38, (
        f'mapping entries 應為 38 (Phase 1.3 Step 1.3.7a 凍結),'
        f'實際 {len(data["mappings"])}'
    )


# --------------------------------------------------------------------------- #
# Freeze 2: deprecation_status 分布
# --------------------------------------------------------------------------- #
def test_deprecation_status_distribution(data):
    """unchanged 25 / deprecated_to_subtechnique 9 / deprecated_to_parent 3 / deprecated_to_leaf 1"""
    counter = Counter(e['deprecation_status'] for e in data['mappings'].values())
    assert counter['unchanged'] == 25
    assert counter['deprecated_to_subtechnique'] == 9
    assert counter['deprecated_to_parent'] == 3
    assert counter['deprecated_to_leaf'] == 1
    assert sum(counter.values()) == 38


# --------------------------------------------------------------------------- #
# Freeze 3: needs_per_step_resolution = 3 個
# --------------------------------------------------------------------------- #
def test_needs_per_step_resolution_count_is_3(data):
    n = sum(1 for e in data['mappings'].values()
            if e.get('needs_per_step_resolution') is True)
    assert n == 3, f'needs_per_step 應為 3 (T1002, T1032, T1064),實際 {n}'

    flagged_tids = sorted(
        tid for tid, e in data['mappings'].items()
        if e.get('needs_per_step_resolution') is True
    )
    assert flagged_tids == ['T1002', 'T1032', 'T1064']


# --------------------------------------------------------------------------- #
# Freeze 4: schema_version = "1.0"
# --------------------------------------------------------------------------- #
def test_schema_version_is_1_0(data):
    assert data['schema_version'] == '1.0'


# --------------------------------------------------------------------------- #
# Freeze 5: target_attck_version = "v15.1"
# --------------------------------------------------------------------------- #
def test_target_attck_version_is_v15_1(data):
    assert data['target_attck_version'] == 'v15.1'


# --------------------------------------------------------------------------- #
# Freeze 6: 全部 entries 的 verified_date = "2026-05-10"
# --------------------------------------------------------------------------- #
def test_all_entries_verified_2026_05_10(data):
    """全部 38 entries 在同一日驗證,確保資料層批次的時間一致性。"""
    bad = [
        (tid, e['verified_date'])
        for tid, e in data['mappings'].items()
        if e['verified_date'] != '2026-05-10'
    ]
    assert not bad, f'下列 entries 的 verified_date 不是 2026-05-10: {bad}'

"""資料層凍結測試 — apt3_step_labels.json (B4-β) 的 9 個關鍵不變項。

對齊 tests/test_label_mapping_frozen.py 與 tests/test_pre_sub_mapping_frozen.py
的「各 test 獨立載入」風格 (規則 16: 每個 test 獨立驗證資料層)。

凍結時點: Phase 1.3 B4-β Step 1.3.18 (2026-05-15)
資料來源 verification: tools/build_apt3_step_labels.py 通過 4 層 assertion
(完整性 / B3 一致性 / per-step resolution 正確性 / xlsx 對齊) 後寫入。

9 項凍結:
  1. total_unique_steps = 61 (xlsx 71 row 聚合後 unique step_id 數)
  2. total_step_tid_pairs = 71 (含 1:N 多 TID step)
  3. per_step_resolutions = 4 (T1064×2 + T1002×1 + T1032×1)
  4. unique_v15_tids = 39 (覆蓋 v15.1 leaf + sub-technique 範圍)
  5. schema_version = "1.0"
  6. mitre_attack_version = "v15.1"
  7. description 含「APT3 Empire playbook」(測試集敘事 anchor)
  8. provenance 三段 (source_file / tid_v15_1_mapping / per_step_resolutions) 存在且非空
  9. 4 個 per-step resolutions 內容 (tid_v15_1 / technique_name / resolution_reason)
     deep-equal hardcode snapshot (規則 5「per-step 細分結論不擅自動」)

不凍結 (避免雙重維護):
  - 完整 step_labels dict (4 層 assertion 與 layer 9 已守關鍵內容)
  - unique_tactics 數 (允許 xlsx tactic 欄之後修正而調整 distribution)
  - deprecation_status_breakdown (B3 mapping 修正會連動, 不在 B4-β 範圍鎖)
  - created_date / row_indices_in_playbook (時間欄位與工程細節)
"""
from __future__ import annotations

import json
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
APT3_LABELS_PATH = REPO_ROOT / 'data' / 'processed' / 'labels' / 'apt3_step_labels.json'


def _load() -> dict:
    """每 test 各自呼叫,不用 fixture 共用 (對齊資料層獨立載入風格)。"""
    assert APT3_LABELS_PATH.exists(), (
        f'apt3_step_labels.json 不存在: {APT3_LABELS_PATH}'
    )
    with open(APT3_LABELS_PATH, 'r', encoding='utf-8') as f:
        return json.load(f)


# --------------------------------------------------------------------------- #
# 4 個 per-step resolution hardcode snapshot
# --------------------------------------------------------------------------- #
# 來源: tools/build_apt3_step_labels.py 內 PER_STEP_RESOLUTIONS dict
#       (Step 1.3.18, 已通過 claude.ai web_search MITRE 官方頁面 spot-check)
# 此 snapshot 為 B4-β 永久不變項 — 4 個 (step_id, tid_pre_sub) pair 的細分結論。
# 若 build script 的 PER_STEP_RESOLUTIONS 被修改, 本 freeze test 必同步調整。
EXPECTED_PER_STEP_RESOLUTIONS = {
    ('11.A.1', 'T1064'): {
        'tid_v15_1': 'T1059.005',
        'technique_name': 'Command and Scripting Interpreter: Visual Basic',
        'resolution_reason': 'Empire launcher_vbs module + .vbs file extension',
    },
    ('12.E.1', 'T1064'): {
        'tid_v15_1': 'T1059.001',
        'technique_name': 'Command and Scripting Interpreter: PowerShell',
        'resolution_reason': 'Empire winenum module runs on PowerShell agent',
    },
    ('19.B.1', 'T1002'): {
        'tid_v15_1': 'T1560.001',
        'technique_name': 'Archive Collected Data: Archive via Utility',
        'resolution_reason': 'recycler.exe a -t7z is renamed 7-Zip CLI',
    },
    ('11.B.1', 'T1032'): {
        'tid_v15_1': 'T1573.002',
        'technique_name': 'Encrypted Channel: Asymmetric Cryptography',
        'resolution_reason': (
            'HTTPS listener via SSL/TLS; MITRE classifies TLS as '
            'Asymmetric Cryptography (per T1573.002 official description)'
        ),
    },
}


# --------------------------------------------------------------------------- #
# Freeze 1: total_unique_steps = 61
# --------------------------------------------------------------------------- #
def test_total_unique_steps_is_61():
    data = _load()
    n = len(data['step_labels'])
    assert n == 61, f'step_labels 應為 61 unique step_id, 實際 {n}'
    assert data['metadata']['total_unique_steps'] == 61, (
        f"metadata.total_unique_steps 應為 61, 實際 {data['metadata']['total_unique_steps']}"
    )


# --------------------------------------------------------------------------- #
# Freeze 2: total_step_tid_pairs = 71
# --------------------------------------------------------------------------- #
def test_total_step_tid_pairs_is_71():
    data = _load()
    total = sum(len(s['mappings']) for s in data['step_labels'].values())
    assert total == 71, (
        f'step-TID pair 總數應為 71 (xlsx 71 row), 實際 {total}'
    )
    assert data['metadata']['total_step_tid_pairs'] == 71


# --------------------------------------------------------------------------- #
# Freeze 3: per_step_resolutions = 4
# --------------------------------------------------------------------------- #
def test_per_step_resolutions_is_4():
    data = _load()
    n = sum(1 for s in data['step_labels'].values()
              for m in s['mappings'] if m['per_step_resolved'])
    assert n == 4, (
        f'per-step resolutions 應為 4 (T1064×2 + T1002×1 + T1032×1), 實際 {n}'
    )
    assert data['metadata']['per_step_resolutions'] == 4


# --------------------------------------------------------------------------- #
# Freeze 4: unique_v15_tids = 39
# --------------------------------------------------------------------------- #
def test_unique_v15_tids_is_39():
    data = _load()
    tids = {m['tid_v15_1']
            for s in data['step_labels'].values()
            for m in s['mappings']}
    assert len(tids) == 39, (
        f'unique v15.1 TID 應為 39, 實際 {len(tids)}'
    )
    assert data['metadata']['unique_v15_tids'] == 39


# --------------------------------------------------------------------------- #
# Freeze 5: schema_version = "1.0"
# --------------------------------------------------------------------------- #
def test_schema_version_is_1_0():
    data = _load()
    assert data['schema_version'] == '1.0', (
        f"schema_version 應為 '1.0', 實際 {data.get('schema_version')!r}"
    )


# --------------------------------------------------------------------------- #
# Freeze 6: mitre_attack_version = "v15.1"
# --------------------------------------------------------------------------- #
def test_mitre_attack_version_is_v15_1():
    data = _load()
    assert data['mitre_attack_version'] == 'v15.1', (
        f"mitre_attack_version 應為 'v15.1', 實際 {data.get('mitre_attack_version')!r}"
    )


# --------------------------------------------------------------------------- #
# Freeze 7: description 含「APT3 Empire playbook」(測試集敘事 anchor)
# --------------------------------------------------------------------------- #
def test_description_mentions_apt3_empire_playbook():
    data = _load()
    desc = data.get('description', '')
    assert 'APT3 Empire playbook' in desc, (
        f"description 應含『APT3 Empire playbook』(測試集敘事 anchor), "
        f"實際內容: {desc!r}"
    )


# --------------------------------------------------------------------------- #
# Freeze 8: provenance 三段存在且非空
# --------------------------------------------------------------------------- #
def test_provenance_three_sections_present_and_nonempty():
    data = _load()
    assert 'provenance' in data, 'provenance 欄位缺失'
    prov = data['provenance']
    assert isinstance(prov, dict), f'provenance 應為 dict, 實際 {type(prov).__name__}'
    for section in ('source_file', 'tid_v15_1_mapping', 'per_step_resolutions'):
        assert section in prov, f'provenance.{section} 缺失'
        assert prov[section].strip(), f'provenance.{section} 內容空'


# --------------------------------------------------------------------------- #
# Freeze 9: 4 個 per-step resolutions 內容 deep-equal hardcode snapshot
# --------------------------------------------------------------------------- #
def test_per_step_resolutions_deep_equal_snapshot():
    """4 個 per-step 細分結論 (tid_v15_1 / technique_name / resolution_reason)
    必須與 EXPECTED_PER_STEP_RESOLUTIONS 完全一致。

    這是 B4-β 規則 5 級不變項 — per-step 細分結論已通過 claude.ai web_search
    對齊 MITRE 官方頁面驗證, 此後任何修改 (即便措辭微調) 都應觸發本 test fail
    並要求重新 spot-check。
    """
    data = _load()
    found = {}
    for step_id, s in data['step_labels'].items():
        for m in s['mappings']:
            if m.get('per_step_resolved'):
                found[(step_id, m['tid_pre_sub'])] = m

    # 集合相等
    assert set(found.keys()) == set(EXPECTED_PER_STEP_RESOLUTIONS.keys()), (
        f'per-step resolutions key 集合漂移:\n'
        f'  expected: {sorted(EXPECTED_PER_STEP_RESOLUTIONS.keys())}\n'
        f'  actual:   {sorted(found.keys())}'
    )

    drift = []
    for key, expected in EXPECTED_PER_STEP_RESOLUTIONS.items():
        actual = found[key]
        for field in ('tid_v15_1', 'technique_name', 'resolution_reason'):
            if actual.get(field) != expected[field]:
                drift.append(
                    f'{key}.{field}:\n'
                    f'    expected: {expected[field]!r}\n'
                    f'    actual:   {actual.get(field)!r}'
                )
    assert not drift, (
        'per-step resolutions 內容漂移 (規則 5 違反):\n  - '
        + '\n  - '.join(drift)
    )

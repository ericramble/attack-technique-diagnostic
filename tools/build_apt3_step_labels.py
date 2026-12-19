# -*- coding: utf-8 -*-
"""B4-β: 建置 data/processed/labels/apt3_step_labels.json。

對齊 tools/build_label_mapping.py 的 4 層 assertion 風格 (完整性 / B3 一致性 /
per-step resolution 正確性 / xlsx 對齊):

  Layer 1 — 完整性: 61 unique step_id, 71 step-TID pair, 4 per-step resolutions
  Layer 2 — B3 一致性: 67 個非 per-step-resolved 的 pair, v15.1 TID 與 v15_name 與
                       B3 主映射器 lookup 結果完全一致
  Layer 3 — per-step resolution 正確性: 4 個 pair 的 tid_v15_1 / technique_name /
                       resolution_reason 與 PER_STEP_RESOLUTIONS hardcode 完全一致
  Layer 4 — xlsx 對齊: 71 row 的 (step_id, tid_pre_sub) pair 與 JSON 內 mappings
                       完整對應 (無多無漏, count 相等)

執行: python tools/build_apt3_step_labels.py
產出: data/processed/labels/apt3_step_labels.json
不寫中間檔, 不修改 xlsx / B3 mapping JSON。

CAV 引用:
  - CAV-002: ATT&CK ID 標籤來源策略 (pre-sub → v15.1)
  - CAV-004: Step ID 序列 (1:N TID 對應, 11.B.1 為標準範例)
  - CAV-010: empire_apt3 作為跨粒度測試集 labels
"""
from __future__ import annotations

import json
import sys
from collections import Counter, OrderedDict
from pathlib import Path

import openpyxl

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.preprocessing.pre_sub_mapper import load_mapping, lookup  # noqa: E402


if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')


XLSX_PATH = REPO_ROOT / 'data' / 'raw' / 'apt3_metadata' / 'apt3_mordor_playbook.xlsx'
B3_MAPPING_PATH = REPO_ROOT / 'data' / 'processed' / 'labels' / 'pre_sub_to_v15_mapping.json'
OUTPUT_PATH = REPO_ROOT / 'data' / 'processed' / 'labels' / 'apt3_step_labels.json'

CREATED_DATE = '2026-05-15'  # Phase 1.3 Step 1.3.18 執行日


# --------------------------------------------------------------------------- #
# 4 個 per-step 細分結果 (Step 1.3.17 唯讀調查 + claude.ai web_search spot-check 確認)
# --------------------------------------------------------------------------- #
# Key: (step_id, tid_pre_sub) — 對應 xlsx row 唯一定位
# Value: 細分結果, 含 tid_v15_1 / technique_name / resolution_reason
PER_STEP_RESOLUTIONS = {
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


def _split_tactic(tactic_raw):
    """xlsx Tactic 欄用 '\\n' 分隔多 tactic, 拆成 list 並去重保序。"""
    if tactic_raw is None or not isinstance(tactic_raw, str):
        return []
    parts = [p.strip() for p in tactic_raw.split('\n') if p.strip()]
    seen = []
    for p in parts:
        if p not in seen:
            seen.append(p)
    return seen


def _load_xlsx():
    """讀 xlsx 並回傳 71 row 的有序 list, 每 row dict 含 row_idx / step_id / phase /
    tactic_raw / tid_pre_sub / technique_name / empire_commands。"""
    wb = openpyxl.load_workbook(XLSX_PATH, data_only=True)
    ws = wb['Sheet1']
    rows = []
    for row_idx in range(2, ws.max_row + 1):
        rows.append({
            'row_idx': row_idx,
            'step_id': ws.cell(row=row_idx, column=1).value,
            'phase': ws.cell(row=row_idx, column=2).value,
            'tactic_raw': ws.cell(row=row_idx, column=3).value,
            'tid_pre_sub': ws.cell(row=row_idx, column=4).value,
            'technique_name_pre_sub': ws.cell(row=row_idx, column=5).value,
            'empire_commands': ws.cell(row=row_idx, column=6).value,
        })
    return rows


def _resolve_mapping(row, b3_mapping):
    """對 1 row 的 (step_id, tid_pre_sub) 算出 mapping entry。

    Returns:
      dict 含 tid_pre_sub / tid_v15_1 / technique_name / per_step_resolved
            (status C 細分時額外含 resolution_reason)
    """
    step_id = row['step_id']
    tid_pre_sub = row['tid_pre_sub']
    entry = lookup(tid_pre_sub, b3_mapping)
    if entry is None:
        raise RuntimeError(
            f'B3 mapping 缺漏 tid_pre_sub={tid_pre_sub!r} '
            f'(row {row["row_idx"]}, step_id={step_id!r})。'
            'B3 freeze test 應已守此不變項, 請先檢查 B3 mapping。'
        )

    if entry.get('needs_per_step_resolution'):
        resolved = PER_STEP_RESOLUTIONS.get((step_id, tid_pre_sub))
        if resolved is None:
            raise RuntimeError(
                f'狀態 C TID 缺 per-step resolution: '
                f'(step_id={step_id!r}, tid_pre_sub={tid_pre_sub!r}) '
                f'B3 標 needs_per_step_resolution=True 但 PER_STEP_RESOLUTIONS '
                f'未涵蓋, B4-β 與 B3+xlsx 不對齊。'
            )
        return {
            'tid_pre_sub': tid_pre_sub,
            'tid_v15_1': resolved['tid_v15_1'],
            'technique_name': resolved['technique_name'],
            'per_step_resolved': True,
            'resolution_reason': resolved['resolution_reason'],
        }

    # status A/B/D: 自動採 B3 mapping 結果
    return {
        'tid_pre_sub': tid_pre_sub,
        'tid_v15_1': entry['v15_tid'],
        'technique_name': entry['v15_name'],
        'per_step_resolved': False,
    }


def _build_step_labels(rows, b3_mapping):
    """聚合 71 row → 61 step_id, 保 xlsx 首次出現順序。"""
    step_labels = OrderedDict()
    for row in rows:
        step_id = row['step_id']
        if step_id is None:
            raise RuntimeError(f'row {row["row_idx"]} 缺 step_id')

        mapping_entry = _resolve_mapping(row, b3_mapping)
        tactics_this_row = _split_tactic(row['tactic_raw'])

        if step_id not in step_labels:
            step_labels[step_id] = {
                'phase': row['phase'],
                'tactics': list(tactics_this_row),
                'mappings': [mapping_entry],
                'row_indices_in_playbook': [row['row_idx']],
            }
        else:
            existing = step_labels[step_id]
            # tactics: union, 保序
            for t in tactics_this_row:
                if t not in existing['tactics']:
                    existing['tactics'].append(t)
            existing['mappings'].append(mapping_entry)
            existing['row_indices_in_playbook'].append(row['row_idx'])
    return step_labels


def _compute_metadata(step_labels, rows, b3_mapping):
    """metadata 統計。total counts + unique v15 TID + unique tactic + deprecation_status_breakdown。"""
    unique_step_ids = len(step_labels)
    total_pairs = sum(len(s['mappings']) for s in step_labels.values())
    per_step_resolutions = sum(
        1 for s in step_labels.values()
          for m in s['mappings'] if m['per_step_resolved']
    )
    unique_v15_tids = len({m['tid_v15_1']
                           for s in step_labels.values()
                           for m in s['mappings']})
    unique_tactics = len({t for s in step_labels.values() for t in s['tactics']})

    status_counter = Counter()
    for row in rows:
        entry = lookup(row['tid_pre_sub'], b3_mapping)
        status_counter[entry['deprecation_status']] += 1

    return {
        'total_unique_steps': unique_step_ids,
        'total_step_tid_pairs': total_pairs,
        'per_step_resolutions': per_step_resolutions,
        'unique_v15_tids': unique_v15_tids,
        'unique_tactics': unique_tactics,
        'deprecation_status_breakdown': dict(status_counter),
    }


def _validate_layer_1(metadata):
    """Layer 1 — 完整性。"""
    assert metadata['total_unique_steps'] == 61, (
        f'Layer 1 fail: total_unique_steps {metadata["total_unique_steps"]} != 61'
    )
    assert metadata['total_step_tid_pairs'] == 71, (
        f'Layer 1 fail: total_step_tid_pairs {metadata["total_step_tid_pairs"]} != 71'
    )
    assert metadata['per_step_resolutions'] == 4, (
        f'Layer 1 fail: per_step_resolutions {metadata["per_step_resolutions"]} != 4'
    )
    expected_breakdown = {
        'unchanged': 50,
        'deprecated_to_subtechnique': 15,
        'deprecated_to_parent': 4,
        'deprecated_to_leaf': 2,
    }
    assert metadata['deprecation_status_breakdown'] == expected_breakdown, (
        f'Layer 1 fail: deprecation_status_breakdown 不符\n'
        f'  expected: {expected_breakdown}\n'
        f'  actual:   {metadata["deprecation_status_breakdown"]}'
    )
    print('[Layer 1 OK] 完整性: 61 step / 71 pair / 4 per-step resolutions / status breakdown 對齊')


def _validate_layer_2(step_labels, b3_mapping):
    """Layer 2 — 非 per-step-resolved pair 的 v15.1 TID 與 v15_name 與 B3 一致。"""
    mismatch = []
    count = 0
    for step_id, s in step_labels.items():
        for m in s['mappings']:
            if m['per_step_resolved']:
                continue
            count += 1
            entry = lookup(m['tid_pre_sub'], b3_mapping)
            if entry['v15_tid'] != m['tid_v15_1']:
                mismatch.append(
                    f'{step_id}/{m["tid_pre_sub"]}: tid_v15_1 '
                    f'JSON={m["tid_v15_1"]} vs B3={entry["v15_tid"]}'
                )
            if entry['v15_name'] != m['technique_name']:
                mismatch.append(
                    f'{step_id}/{m["tid_pre_sub"]}: technique_name '
                    f'JSON={m["technique_name"]!r} vs B3={entry["v15_name"]!r}'
                )
    assert count == 67, f'Layer 2 fail: 非 per-step-resolved pair 數 {count} != 67'
    assert not mismatch, 'Layer 2 fail: B3 不一致:\n  ' + '\n  '.join(mismatch)
    print(f'[Layer 2 OK] B3 一致性: {count} 個非 per-step-resolved pair 與 B3 完全對齊')


def _validate_layer_3(step_labels):
    """Layer 3 — 4 個 per-step resolutions 內容與 PER_STEP_RESOLUTIONS hardcode 完全一致。"""
    found = {}
    for step_id, s in step_labels.items():
        for m in s['mappings']:
            if not m['per_step_resolved']:
                continue
            key = (step_id, m['tid_pre_sub'])
            found[key] = m

    assert set(found.keys()) == set(PER_STEP_RESOLUTIONS.keys()), (
        f'Layer 3 fail: per-step resolutions key 集合不符\n'
        f'  JSON:     {sorted(found.keys())}\n'
        f'  hardcode: {sorted(PER_STEP_RESOLUTIONS.keys())}'
    )
    mismatch = []
    for key, hardcoded in PER_STEP_RESOLUTIONS.items():
        m = found[key]
        if m['tid_v15_1'] != hardcoded['tid_v15_1']:
            mismatch.append(f'{key}: tid_v15_1 mismatch ({m["tid_v15_1"]} vs {hardcoded["tid_v15_1"]})')
        if m['technique_name'] != hardcoded['technique_name']:
            mismatch.append(f'{key}: technique_name mismatch')
        if m.get('resolution_reason') != hardcoded['resolution_reason']:
            mismatch.append(f'{key}: resolution_reason mismatch')
    assert not mismatch, 'Layer 3 fail:\n  ' + '\n  '.join(mismatch)
    print('[Layer 3 OK] per-step resolution: 4 個 pair 內容與 hardcode deep-equal 一致')


def _validate_layer_4(step_labels, rows):
    """Layer 4 — xlsx 71 row 的 (step_id, tid_pre_sub) pair 與 JSON 內 mappings 完整對應。"""
    xlsx_pairs = Counter()
    for r in rows:
        xlsx_pairs[(r['step_id'], r['tid_pre_sub'])] += 1

    json_pairs = Counter()
    for step_id, s in step_labels.items():
        for m in s['mappings']:
            json_pairs[(step_id, m['tid_pre_sub'])] += 1

    assert xlsx_pairs == json_pairs, (
        f'Layer 4 fail: xlsx vs JSON pair 不對齊\n'
        f'  xlsx only: {set(xlsx_pairs) - set(json_pairs)}\n'
        f'  JSON only: {set(json_pairs) - set(xlsx_pairs)}'
    )
    assert sum(xlsx_pairs.values()) == 71, (
        f'Layer 4 fail: xlsx pair 總數 {sum(xlsx_pairs.values())} != 71'
    )
    print('[Layer 4 OK] xlsx 對齊: 71 個 (step_id, tid_pre_sub) pair 完整對應')


def main():
    print(f'=== B4-β build apt3_step_labels.json ===')
    print(f'xlsx:          {XLSX_PATH}')
    print(f'B3 mapping:    {B3_MAPPING_PATH}')
    print(f'output:        {OUTPUT_PATH}')
    print()

    b3_full = load_mapping(B3_MAPPING_PATH)
    rows = _load_xlsx()
    assert len(rows) == 71, f'xlsx row 數 {len(rows)} != 71'

    step_labels = _build_step_labels(rows, b3_full)
    metadata = _compute_metadata(step_labels, rows, b3_full)

    print(f'=== Metadata ===')
    for k, v in metadata.items():
        print(f'  {k}: {v}')
    print()

    print(f'=== 4-layer validation ===')
    _validate_layer_1(metadata)
    _validate_layer_2(step_labels, b3_full)
    _validate_layer_3(step_labels)
    _validate_layer_4(step_labels, rows)
    print()

    output = OrderedDict()
    output['schema_version'] = '1.0'
    output['mitre_attack_version'] = 'v15.1'
    output['created_date'] = CREATED_DATE
    output['description'] = (
        'APT3 Empire playbook step-to-technique mapping. 71 step-TID pairs '
        'across 61 unique step IDs, derived from apt3_mordor_playbook.xlsx '
        'Sheet1. Used as Paper 2 cross-granularity test set labels '
        '(independent of label_mapping.json which is for atomic training pool).'
    )
    output['provenance'] = OrderedDict([
        ('source_file',
            'data/raw/apt3_metadata/apt3_mordor_playbook.xlsx (Sheet1, 71 rows)'),
        ('tid_v15_1_mapping',
            'via B3 pre_sub_mapper (data/processed/labels/pre_sub_to_v15_mapping.json)'),
        ('per_step_resolutions',
            '4 pairs (T1064×2, T1002×1, T1032×1) manually resolved based on '
            'Empire Commands content (Phase 1.3 Step 1.3.18)'),
    ])
    output['step_labels'] = step_labels
    output['metadata'] = metadata

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
        f.write('\n')

    print(f'[DONE] 寫入 {OUTPUT_PATH}')
    print(f'       file size: {OUTPUT_PATH.stat().st_size} bytes')


if __name__ == '__main__':
    main()

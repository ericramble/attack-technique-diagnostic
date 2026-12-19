# -*- coding: utf-8 -*-
"""B4-β 開工前唯讀調查 — APT3 mordor playbook xlsx 完整 71 step 結構分析。

對齊 tools/mordor_schema_survey.py 風格: 純 in-memory, 僅 stdout, Windows
cp950 處理, 引用 CAV 編號 (規則 16 資料層必跑程式產出)。

5 子任務:
  1. header + 前 10 / 後 5 step 完整內容 (含 repr 特殊字元)
  2. step_id 唯一性分析 (xlsx 是否同 step_id 出現多次)
  3. 3 個需 per-step 細分 TID (T1064/T1002/T1032) 的 step 分布 + Empire Commands
  4. Empire Commands 欄 NFKC 影響範圍 (對齊 CAV-003)
  5. 71 step TID 在 B3 主映射器 (pre_sub_to_v15_mapping.json) 的 status 分布

執行: python tools/list_apt3_playbook_full.py
不寫任何中間檔, 不修改 xlsx / B3 mapping。
"""
from __future__ import annotations

import json
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import openpyxl


if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')


REPO_ROOT = Path(__file__).resolve().parents[1]
XLSX_PATH = REPO_ROOT / 'data' / 'raw' / 'apt3_metadata' / 'apt3_mordor_playbook.xlsx'
B3_MAPPING_PATH = REPO_ROOT / 'data' / 'processed' / 'labels' / 'pre_sub_to_v15_mapping.json'


def _load_playbook():
    """讀 xlsx 並回傳 (header, rows)。rows 為 list[dict[header_name -> value]]。"""
    wb = openpyxl.load_workbook(XLSX_PATH, data_only=True)
    ws = wb['Sheet1']
    header = [ws.cell(row=1, column=c).value for c in range(1, 12)]
    rows = []
    for row_idx in range(2, ws.max_row + 1):
        row = {
            header[c - 1]: ws.cell(row=row_idx, column=c).value
            for c in range(1, 12)
        }
        rows.append(row)
    return header, rows


def _truncate_repr(v, limit=200):
    s = repr(v) if v is not None else 'None'
    if len(s) > limit:
        s = s[: limit - 3] + '...'
    return s


def subtask_1(header, rows):
    """Header + 前 10 / 後 5 step 完整內容 (含 repr)。"""
    print('=' * 70)
    print('子任務 1: APT3 playbook 完整 71 step 結構')
    print('=' * 70)

    print('\n=== Header (11 欄) ===')
    for i, h in enumerate(header, 1):
        print(f'  欄 {i}: {h!r}')

    print(f'\n=== Step 總數: {len(rows)} ===\n')

    print('=== 前 10 step 完整內容 ===')
    for i, r in enumerate(rows[:10], 1):
        print(f'--- Row {i + 1} (step #{i}) ---')
        for k, v in r.items():
            print(f'  {k}: {_truncate_repr(v, limit=100)}')
        print()

    print('=== 後 5 step 完整內容 ===')
    start = len(rows) - 5
    for i, r in enumerate(rows[-5:], start + 1):
        print(f'--- Row {i + 1} (step #{i}) ---')
        for k, v in r.items():
            print(f'  {k}: {_truncate_repr(v, limit=100)}')
        print()


def subtask_2(rows):
    """step_id 唯一性分析 (CAV-004 補強: 同 step_id 是否在 xlsx 出現多次?)。"""
    print('=' * 70)
    print('子任務 2: step_id 唯一性分析')
    print('=' * 70)

    step_ids = [r['ATT&CK Eval Step'] for r in rows if r['ATT&CK Eval Step'] is not None]
    counter = Counter(step_ids)

    print(f'\n非空 step_id 數: {len(step_ids)}')
    print(f'unique step_id 數: {len(counter)}')
    print(f'rows 總數: {len(rows)}')
    empty_count = len(rows) - len(step_ids)
    if empty_count:
        print(f'空 step_id 的 row 數: {empty_count}')

    if len(counter) < len(step_ids):
        print('\n[WARN] step_id 不唯一,以下 step_id 出現多次:')
        for sid, cnt in counter.most_common():
            if cnt > 1:
                print(f'  {sid!r}: 出現 {cnt} 次')
        print('\n推論: xlsx 採「同 step_id 多 row」結構表示 1:N TID 對應')
    else:
        print('\n[OK] 71 step 各有唯一 step_id')
        print('推論: xlsx 採「1 row 1 step」結構, 多 TID 需另外處理 (e.g., 同一 step row 的 Technique Id 欄含分隔字元)')


def subtask_3(rows):
    """3 個需 per-step 細分 TID (T1064 / T1002 / T1032) 的 step 分布。"""
    print('\n' + '=' * 70)
    print('子任務 3: 需 per-step 細分 TID 的 step 分布')
    print('=' * 70)

    target_tids = ['T1064', 'T1002', 'T1032']
    for target in target_tids:
        matching = [(i, r) for i, r in enumerate(rows, 2) if r.get('Technique Id') == target]
        print(f'\n--- {target} (出現於 {len(matching)} 個 row) ---')
        for row_idx, r in matching:
            step_id = r.get('ATT&CK Eval Step')
            print(f'  Row {row_idx} | step_id={step_id!r}')
            cmd = r.get('Empire Commands / Notes')
            if cmd:
                cmd_repr = repr(cmd)
                if len(cmd_repr) > 200:
                    cmd_repr = cmd_repr[:197] + '...'
                print(f'    Empire Commands: {cmd_repr}')
            else:
                print(f'    Empire Commands: (空)')


def subtask_4(rows):
    """Empire Commands 欄 NFKC 影響範圍 (對齊 CAV-003)。"""
    print('\n' + '=' * 70)
    print('子任務 4: Empire Commands NFKC 正規化影響統計')
    print('=' * 70)

    cmd_chars = Counter()
    nfkc_diff_examples = []
    nfkc_diff_count = 0
    total_with_cmd = 0

    for r in rows:
        cmd = r.get('Empire Commands / Notes')
        if not isinstance(cmd, str) or not cmd:
            continue
        total_with_cmd += 1
        for c in cmd:
            if ord(c) > 127:
                cmd_chars[c] += 1
        nfkc = unicodedata.normalize('NFKC', cmd)
        if nfkc != cmd:
            nfkc_diff_count += 1
            if len(nfkc_diff_examples) < 3:
                nfkc_diff_examples.append((cmd[:120], nfkc[:120]))

    print(f'\n有 Empire Commands 內容的 step 數: {total_with_cmd}')
    print(f'NFKC 正規化會改變內容的 step 數: {nfkc_diff_count}')
    print(f'\nTop 10 非 ASCII 字元 (依出現次數):')
    if not cmd_chars:
        print('  (無非 ASCII 字元)')
    else:
        for char, count in cmd_chars.most_common(10):
            try:
                name = unicodedata.name(char)
            except ValueError:
                name = '<unnamed>'
            print(f'  U+{ord(char):04X} {char!r} ({name}): {count} 次')

    if nfkc_diff_examples:
        print('\nNFKC 改變的範例 (前 3 個):')
        for orig, nfkc in nfkc_diff_examples:
            print(f'  原:    {orig!r}')
            print(f'  NFKC:  {nfkc!r}')
            print()


def subtask_5(rows):
    """71 step TID 在 B3 主映射器的 status 分布。"""
    print('=' * 70)
    print('子任務 5: 71 step TID 在 B3 主映射器中的 status 分布')
    print('=' * 70)

    with open(B3_MAPPING_PATH, 'r', encoding='utf-8') as f:
        b3 = json.load(f)
    b3_mappings = b3.get('mappings', {})

    print(f'\nB3 mapping 總 entries: {len(b3_mappings)}')

    status_counter = Counter()
    missing_tids = []
    for r in rows:
        tid = r.get('Technique Id')
        if tid is None:
            status_counter['NULL_TID_IN_ROW'] += 1
            continue
        if tid in b3_mappings:
            status = b3_mappings[tid].get('deprecation_status', '<MISSING_FIELD>')
            status_counter[status] += 1
        else:
            status_counter['NOT_IN_B3_MAPPING'] += 1
            missing_tids.append(tid)

    print('\n=== status 分布 ===')
    for status, count in status_counter.most_common():
        print(f'  {status:30s}: {count}')
    print(f'\n總計: {sum(status_counter.values())} (預期 71)')

    if missing_tids:
        print(f'\n[WARN] 以下 TID 不在 B3 mapping:')
        for tid in missing_tids:
            print(f'  {tid}')


def main():
    if not XLSX_PATH.exists():
        print(f'[ERROR] xlsx 不存在: {XLSX_PATH}', file=sys.stderr)
        sys.exit(1)
    if not B3_MAPPING_PATH.exists():
        print(f'[ERROR] B3 mapping 不存在: {B3_MAPPING_PATH}', file=sys.stderr)
        sys.exit(1)

    header, rows = _load_playbook()

    subtask_1(header, rows)
    subtask_2(rows)
    subtask_3(rows)
    subtask_4(rows)
    subtask_5(rows)


if __name__ == '__main__':
    main()

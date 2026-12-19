"""
APT3 Empire playbook unique TID 盤點工具

Phase 1.3 Step 1.3.6 (B3 前置)
目的:從 apt3_mordor_playbook.xlsx Sheet1 抽出全部 unique technique ID,
     供 B3 (Pre-sub → sub TID 映射器) 動工前評估範圍。

規範:
- 純讀取,不修改 xlsx
- 純 in-memory 處理,不寫任何中間檔
- 輸出僅 stdout
"""

import re
import sys
from collections import Counter
from pathlib import Path

import openpyxl

# 解決 Windows cp950 主控台對 UTF-8 編碼問題
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')


XLSX_PATH = Path("data/raw/apt3_metadata/apt3_mordor_playbook.xlsx")


def main():
    wb = openpyxl.load_workbook(XLSX_PATH, data_only=True)
    ws = wb['Sheet1']

    # 確認 header 結構 (Phase 1.2 Step 3A 觀察:11 欄,Technique Id 在第 4 欄)
    header = [cell.value for cell in ws[1]]
    print("=== Sheet1 Header ===")
    for i, h in enumerate(header, 1):
        print(f"  欄 {i}: {h}")
    print()

    # 找 Technique Id 欄位的索引
    tid_col_idx = None
    for i, h in enumerate(header, 1):
        if h and 'Technique Id' in str(h):
            tid_col_idx = i
            break

    if tid_col_idx is None:
        print("[ERROR] 找不到 'Technique Id' 欄,停下回報")
        sys.exit(1)

    print(f"=== Technique Id 在第 {tid_col_idx} 欄 ===\n")

    # 收集所有 step 的 TID
    step_tids = []
    for row_idx in range(2, ws.max_row + 1):
        tid = ws.cell(row=row_idx, column=tid_col_idx).value
        if tid is not None:
            # 處理可能的多 TID (如 "T1064, T1059")
            if isinstance(tid, str) and ',' in tid:
                for sub_tid in [t.strip() for t in tid.split(',')]:
                    step_tids.append(sub_tid)
            else:
                step_tids.append(str(tid).strip())

    print("=== Step 統計 ===")
    print(f"  Sheet1 總列數 (含 header): {ws.max_row}")
    print(f"  Step 總數: {ws.max_row - 1}")
    print(f"  含 TID 的 Step entry 數: {len(step_tids)}")
    print()

    # Unique TID 統計
    tid_counter = Counter(step_tids)
    print(f"=== Unique TID 數: {len(tid_counter)} ===\n")

    # 排序輸出
    print("=== Unique TID 完整清單 (含使用次數) ===")
    for tid, count in sorted(tid_counter.items()):
        print(f"  {tid:15s} 使用 {count} 次")

    # 分類: 子技術格式 (T\d+.\d+) vs 主技術 (T\d+)
    sub_format = [t for t in tid_counter if re.match(r'^T\d+\.\d+$', t)]
    main_format = [t for t in tid_counter if re.match(r'^T\d+$', t) and t not in sub_format]
    other = [t for t in tid_counter if t not in sub_format and t not in main_format]

    print("\n=== 格式分類 ===")
    print(f"  子技術格式 (T1234.001): {len(sub_format)} 個")
    print(f"  主技術格式 (T1234): {len(main_format)} 個")
    print(f"  其他/異常: {len(other)} 個")

    if other:
        print("\n  其他/異常 TID (需檢查):")
        for t in other:
            print(f"    {t}")


if __name__ == '__main__':
    main()

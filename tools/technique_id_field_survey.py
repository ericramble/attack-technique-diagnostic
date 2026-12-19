"""
Mordor technique ID 欄位盤點

Phase 1.2 Step 3.9b
目的:盤點各 schema 是否在資料中包含 ATT&CK technique ID 標註,以及標註的欄位位置。

規範:
- 純 in-memory,不寫中間檔
- 每檔讀第一行 + 隨機 5 行(共 6 行 sample)
- 只看 top-level + 一層巢狀的 keys 與 string values 中是否含 T 開頭技術 ID

注意:Mordor 資料的 technique ID 標註可能來自:
1. 檔名 (如 cmd_psexec_lsa_secrets.json 對應 T1003.004)
2. 檔內某個 metadata 欄位 (mordorDataset、tags 等)
3. 完全無標註,需從 OTRF Security-Datasets 的 .yaml metadata 對應
"""

import json
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for src.paths
from src.paths import MORDOR_RAW_DIR
from collections import defaultdict

if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')


MORDOR_PATH = MORDOR_RAW_DIR

# ATT&CK technique ID 正規表達式
# - 主技術: T1234
# - 子技術: T1234.001
TECH_ID_PATTERN = re.compile(r'\bT\d{4}(?:\.\d{3})?\b')


def find_tech_ids_in_value(value):
    """遞迴在 value 中找出所有 technique ID,回傳 set"""
    found = set()
    if isinstance(value, str):
        found.update(TECH_ID_PATTERN.findall(value))
    elif isinstance(value, dict):
        for v in value.values():
            found.update(find_tech_ids_in_value(v))
    elif isinstance(value, list):
        for item in value:
            found.update(find_tech_ids_in_value(item))
    return found


def survey_file_for_tech_ids(path: Path):
    """在單檔的前 6 行中找 technique ID 標註,回傳 (sample_size, found_ids, fields_containing_id)"""
    found_ids = set()
    fields_with_id = set()  # 哪些 top-level 欄位曾出現過 technique ID
    sample_size = 0

    try:
        with open(path, 'r', encoding='utf-8') as f:
            for i, line in enumerate(f):
                if i >= 6:
                    break
                line = line.strip()
                if not line:
                    continue

                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue

                if not isinstance(obj, dict):
                    continue

                sample_size += 1

                # 逐個 top-level key 檢查
                for key, value in obj.items():
                    ids_in_field = find_tech_ids_in_value(value)
                    if ids_in_field:
                        found_ids.update(ids_in_field)
                        fields_with_id.add(key)

        return (sample_size, found_ids, fields_with_id)

    except Exception as e:
        return (0, set(), set())


def main():
    json_files = sorted(MORDOR_PATH.rglob("*.json"))
    print(f"=== Mordor technique ID 欄位盤點 ===")
    print(f"檔案總數: {len(json_files)}")
    print(f"每檔 sample 6 行")
    print()

    files_with_tech_ids = []
    files_without_tech_ids = []
    field_counter = defaultdict(int)  # 哪些欄位最常含 technique ID

    for path in json_files:
        sample_size, found_ids, fields = survey_file_for_tech_ids(path)
        if found_ids:
            files_with_tech_ids.append((path.name, sorted(found_ids), sorted(fields)))
            for f in fields:
                field_counter[f] += 1
        else:
            files_without_tech_ids.append(path.name)

    print(f"=== 統計 ===")
    print(f"含 technique ID 標註的檔案: {len(files_with_tech_ids)} / {len(json_files)}")
    print(f"無 technique ID 標註的檔案: {len(files_without_tech_ids)} / {len(json_files)}")
    print()

    if field_counter:
        print(f"=== 含 technique ID 的 top-level 欄位分布 ===")
        for field, count in sorted(field_counter.items(), key=lambda x: -x[1]):
            print(f"  {field:40s} {count:3d} 檔")
        print()

    print(f"=== 含標註的檔案範例(前 10 個) ===")
    for fname, ids, fields in files_with_tech_ids[:10]:
        print(f"  {fname}")
        print(f"    IDs: {ids}")
        print(f"    Fields: {fields}")

    if files_without_tech_ids:
        print(f"\n=== 無標註的檔案範例(前 10 個) ===")
        for fname in files_without_tech_ids[:10]:
            print(f"  {fname}")
        if len(files_without_tech_ids) > 10:
            print(f"  ... 還有 {len(files_without_tech_ids) - 10} 檔")

    print(f"\n=== 結論 ===")
    if not files_with_tech_ids:
        print("[!] 全部檔案都不含 technique ID 標註,需從外部 metadata (檔名 / .yaml) 對應")
    elif files_without_tech_ids:
        print(f"[WARN] {len(files_without_tech_ids)} 檔無內嵌 technique ID,需混合策略")
    else:
        print("[OK] 全部檔案都含 technique ID 標註")


if __name__ == '__main__':
    main()

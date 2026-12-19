"""
Mordor schema 普查工具

Phase 1.2 Step 3.9
目的:對 Mordor 全 .json 檔案做 schema 分類,輸出統計報告

規範:
- 純 in-memory 處理,不寫任何中間檔
- 每檔僅讀第一行 NDJSON
- 不解析事件內容,只看 top-level keys
- 輸出僅 stdout,不寫檔
"""

import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for src.paths
from src.paths import MORDOR_RAW_DIR
from collections import Counter, defaultdict

# 解決 Windows cp950 主控台對 emoji 編碼問題
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')


MORDOR_PATH = MORDOR_RAW_DIR


def classify_schema(top_keys: set) -> str:
    """依 CAV-007 規則分類 schema"""
    # 規則 1: ECS 7.x (winlog 或 ecs 鍵)
    if 'winlog' in top_keys or 'ecs' in top_keys:
        return 'ECS_7x'

    # 規則 2: winlogbeat 6.x pre-ECS
    if '@metadata' in top_keys and 'event_id' in top_keys and 'event_data' in top_keys:
        return 'winlogbeat_6x_preECS'

    # 規則 3: NXLog hybrid
    if '@version' in top_keys and 'EventReceivedTime' in top_keys:
        return 'NXLog_hybrid'

    # 規則 4: OTRF custom flat
    if 'EventID' in top_keys and '@timestamp' not in top_keys:
        return 'OTRF_flat'

    # 規則 5: OTRF custom flat v2 (有 @timestamp 的變體)
    # 特徵: 有 @timestamp + EventID,但無 @metadata、無 @version、無 winlog、無 ecs
    if ('@timestamp' in top_keys
        and 'EventID' in top_keys
        and '@metadata' not in top_keys
        and '@version' not in top_keys
        and 'winlog' not in top_keys
        and 'ecs' not in top_keys):
        return 'OTRF_flat_v2'

    # 規則 6: Unknown — 旗標出來
    return 'UNKNOWN'


def survey_file(path: Path) -> tuple[str, set]:
    """讀單檔第一行,回傳 (schema_class, top_level_keys)"""
    try:
        with open(path, 'r', encoding='utf-8') as f:
            first_line = f.readline().strip()

        if not first_line:
            return ('EMPTY_FILE', set())

        # 嘗試 NDJSON (單行 JSON)
        try:
            obj = json.loads(first_line)
        except json.JSONDecodeError:
            # 可能是 JSON Array,跳過或標記
            return ('PARSE_ERROR', set())

        if not isinstance(obj, dict):
            return ('NOT_DICT', set())

        top_keys = set(obj.keys())
        schema = classify_schema(top_keys)
        return (schema, top_keys)

    except PermissionError:
        # CAV-008: AV 攔截
        return ('AV_BLOCKED', set())
    except Exception as e:
        return (f'ERROR_{type(e).__name__}', set())


def main():
    json_files = list(MORDOR_PATH.rglob("*.json"))
    print(f"=== Mordor schema 普查 ===")
    print(f"資料夾: {MORDOR_PATH}")
    print(f"檔案總數: {len(json_files)}")
    print()

    schema_counter = Counter()
    files_by_schema = defaultdict(list)
    unknown_keys_samples = []  # 收集 UNKNOWN 的 top_keys 供分析

    for path in json_files:
        schema, top_keys = survey_file(path)
        schema_counter[schema] += 1
        files_by_schema[schema].append(path.name)

        if schema == 'UNKNOWN':
            unknown_keys_samples.append((path.name, sorted(top_keys)))

    # 輸出統計
    print(f"=== Schema 分布 ===")
    for schema, count in schema_counter.most_common():
        pct = count / len(json_files) * 100
        print(f"  {schema:30s} {count:3d} 檔 ({pct:5.1f}%)")
    print()

    # 各 schema 的檔案範例(各取 3 個)
    print(f"=== 各 Schema 檔案範例(各 3 個) ===")
    for schema, files in files_by_schema.items():
        print(f"\n[{schema}] ({len(files)} 檔)")
        for f in sorted(files)[:3]:
            print(f"  - {f}")
        if len(files) > 3:
            print(f"  ... 還有 {len(files) - 3} 檔")

    # UNKNOWN 詳情
    if unknown_keys_samples:
        print(f"\n=== UNKNOWN schema 詳情(全列) ===")
        for fname, keys in unknown_keys_samples:
            print(f"\n  檔案: {fname}")
            print(f"  Top-level keys: {keys}")
    else:
        print(f"\n=== [OK] 無 UNKNOWN schema,5 種規則涵蓋全部 ===")

    # 結論
    print(f"\n=== 結論 ===")
    if 'UNKNOWN' not in schema_counter and 'PARSE_ERROR' not in schema_counter:
        print("[OK] CAV-007 的 5 種 schema 規則涵蓋全部 Mordor 檔案")
    else:
        problem_count = schema_counter.get('UNKNOWN', 0) + schema_counter.get('PARSE_ERROR', 0)
        print(f"[WARN]  {problem_count} 個檔案需要進一步調查 (UNKNOWN 或 PARSE_ERROR)")

    if 'AV_BLOCKED' in schema_counter:
        print(f"[WARN]  {schema_counter['AV_BLOCKED']} 個檔案被 AV 攔截 (CAV-008)")


if __name__ == '__main__':
    main()

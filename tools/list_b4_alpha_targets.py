"""
B4-α 待標目標清單產出工具

Phase 1.3 B4-α 開工前置 (路徑 D 開工依據)

目的:
  以可重現程式產出 B4-α 待標的 25 個 Mordor empire_* prefix 完整清單,
  避免憑 transcript 引用 (對齊「資料層必須跑程式產出」原則)。

邏輯:
  1. 列 Mordor 全 63 個 .json 檔
  2. 依 CAV-009 + CAV-010 排除 caldera_* (1) 與 empire_apt3_* (1) → 訓練 pool 61 檔
  3. 讀論文 1 label_mapping.json,取既有 36 prefix
  4. 對 Mordor 61 檔以 longest-prefix 比對 (對齊論文 1 apply_labels.py 邏輯)
  5. 列出未對應的檔名 — 即 B4-α 待標 25 個 (= 61 - 36)
  6. 對 25 個檔做 schema 分類 (重用 mordor_schema_survey.py 的規則),
     驗證 schema 分布與 CAV-009 § 訓練集 schema 分布表一致

驗收:
  - 數量 = 25
  - 全部以 empire_ 開頭
  - schema 分布:NXLog hybrid 20 + winlogbeat 6.x preECS 5

規範:
  - 純 in-memory,不寫任何中間檔
  - 僅 stdout,不寫檔
  - 不解析事件內容,只看 top-level keys (schema 分類)
"""

import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for src.paths
from src.paths import MORDOR_RAW_DIR, PAPER1_REPO
from collections import Counter

if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')


MORDOR_PATH = MORDOR_RAW_DIR
PAPER1_LABEL_MAPPING = PAPER1_REPO / "data" / "processed" / "labels" / "label_mapping.json"

# CAV-009 + CAV-010: 訓練 pool 排除規則
EXCLUDE_PREFIXES = (
    "caldera_",       # CAV-001 挪論文 3
    "empire_apt3_",   # CAV-010 train/test leakage 防範,作跨粒度測試集
)


def classify_schema(top_keys: set) -> str:
    """依 CAV-007 5-way 規則分類 (與 mordor_schema_survey.py 同步)"""
    if 'winlog' in top_keys or 'ecs' in top_keys:
        return 'ECS_7x'
    if '@metadata' in top_keys and 'event_id' in top_keys and 'event_data' in top_keys:
        return 'winlogbeat_6x_preECS'
    if '@version' in top_keys and 'EventReceivedTime' in top_keys:
        return 'NXLog_hybrid'
    if 'EventID' in top_keys and '@timestamp' not in top_keys:
        return 'OTRF_flat'
    if ('@timestamp' in top_keys
        and 'EventID' in top_keys
        and '@metadata' not in top_keys
        and '@version' not in top_keys
        and 'winlog' not in top_keys
        and 'ecs' not in top_keys):
        return 'OTRF_flat_v2'
    return 'UNKNOWN'


def detect_schema(path: Path) -> str:
    """讀單檔第一行回傳 schema 類別"""
    try:
        with open(path, 'r', encoding='utf-8') as f:
            first_line = f.readline().strip()
        if not first_line:
            return 'EMPTY_FILE'
        try:
            obj = json.loads(first_line)
        except json.JSONDecodeError:
            return 'PARSE_ERROR'
        if not isinstance(obj, dict):
            return 'NOT_DICT'
        return classify_schema(set(obj.keys()))
    except PermissionError:
        return 'AV_BLOCKED'  # CAV-008
    except Exception as e:
        return f'ERROR_{type(e).__name__}'


def longest_prefix_match(filename_stem: str, prefixes_longest_first: list[str]) -> str | None:
    """對齊論文 1 apply_labels.py 的 longest-prefix 邏輯"""
    for prefix in prefixes_longest_first:
        if filename_stem.startswith(prefix):
            return prefix
    return None


def main():
    print("=== B4-α 待標目標清單產出 ===")
    print(f"Mordor 路徑     : {MORDOR_PATH}")
    print(f"論文 1 mapping  : {PAPER1_LABEL_MAPPING}")
    print()

    # Step 1: Mordor 全 63 .json 檔
    all_json = sorted(p.name for p in MORDOR_PATH.glob("*.json"))
    print(f"[Step 1] Mordor 全 .json 檔數:{len(all_json)}")

    # Step 2: 排除 caldera + empire_apt3
    excluded = [n for n in all_json if n.startswith(EXCLUDE_PREFIXES)]
    train_pool = [n for n in all_json if not n.startswith(EXCLUDE_PREFIXES)]
    print(f"[Step 2] 排除規則:{EXCLUDE_PREFIXES}")
    for e in excluded:
        print(f"           - 排除 {e}")
    print(f"           訓練 pool 規模:{len(train_pool)} (預期 61)")
    print()

    # Step 3: 讀論文 1 label_mapping.json
    with open(PAPER1_LABEL_MAPPING, 'r', encoding='utf-8') as f:
        p1_mapping = json.load(f)
    p1_prefixes = list(p1_mapping['label_mappings'].keys())
    p1_prefixes_longest_first = sorted(p1_prefixes, key=len, reverse=True)
    print(f"[Step 3] 論文 1 prefix 數:{len(p1_prefixes)} (預期 36)")
    print(f"           schema_version: {p1_mapping.get('schema_version')}")
    print(f"           mitre_attack_version: {p1_mapping.get('mitre_attack_version')}")
    print()

    # Step 4: longest-prefix 比對
    matched: list[tuple[str, str]] = []      # (filename, p1_prefix)
    unmatched: list[str] = []                 # filenames with no p1 prefix
    for fname in train_pool:
        stem = fname[:-5] if fname.endswith('.json') else fname
        p1_match = longest_prefix_match(stem, p1_prefixes_longest_first)
        if p1_match:
            matched.append((fname, p1_match))
        else:
            unmatched.append(fname)

    print(f"[Step 4] longest-prefix 比對結果:")
    print(f"           已對應論文 1 prefix:{len(matched)} (預期 36)")
    print(f"           B4-α 待標 (差集)  :{len(unmatched)} (預期 25)")
    print()

    # Step 5: 列出 25 個未對應檔名 + schema 分類
    print(f"[Step 5] B4-α 待標 25 個檔名 + schema:")
    print(f"           {'-' * 90}")
    schema_counter = Counter()
    empire_prefix_check = []
    for fname in sorted(unmatched):
        path = MORDOR_PATH / fname
        schema = detect_schema(path)
        schema_counter[schema] += 1
        empire_prefix_check.append(fname.startswith("empire_"))
        print(f"           {fname:<75s} {schema}")
    print(f"           {'-' * 90}")
    print()

    # Step 6: 驗收
    print(f"[Step 6] 驗收:")
    count_ok = (len(unmatched) == 25)
    print(f"           數量 = 25                    : {'[OK]' if count_ok else '[FAIL]'} (實際 {len(unmatched)})")

    all_empire = all(empire_prefix_check) and len(empire_prefix_check) > 0
    non_empire = [unmatched[i] for i, ok in enumerate(empire_prefix_check) if not ok]
    print(f"           全部 empire_ 開頭            : {'[OK]' if all_empire else '[FAIL]'}")
    if non_empire:
        for n in non_empire:
            print(f"             - 非 empire_ 起首:{n}")

    schema_dist_ok = (
        schema_counter.get('NXLog_hybrid', 0) == 20
        and schema_counter.get('winlogbeat_6x_preECS', 0) == 5
        and sum(schema_counter.values()) == len(unmatched)
    )
    print(f"           schema = NXLog 20 + wb6x 5   : {'[OK]' if schema_dist_ok else '[FAIL]'}")
    print(f"           實際 schema 分布:")
    for schema, count in schema_counter.most_common():
        print(f"             - {schema:<25s} {count}")
    print()

    # 統計總覽
    print(f"=== 結論 ===")
    if count_ok and all_empire and schema_dist_ok:
        print("[OK] B4-α 待標清單已驗證,可進入階段 1 spec")
    else:
        print("[WARN] 驗收未通過,請檢視上方 [FAIL] 項目")


if __name__ == '__main__':
    main()

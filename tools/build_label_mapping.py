"""
論文 2 label_mapping.json 整合工具

Phase 1.3 B4-α 收尾 Step A

裁示 (選項 b):
  論文 2 自有 label_mapping.json (61 entries) 作為 source of truth,
  論文 1 後續同步 (Step E,本步驟不涉及論文 1)。

邏輯:
  1. 唯讀載入論文 1 label_mapping.json (36 entries)
  2. 載入階段 1 凍結 paper2_label_mapping_research_judgement.json (25 entries)
  3. 從階段 1 7 欄結構抽取 3 欄 (technique_id / technique_name / tactic)
     對齊論文 1 schema;confidence/reasoning/source_url 等審查欄位保留在中間檔
  4. 合併 36 + 25 = 61 entries (alphabetical sort)
  5. 完整性驗證:
     - 61 unique prefix,無重複
     - 每個 entry 含 3 欄
     - 無 prefix 互為 longest-prefix 邊界衝突 (對齊 apply_labels.py:35-49)
  6. 規則 5 驗證: 論文 1 36 entries 在合併過程中完全不變
  7. 寫入論文 2 data/processed/labels/label_mapping.json + provenance + metadata

不做的事:
  - 不修改論文 1 任何檔案 (純唯讀載入)
  - 不修改 paper2_label_mapping_research_judgement.json (中間檔)
  - 不寫 freeze test (Step B 才做)
"""

import json
import sys
from collections import Counter
from pathlib import Path

if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')


PAPER1_LABEL_MAPPING = Path(
    r"D:\Research Project\paper1-bilstm-transformer-attack-prediction"
    r"\data\processed\labels\label_mapping.json"
)
RESEARCH_JUDGEMENT_PATH = Path(
    r"D:\Research Project\paper2-cross-granularity-mamba"
    r"\data\processed\labels\paper2_label_mapping_research_judgement.json"
)
OUTPUT_PATH = Path(
    r"D:\Research Project\paper2-cross-granularity-mamba"
    r"\data\processed\labels\label_mapping.json"
)

UPDATED_DATE = "2026-05-12"


def load_paper1_mapping() -> dict:
    """唯讀載入論文 1 label_mapping.json"""
    with open(PAPER1_LABEL_MAPPING, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_paper2_research_judgement() -> dict:
    """載入階段 1 凍結"""
    with open(RESEARCH_JUDGEMENT_PATH, 'r', encoding='utf-8') as f:
        return json.load(f)


def extract_3_field_entries(stage1_entries: dict) -> dict:
    """階段 1 entries (含 7 欄) → 3 欄 (technique_id / technique_name / tactic)"""
    return {
        prefix: {
            "technique_id": entry["technique_id"],
            "technique_name": entry["technique_name"],
            "tactic": entry["tactic"],
        }
        for prefix, entry in stage1_entries.items()
    }


def verify_completeness(merged_mappings: dict):
    """完整性: 61 entries + 無重複 + 3 欄齊備"""
    assert len(merged_mappings) == 61, (
        f"預期 61 entries,實際 {len(merged_mappings)}"
    )
    assert len(set(merged_mappings.keys())) == 61, "重複 prefix"
    for prefix, entry in merged_mappings.items():
        for required in ("technique_id", "technique_name", "tactic"):
            assert required in entry, f"{prefix} 缺欄位 {required}"


def verify_prefix_boundary(merged_mappings: dict):
    """邊界檢查: 對齊 apply_labels.py:35-49 longest-prefix + 邊界檢查邏輯

    若 long.startswith(short),則 long[len(short)] 必為 '_' 或 '.',
    否則 prefix 偷渡 (e.g., 'cmd_create' 誤中 'cmd_create_and_modify')。
    """
    sorted_prefixes = sorted(merged_mappings.keys(), key=len, reverse=True)
    conflicts = []
    for i, long_prefix in enumerate(sorted_prefixes):
        for short_prefix in sorted_prefixes[i + 1:]:
            if long_prefix == short_prefix:
                continue
            if long_prefix.startswith(short_prefix):
                next_char = long_prefix[len(short_prefix)]
                if next_char not in ("_", "."):
                    conflicts.append((long_prefix, short_prefix, next_char))
    if conflicts:
        msg = "; ".join(
            f"{lp} vs {sp} (next='{nc}')" for lp, sp, nc in conflicts
        )
        raise AssertionError(f"prefix 邊界衝突: {msg}")


def verify_paper1_unchanged(paper1_data: dict, merged_mappings: dict):
    """規則 5: 論文 1 36 entries 在合併過程完全不變"""
    paper1_mappings = paper1_data["label_mappings"]
    for prefix, entry in paper1_mappings.items():
        assert prefix in merged_mappings, f"論文 1 prefix 缺失: {prefix}"
        assert merged_mappings[prefix] == entry, (
            f"論文 1 entry 在合併過程中被改動: {prefix}\n"
            f"  原:    {entry}\n"
            f"  合併版: {merged_mappings[prefix]}"
        )


def compute_metadata(merged_mappings: dict) -> dict:
    """產出 metadata 統計"""
    techniques = {e["technique_id"] for e in merged_mappings.values()}
    tactics = {e["tactic"] for e in merged_mappings.values()}
    tactic_dist = Counter(e["tactic"] for e in merged_mappings.values())
    return {
        "total_labels": len(merged_mappings),
        "unique_techniques": len(techniques),
        "unique_tactics": len(tactics),
        "tactic_distribution": dict(tactic_dist.most_common()),
    }


def main():
    print("=== 論文 2 label_mapping.json 整合 (B4-α 收尾 Step A) ===")
    print(f"裁示: 選項 b (論文 2 自有 label_mapping.json,Step E 同步論文 1)")
    print()

    # Step 1: 載入論文 1 (唯讀)
    print(f"[Step 1] 載入論文 1 label_mapping.json (唯讀)")
    paper1 = load_paper1_mapping()
    paper1_mappings = paper1["label_mappings"]
    print(f"  路徑: {PAPER1_LABEL_MAPPING}")
    print(f"  paper1 entries        : {len(paper1_mappings)}")
    print(f"  paper1 schema_version : {paper1.get('schema_version')}")
    print(f"  paper1 created_date   : {paper1.get('created_date')}")
    if len(paper1_mappings) != 36:
        print(f"  [FAIL] 預期 36 entries,實際 {len(paper1_mappings)}")
        sys.exit(1)
    print()

    # Step 2: 載入階段 1 凍結
    print(f"[Step 2] 載入階段 1 研究判斷凍結")
    rj = load_paper2_research_judgement()
    rj_entries = rj["entries"]
    print(f"  路徑: {RESEARCH_JUDGEMENT_PATH}")
    print(f"  paper2 entries (7 欄): {len(rj_entries)}")
    if len(rj_entries) != 25:
        print(f"  [FAIL] 預期 25 entries,實際 {len(rj_entries)}")
        sys.exit(1)
    print()

    # Step 3: 抽 3 欄
    paper2_3field = extract_3_field_entries(rj_entries)
    print(f"[Step 3] 從階段 1 抽取 3 欄 schema (對齊論文 1)")
    print(f"  抽取後 entries        : {len(paper2_3field)}")
    print(f"  保留的審查欄位        : confidence/reasoning/source_url/verified_date 仍在中間檔")
    print()

    # Step 4: 合併 + sort
    overlap = set(paper1_mappings.keys()) & set(paper2_3field.keys())
    if overlap:
        print(f"[FAIL] 論文 1 與論文 2 prefix 重疊: {overlap}")
        sys.exit(1)
    merged_unsorted = {**paper1_mappings, **paper2_3field}
    merged_mappings = dict(sorted(merged_unsorted.items()))
    print(f"[Step 4] 合併 36 + 25 = {len(merged_mappings)} entries (alphabetical sort)")
    print()

    # Step 5: 完整性驗證
    print(f"[Step 5] 完整性驗證")
    verify_completeness(merged_mappings)
    print(f"  [OK] 61 entries,無重複 prefix,3 欄齊備")
    verify_prefix_boundary(merged_mappings)
    print(f"  [OK] 邊界檢查通過 (longest-prefix 互不衝突)")
    verify_paper1_unchanged(paper1, merged_mappings)
    print(f"  [OK] 論文 1 36 entries 完整保留 (規則 5 驗證)")
    print()

    # Step 6: metadata
    metadata = compute_metadata(merged_mappings)
    print(f"[Step 6] Metadata 統計")
    print(f"  total_labels      : {metadata['total_labels']}")
    print(f"  unique_techniques : {metadata['unique_techniques']}")
    print(f"  unique_tactics    : {metadata['unique_tactics']}")
    print(f"  tactic_distribution:")
    for tactic, count in metadata["tactic_distribution"].items():
        print(f"    {tactic:30s} {count}")
    print()

    # Step 7: 寫入
    output = {
        "schema_version": "1.0",
        "mitre_attack_version": "v15.1",
        "created_date": paper1.get("created_date", "2026-04-25"),
        "updated_date": UPDATED_DATE,
        "description": (
            "MITRE ATT&CK technique 標註對照表,涵蓋 Mordor 61 檔訓練集 "
            "(排除 caldera + empire_apt3),共用於論文 1 (BiLSTM/Transformer baseline) "
            "與論文 2 (跨粒度 cross-granularity)。schema 沿用論文 1 "
            "(paper1-bilstm-transformer-attack-prediction)。"
        ),
        "provenance": {
            "paper1_36_entries": (
                "由論文 1 Phase 1.3 (2026-04-25) 人工研判建立。"
                "schema 結構作為論文 2 沿用基礎。"
            ),
            "paper2_25_entries": (
                "由論文 2 Phase 1.3 B4-α (2026-05-12) 階段 1 (research judgement) + "
                "階段 2 (OTRF metadata cross-validation) + 階段 3 (二次研判) 建立。"
                "詳見 data/processed/labels/paper2_label_mapping_research_judgement.json + "
                "otrf_baseline_crosscheck_report.md。"
            ),
        },
        "label_mappings": merged_mappings,
        "metadata": metadata,
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    file_size = OUTPUT_PATH.stat().st_size
    print(f"[Step 7] 寫入論文 2 label_mapping.json")
    print(f"  路徑: {OUTPUT_PATH}")
    print(f"  大小: {file_size:,} bytes")
    print()

    print(f"=== 結論 ===")
    print(f"[OK] 61 entries 合併寫入成功,所有驗證通過")


if __name__ == '__main__':
    main()

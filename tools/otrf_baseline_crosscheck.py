"""
OTRF baseline cross-check 工具

Phase 1.3 Step 1.3.11 (B4-α 階段 3 對照驗證)

目的:
  將 階段 1 研究判斷結果 (paper2_label_mapping_research_judgement.json) 與
  階段 2 OTRF metadata 索引 (otrf_metadata_index.json) 做交叉比對,
  分類成五類 + 標記 5 個無 OTRF 對照 entries。

路徑 D 約束:
  - 主來源仍是研究判斷,OTRF 為對照
  - 本工具只產 raw 對照數據,二次研判 (Step 3b) 由人工進行
  - 不修改 階段 1 凍結檔

五分類規則:
  - EXACT_MATCH: research_tid in otrf_tids (含 sub-technique)
  - RESEARCH_MORE_SPECIFIC: research = Tx.NNN, otrf 僅 Tx (主技術無 sub)
  - OTRF_MORE_SPECIFIC: research 僅 Tx, otrf = Tx.NNN
  - DIFFERENT_SUBTECHNIQUE: 同 parent 不同 sub (e.g., T1003.001 vs T1003.002)
  - DIFFERENT_PARENT: parent 不同 (e.g., T1003 vs T1136)

輸出:
  - stdout 統計 + 不一致 entries 詳細清單
  - data/processed/labels/otrf_baseline_crosscheck_intermediate.json (中間結構化結果)
"""

import json
import sys
from pathlib import Path
from collections import Counter

if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for src.paths
from src.paths import REPO_ROOT
STAGE1_PATH = REPO_ROOT / "data/processed/labels/paper2_label_mapping_research_judgement.json"
OTRF_INDEX_PATH = REPO_ROOT / "data/processed/labels/otrf_metadata_index.json"
OUTPUT_PATH = REPO_ROOT / "data/processed/labels/otrf_baseline_crosscheck_intermediate.json"


def parse_tid(tid: str) -> tuple[str, str | None]:
    """T1003.001 → ('T1003', '001');T1047 → ('T1047', None)"""
    if not tid or not tid.startswith("T"):
        return (tid or "", None)
    parts = tid.split(".", 1)
    return (parts[0], parts[1] if len(parts) == 2 else None)


def classify_match(research_tid: str, otrf_tids: list[str]) -> dict:
    """對單個 entry 做五分類"""
    if not otrf_tids:
        return {"category": "NO_OTRF_TID", "matched_otrf_tid": None}

    # 先檢查 EXACT_MATCH
    if research_tid in otrf_tids:
        return {"category": "EXACT_MATCH", "matched_otrf_tid": research_tid}

    research_parent, research_sub = parse_tid(research_tid)

    # 對每個 otrf_tid 計算分類,取「最近」的(優先順序: more_specific > different_sub > different_parent)
    priority = {
        "RESEARCH_MORE_SPECIFIC": 1,
        "OTRF_MORE_SPECIFIC": 2,
        "DIFFERENT_SUBTECHNIQUE": 3,
        "DIFFERENT_PARENT": 4,
    }
    best = ("DIFFERENT_PARENT", otrf_tids[0])

    for otrf_tid in otrf_tids:
        otrf_parent, otrf_sub = parse_tid(otrf_tid)

        if research_parent != otrf_parent:
            cat = "DIFFERENT_PARENT"
        elif research_sub and not otrf_sub:
            cat = "RESEARCH_MORE_SPECIFIC"
        elif not research_sub and otrf_sub:
            cat = "OTRF_MORE_SPECIFIC"
        elif research_sub and otrf_sub and research_sub != otrf_sub:
            cat = "DIFFERENT_SUBTECHNIQUE"
        else:
            # research_sub == otrf_sub 但 EXACT 已先攔截,理論不會走到
            cat = "EXACT_MATCH"

        if priority[cat] < priority[best[0]]:
            best = (cat, otrf_tid)

    return {"category": best[0], "matched_otrf_tid": best[1]}


def main():
    print("=== OTRF baseline cross-check ===")
    print("階段 3 Step 3a + 3c (五分類 + 無 OTRF 對照標記)")
    print()

    # 載入兩個輸入檔
    with open(STAGE1_PATH, 'r', encoding='utf-8') as f:
        stage1 = json.load(f)
    with open(OTRF_INDEX_PATH, 'r', encoding='utf-8') as f:
        otrf_index = json.load(f)

    research_entries = stage1["entries"]
    otrf_matches = otrf_index["matches"]
    otrf_unmatched = set(otrf_index["unmatched"])

    print(f"[Step 1] 載入輸入")
    print(f"  研究判斷 entries: {len(research_entries)}")
    print(f"  OTRF matched   : {len(otrf_matches)}")
    print(f"  OTRF unmatched : {len(otrf_unmatched)}")
    print()

    # Step 3a: 20 matched 做五分類
    print(f"[Step 2] Step 3a 五分類")
    classified: dict[str, dict] = {}
    category_counter: Counter = Counter()

    for prefix, otrf_match in otrf_matches.items():
        if prefix not in research_entries:
            print(f"  [WARN] OTRF 有但 stage1 無: {prefix}")
            continue

        research_tid = research_entries[prefix]["technique_id"]
        otrf_tids = [
            am.get("full_tid")
            for am in (otrf_match.get("otrf_attack_mappings") or [])
            if am.get("full_tid")
        ]

        result = classify_match(research_tid, otrf_tids)
        category_counter[result["category"]] += 1

        classified[prefix] = {
            "research_tid": research_tid,
            "research_confidence": research_entries[prefix]["confidence"],
            "otrf_tids": otrf_tids,
            "otrf_yaml_id": otrf_match.get("yaml_id"),
            "category": result["category"],
            "matched_otrf_tid": result["matched_otrf_tid"],
        }

    # Step 3c: 5 unmatched 標記
    print(f"[Step 3] Step 3c 無 OTRF 對照標記")
    unmatched_marks: dict[str, dict] = {}
    for prefix in otrf_unmatched:
        if prefix not in research_entries:
            print(f"  [WARN] OTRF unmatched 有但 stage1 無: {prefix}")
            continue
        unmatched_marks[prefix] = {
            "research_tid": research_entries[prefix]["technique_id"],
            "research_confidence": research_entries[prefix]["confidence"],
            "otrf_status": "no_metadata_available",
            "otrf_note": (
                "OTRF Security-Datasets atomic/_metadata directory does not "
                "contain SDWIN-yaml for this dataset. Likely cause: 2019 early "
                "winlogbeat 6.x preECS data uploaded before OTRF's metadata "
                "system was established."
            ),
        }
    print()

    # 統計輸出
    print(f"[Step 4] 五分類統計 (20 matched)")
    print(f"  {'-' * 60}")
    for cat in [
        "EXACT_MATCH",
        "RESEARCH_MORE_SPECIFIC",
        "OTRF_MORE_SPECIFIC",
        "DIFFERENT_SUBTECHNIQUE",
        "DIFFERENT_PARENT",
        "NO_OTRF_TID",
    ]:
        count = category_counter.get(cat, 0)
        rate = count / max(len(otrf_matches), 1) * 100
        bar = "[OK] " if cat == "EXACT_MATCH" else "[**] "
        print(f"  {bar}{cat:30s} {count:3d} ({rate:5.1f}%)")
    print()

    # 不一致 entries 詳細清單 (非 EXACT_MATCH 的)
    inconsistent = {
        p: c for p, c in classified.items() if c["category"] != "EXACT_MATCH"
    }

    print(f"[Step 5] 不一致 entries 詳細 ({len(inconsistent)} 筆,需 Step 3b 二次研判)")
    print(f"  {'-' * 60}")
    for prefix in sorted(inconsistent):
        c = inconsistent[prefix]
        print(f"  [{c['category']}]")
        print(f"    prefix       : {prefix}")
        print(f"    research_tid : {c['research_tid']} (confidence={c['research_confidence']})")
        print(f"    otrf_tids    : {c['otrf_tids']}")
        print(f"    otrf_yaml    : {c['otrf_yaml_id']}")
        print()

    # 失敗門檻檢查
    if len(inconsistent) > 15:
        print(f"[FAIL] 不一致 entries {len(inconsistent)} > 15,觸發 spec 失敗門檻")
        print(f"       階段 1 研究判斷可能有系統性問題,停下回報")
        sys.exit(1)

    # 5 unmatched 列出
    print(f"[Step 6] 無 OTRF 對照 entries ({len(unmatched_marks)} 筆)")
    print(f"  {'-' * 60}")
    for prefix in sorted(unmatched_marks):
        m = unmatched_marks[prefix]
        print(f"  [NO_OTRF] {prefix}")
        print(f"           research_tid: {m['research_tid']} (confidence={m['research_confidence']})")
    print()

    # 輸出中間 JSON
    output = {
        "schema_version": "1.0",
        "stage": "3a + 3c (cross-check raw output, before Step 3b second-pass research judgement)",
        "queried_date": "2026-05-12",
        "purpose": "供 Step 3b 二次研判輸入 + Step 3c 對照報告引用",
        "summary": {
            "total_research_entries": len(research_entries),
            "otrf_matched_count": len(otrf_matches),
            "otrf_unmatched_count": len(otrf_unmatched),
            "category_distribution": dict(category_counter),
            "inconsistent_count": len(inconsistent),
        },
        "classified_matched": classified,
        "unmatched_marks": unmatched_marks,
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"[Step 7] 中間 JSON 輸出")
    print(f"  路徑: {OUTPUT_PATH}")
    print(f"  大小: {OUTPUT_PATH.stat().st_size:,} bytes")
    print()

    # 結論
    exact = category_counter.get("EXACT_MATCH", 0)
    rate = exact / max(len(otrf_matches), 1)
    print(f"=== 結論 ===")
    print(f"一致率 (EXACT_MATCH / 20 matched): {exact}/{len(otrf_matches)} = {rate:.0%}")
    print(f"待 Step 3b 二次研判 entries: {len(inconsistent)}")
    if len(inconsistent) <= 5:
        print(f"[OK] 不一致 entries 在低門檻內,可進 Step 3b 純文字研判")
    elif len(inconsistent) <= 10:
        print(f"[OK] 不一致 entries 在合理範圍,進 Step 3b 二次研判")
    else:
        print(f"[WARN] 不一致 entries 偏多 ({len(inconsistent)}),Step 3b 須仔細評估")


if __name__ == '__main__':
    main()

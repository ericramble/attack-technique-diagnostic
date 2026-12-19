"""APT3 playbook pre-subtechnique → ATT&CK v15.1 TID 映射器。

對齊論文 1 src/preprocessing/apply_labels.py 的「兩層 fail-fast」風格:
  - lookup() 寬鬆: 未知 TID 回 None,呼叫端決定如何處理
  - lookup_batch() 嚴格: 累積全部 unknown 後 raise RuntimeError 含 top-10 診斷

對應的 mapping JSON 由 tools/build_pre_sub_to_sub_mapping.py 生成,凍結於
data/processed/labels/pre_sub_to_v15_mapping.json (38 entries,Phase 1.3 Step 1.3.7a)。

使用範例:
    from pathlib import Path
    from src.preprocessing.pre_sub_mapper import load_mapping, lookup, lookup_batch

    mapping = load_mapping(Path('data/processed/labels/pre_sub_to_v15_mapping.json'))

    # 單筆 (寬鬆)
    entry = lookup('T1077', mapping)
    if entry is None:
        ...                                    # 未知 TID
    elif entry.get('needs_per_step_resolution'):
        ...                                    # status C: 須在 B4 階段做 per-step 細分
    else:
        v15_tid = entry['v15_tid']             # status A/B/D: 直接用

    # 批次 (嚴格,B4 標籤套用會用)
    results = lookup_batch(['T1077', 'T1043', 'T1064'], mapping)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional


def load_mapping(mapping_path: Path) -> Dict[str, Any]:
    """讀取 pre-sub→v15.1 mapping JSON,回傳完整資料 (含 schema metadata 與 mappings)。"""
    with open(mapping_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def lookup(pre_sub_tid: str, mapping: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """寬鬆 lookup:依 pre-sub TID 取對應 entry。

    回傳:
      - None       未在 mapping['mappings'] 內 (sentinel,呼叫端自行處理)
      - dict       完整 entry,含 v15_tid / v15_name / deprecation_status 等欄位
                   status C entry 額外含 needs_per_step_resolution=True
                                 與 v15_subs_available 陣列
    """
    return mapping['mappings'].get(pre_sub_tid)


def lookup_batch(pre_sub_tids: List[str],
                 mapping: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """嚴格 batch lookup:任一 TID 不在 mapping 內即 raise RuntimeError。

    對齊論文 1 apply_labels_to_sequences (line 52-95):全部處理完才 raise,
    raise 訊息含 top-10 unique unknown + 截斷標記。

    回傳:
      - dict[pre_sub_tid → entry]  全部已知
      - status C entry 在結果中保留 needs_per_step_resolution=True,
        呼叫端 (B4) 須據此做 per-step 細分

    Raises:
      RuntimeError: 任一 TID 不在 mapping 內
    """
    results: Dict[str, Dict[str, Any]] = {}
    unknown: List[str] = []

    for tid in pre_sub_tids:
        entry = lookup(tid, mapping)
        if entry is None:
            unknown.append(tid)
            continue
        results[tid] = entry

    if unknown:
        unique_unknown = sorted(set(unknown))
        raise RuntimeError(
            f'發現 {len(unknown)} 個 pre-sub TID 不在 mapping 內'
            f' (預期 38 個 unique TID,APT3 playbook 範圍)。'
            f'唯一未知 TID({len(unique_unknown)} 個):\n  '
            + '\n  '.join(unique_unknown[:10])
            + ('\n  ...' if len(unique_unknown) > 10 else '')
        )

    return results

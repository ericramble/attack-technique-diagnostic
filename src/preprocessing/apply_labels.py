# -*- coding: utf-8 -*-
"""把 MITRE ATT&CK technique 標籤套用到序列 pkl (A2 複用適配)。

Adapted from paper 1 src/preprocessing/apply_labels.py (commit 4bf8e84,
Phase 1.3 frozen). 完整複製 paper 1 邏輯, 僅變動:
  - module docstring 註明來源 + 對照表 entries 從 36 (paper 1) 改為 61 (paper 2)
  - 其餘 (load_label_mapping / find_label / apply_labels_to_sequences / main)
    完全沿用 paper 1 邏輯, 規則 5「沿用論文 1 處理邏輯」

對照表: `data/processed/labels/label_mapping.json` (61 條 prefix → label,
B4-α 合併 paper 1 36 + paper 2 25 後凍結, Phase 1.3 Step 1.3.16)。
匹配方式: longest-prefix 比對 + 邊界檢查 (避免 'cmd_create' 誤中 'cmd_create_and_modify')。

使用:
    python -m src.preprocessing.apply_labels strategy_a/sequences.pkl
    python -m src.preprocessing.apply_labels strategy_b/sequences.pkl
    python -m src.preprocessing.apply_labels strategy_b/sequences_alpha_baseline.pkl

每個序列會新增三個欄位:
    label_technique_id   (e.g. 'T1003.001')
    label_technique_name (e.g. 'OS Credential Dumping: LSASS Memory')
    label_tactic         (e.g. 'Credential Access')
"""
from __future__ import annotations

import argparse
import json
import pickle
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional


def load_label_mapping(mapping_path: Path) -> Dict[str, Dict[str, str]]:
    """讀取 JSON 對照表,回傳 prefix → label dict。"""
    with open(mapping_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data['label_mappings']


def find_label(source_file: str,
               mapping: Dict[str, Dict[str, str]]) -> Optional[Dict[str, str]]:
    """以最長前綴匹配找出對應的 label。

    流程:
      1. 去掉 .json 副檔名
      2. 將所有 mapping key 依長度由長到短排序
      3. 逐一檢查 base.startswith(key),並驗證匹配邊界 (避免 prefix 偷渡)
    """
    base = source_file[:-5] if source_file.endswith('.json') else source_file
    for key in sorted(mapping.keys(), key=len, reverse=True):
        if base.startswith(key):
            # 邊界檢查: 匹配後下一個字元必須是 '_' 或 '.' 或結尾
            if len(base) == len(key) or base[len(key)] in ('_', '.'):
                return mapping[key]
    return None


def apply_labels_to_sequences(sequences_pkl_path: Path,
                              mapping_path: Path,
                              output_path: Path) -> Dict[str, Any]:
    """載入序列、套用 label、存回。未匹配 raise RuntimeError。"""
    with open(sequences_pkl_path, 'rb') as f:
        sequences: List[Dict[str, Any]] = pickle.load(f)

    mapping = load_label_mapping(mapping_path)

    unmatched_files: List[str] = []
    for s in sequences:
        src = s.get('source_file', '')
        label = find_label(src, mapping)
        if label is None:
            unmatched_files.append(src)
            continue
        s['label_technique_id'] = label['technique_id']
        s['label_technique_name'] = label['technique_name']
        s['label_tactic'] = label['tactic']

    if unmatched_files:
        unique_unmatched = sorted(set(unmatched_files))
        raise RuntimeError(
            f'發現 {len(unmatched_files)} 個序列無法匹配 label。'
            f'唯一未匹配 source_file ({len(unique_unmatched)} 個):\n  '
            + '\n  '.join(unique_unmatched[:10])
            + ('\n  ...' if len(unique_unmatched) > 10 else '')
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'wb') as f:
        pickle.dump(sequences, f, protocol=pickle.HIGHEST_PROTOCOL)

    technique_dist = Counter(s['label_technique_id'] for s in sequences)
    tactic_dist = Counter(s['label_tactic'] for s in sequences)

    return {
        'n_sequences': len(sequences),
        'unique_techniques': len(technique_dist),
        'unique_tactics': len(tactic_dist),
        'technique_distribution': dict(technique_dist),
        'tactic_distribution': dict(tactic_dist),
        'output_path': str(output_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description='把 MITRE ATT&CK 標籤套用到序列 pkl')
    parser.add_argument(
        'sequences_path', type=str,
        help='序列 pkl 路徑。可絕對路徑,或相對於 data/processed/')
    parser.add_argument(
        '--mapping', type=str, default=None,
        help='對照表路徑。預設 data/processed/labels/label_mapping.json')
    parser.add_argument(
        '--output', type=str, default=None,
        help='輸出路徑。預設覆寫輸入檔')
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[2]
    data_processed = project_root / 'data' / 'processed'

    seq_path = Path(args.sequences_path)
    if not seq_path.is_absolute():
        seq_path = (data_processed / args.sequences_path).resolve()

    mapping_path = (Path(args.mapping).resolve()
                    if args.mapping
                    else data_processed / 'labels' / 'label_mapping.json')

    out_path = (Path(args.output).resolve()
                if args.output
                else seq_path)

    print(f'[info] 序列檔: {seq_path}')
    print(f'[info] 對照表: {mapping_path}')
    print(f'[info] 輸出檔: {out_path}')

    stats = apply_labels_to_sequences(seq_path, mapping_path, out_path)

    print(f'[info] 序列總數: {stats["n_sequences"]:,}')
    print(f'[info] 唯一 technique: {stats["unique_techniques"]}')
    print(f'[info] 唯一 tactic   : {stats["unique_tactics"]}')

    print('[info] tactic 分布:')
    for t, c in sorted(stats['tactic_distribution'].items(), key=lambda x: -x[1]):
        print(f'    {c:>4d}  {t}')

    print('[info] technique 分布 (依數量排序):')
    for tid, c in sorted(stats['technique_distribution'].items(), key=lambda x: -x[1]):
        print(f'    {c:>4d}  {tid}')


if __name__ == '__main__':
    main()

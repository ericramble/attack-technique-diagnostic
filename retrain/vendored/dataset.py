# Copied unchanged from the first-stage repository, src/data/dataset.py at commit a586de4.
# Do not edit here; see retrain/README.md.
# -*- coding: utf-8 -*-
"""TTP 序列 Dataset（Phase 2.2 子任務 D）。

把 `data/processed/strategy_*/sequences.pkl` 包成 PyTorch Dataset：
  * Tokens 預先用 Vocabulary 編碼（offline，加速 __getitem__）
  * 長序列採 pre+post truncate（前 max_len/2 + 後 max_len/2）
  * 短序列採 post-pad（補 PAD=0 至 max_seq_length）
  * Label：technique_id → int via label2id

設計依據：`docs/phase_2_plan.md` § 3 (Phase 2.2)。
"""
from __future__ import annotations

import json
import pickle
from pathlib import Path
from typing import Any, Dict, List, Tuple, Union

import torch
from torch.utils.data import Dataset

from .vocabulary import PAD_ID, Vocabulary


PathLike = Union[str, Path]


# --------------------------------------------------------------------------- #
# 工具函式
# --------------------------------------------------------------------------- #
def _truncate_pre_post(token_ids: List[int], max_len: int = 256) -> List[int]:
    """長序列保留前 max_len//2 + 後 max_len//2，短序列原樣回傳。

    範例 (max_len=256)：
      len=300 → tokens[:128] + tokens[-128:]   (return len = 256)
      len=100 → tokens                          (return len = 100)
    """
    if len(token_ids) <= max_len:
        return list(token_ids)
    half = max_len // 2
    return list(token_ids[:half]) + list(token_ids[-half:])


def _pad_to_max(token_ids: List[int], max_len: int = 256,
                pad_id: int = PAD_ID) -> List[int]:
    """post-pad 至 max_len。若已 ≥ max_len，截到 max_len。"""
    if len(token_ids) >= max_len:
        return list(token_ids[:max_len])
    return list(token_ids) + [pad_id] * (max_len - len(token_ids))


def build_label2id(label_mapping_json_path: PathLike) -> Tuple[Dict[str, int], Dict[int, str]]:
    """從 label_mapping.json 收集所有唯一 technique_id，排序後分配 int id。

    Returns:
        (label2id, id2label) 兩個 dict
        例如 ('T1003.001' → 0, 'T1003.002' → 1, ...)
        Phase 1.3 的 36 條對照中應產生 27 個唯一 technique。
    """
    with open(Path(label_mapping_json_path), 'r', encoding='utf-8') as f:
        data = json.load(f)
    technique_ids = {v['technique_id'] for v in data['label_mappings'].values()}
    sorted_ids = sorted(technique_ids)
    label2id = {tid: i for i, tid in enumerate(sorted_ids)}
    id2label = {i: tid for tid, i in label2id.items()}
    return label2id, id2label


# --------------------------------------------------------------------------- #
# Dataset
# --------------------------------------------------------------------------- #
class TTPSequenceDataset(Dataset):
    """PyTorch Dataset：sequences.pkl + Vocabulary + label2id。

    每個 item 為 dict：
        input_ids   : LongTensor (max_seq_length,)  — 已 encode、truncate、post-pad
        label       : 0-dim LongTensor              — technique_id 對應的 int
        length      : 0-dim LongTensor              — truncate 後 / pad 前的真實長度
        source_file : str                           — 用於 GroupKFold（不轉 tensor）

    NOTE for Phase 3 training:
        DataLoader must use shuffle=True (or SubsetRandomSampler) during training.
        sequences.pkl is ordered by source_file / timestamp, so shuffle=False
        produces batches with low label diversity (verified in
        scripts/smoke_test_dataset.py: a non-shuffled batch of 8 had only 1
        unique label and 1 unique source_file).
    """

    SUPPORTED_TRUNCATE = ('pre_post',)

    def __init__(self,
                 sequences_pkl_path: PathLike,
                 vocab: Vocabulary,
                 label2id: Dict[str, int],
                 max_seq_length: int = 256,
                 truncate_strategy: str = 'pre_post') -> None:
        if truncate_strategy not in self.SUPPORTED_TRUNCATE:
            raise ValueError(
                f'truncate_strategy={truncate_strategy!r} not supported; '
                f'choose one of {self.SUPPORTED_TRUNCATE}')

        with open(Path(sequences_pkl_path), 'rb') as f:
            self.sequences: List[Dict[str, Any]] = pickle.load(f)

        self.vocab = vocab
        self.label2id = label2id
        self.max_seq_length = int(max_seq_length)
        self.truncate_strategy = truncate_strategy

        # Offline 預先 encode 所有 tokens，加速 __getitem__
        self._encoded: List[List[int]] = [
            [vocab.encode(tok) for tok in seq.get('tokens', [])]
            for seq in self.sequences
        ]

    def __len__(self) -> int:
        return len(self.sequences)

    def __getitem__(self, idx: int) -> Dict[str, Any]:
        seq = self.sequences[idx]
        token_ids = self._encoded[idx]

        # 1. truncate
        truncated = _truncate_pre_post(token_ids, self.max_seq_length)
        true_length = len(truncated)

        # 2. post-pad
        padded = _pad_to_max(truncated, self.max_seq_length, PAD_ID)

        # 3. label
        label_str = seq['label_technique_id']
        try:
            label_id = self.label2id[label_str]
        except KeyError as exc:
            raise KeyError(
                f'技術 {label_str!r} 不在 label2id 中（idx={idx}）。'
                f'請確認 label_mapping.json 與 sequences.pkl 對應一致。'
            ) from exc

        return {
            'input_ids': torch.tensor(padded, dtype=torch.long),
            'label': torch.tensor(label_id, dtype=torch.long),
            'length': torch.tensor(true_length, dtype=torch.long),
            'source_file': seq.get('source_file', ''),
        }

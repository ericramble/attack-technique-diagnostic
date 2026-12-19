# Copied unchanged from the first-stage repository, src/models/base.py at commit a586de4.
# Do not edit here; see retrain/README.md.
# -*- coding: utf-8 -*-
"""序列分類模型的共用 base class（Phase 2.3）。

所有後續模型（BiLSTM、Transformer、未來的 Mamba）都繼承自 BaseClassifier，
共用 embedding layer 與參數計數方法，並由子類別實作各自的 forward()。
"""
from __future__ import annotations

import torch
from torch import nn


class BaseClassifier(nn.Module):
    """序列分類模型的 base class。

    提供：
      * 共用的 embedding layer（PAD 位置 padding_idx=0，gradient 不會更新）
      * count_parameters() 工具
      * forward() 由子類別實作（直接呼叫 base 的 forward 會 raise）

    Args:
        vocab_size: vocabulary 大小（含 special tokens）
        num_classes: 分類數量（Phase 1.3 統計為 27）
        embedding_dim: token embedding 維度（預設 64，Phase 2.3 起點）
        pad_token_id: PAD token 的 id（預設 0）
    """

    def __init__(self,
                 vocab_size: int,
                 num_classes: int,
                 embedding_dim: int = 64,
                 pad_token_id: int = 0) -> None:
        super().__init__()
        self.vocab_size = vocab_size
        self.num_classes = num_classes
        self.embedding_dim = embedding_dim
        self.pad_token_id = pad_token_id

        # 共用 embedding layer。padding_idx=pad_token_id 確保 PAD 位置 gradient 為 0
        self.embedding = nn.Embedding(
            num_embeddings=vocab_size,
            embedding_dim=embedding_dim,
            padding_idx=pad_token_id,
        )

    def count_parameters(self) -> int:
        """回傳可訓練參數總數（embedding 含、padding row 也計入）。"""
        return sum(p.numel() for p in self.parameters() if p.requires_grad)

    def forward(self,
                input_ids: torch.Tensor,
                lengths: torch.Tensor) -> torch.Tensor:
        """前向傳遞，子類別必須 override。

        Args:
            input_ids: (batch, seq_len) LongTensor，已 encode + pad 的 token IDs
            lengths : (batch,) LongTensor，每個序列在 padding 之前的真實長度

        Returns:
            logits: (batch, num_classes) FloatTensor
        """
        raise NotImplementedError('子類別必須實作 forward')

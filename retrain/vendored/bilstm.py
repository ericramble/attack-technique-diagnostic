# Copied unchanged from the first-stage repository, src/models/bilstm.py at commit a586de4.
# Do not edit here; see retrain/README.md.
# -*- coding: utf-8 -*-
"""BiLSTM 序列分類模型（Phase 2.3）。

採用「last_hidden pooling」：把最後一層 BiLSTM 的 forward 與 backward 最後 hidden state
concat 起來作為序列表示，再丟進 linear classifier。

預設超參數（Phase 2.3 起點，Phase 3.4 會做消融實驗）：
    embedding_dim = 64
    hidden_dim    = 128  → 雙向 output dim = 256
    num_layers    = 2
    dropout       = 0.3

設計依據：`docs/phase_2_plan.md` § 4 (Phase 2.3)。
"""
from __future__ import annotations

import torch
from torch import nn

from .base import BaseClassifier


class BiLSTMClassifier(BaseClassifier):
    """BiLSTM 分類器，使用 last_hidden pooling。

    Forward dimension flow（B = batch, S = seq_len, E = embedding_dim,
    H = hidden_dim, L = num_layers, C = num_classes）：

        input_ids  (B, S)
            → Embedding                          → (B, S, E)
            → pack_padded_sequence (CPU lengths) → PackedSequence
            → BiLSTM (L layers, bidirectional)   → h_n (2L, B, H)
            → 取最後一層 forward h_n[-2] + backward h_n[-1]
            → concat                             → (B, 2H)
            → Dropout                            → (B, 2H)
            → Linear                             → logits (B, C)

    Args:
        vocab_size   : vocabulary 大小（含 special tokens）
        num_classes  : 分類數量
        embedding_dim: token embedding 維度（預設 64）
        hidden_dim   : LSTM 單向 hidden 維度（預設 128，雙向 → output 256）
        num_layers   : LSTM 層數（預設 2）
        dropout      : LSTM 內部與分類前 Dropout 率（預設 0.3；num_layers=1 時 LSTM 內 dropout 強制 0）
        pad_token_id : PAD token id（預設 0，給 embedding 的 padding_idx 用）
    """

    def __init__(self,
                 vocab_size: int,
                 num_classes: int,
                 embedding_dim: int = 64,
                 hidden_dim: int = 128,
                 num_layers: int = 2,
                 dropout: float = 0.3,
                 pad_token_id: int = 0) -> None:
        super().__init__(
            vocab_size=vocab_size,
            num_classes=num_classes,
            embedding_dim=embedding_dim,
            pad_token_id=pad_token_id,
        )

        self.hidden_dim = hidden_dim
        self.num_layers = num_layers
        self.dropout_rate = dropout

        self.bilstm = nn.LSTM(
            input_size=embedding_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            # PyTorch 限制：num_layers=1 時 LSTM 內部 dropout 必須為 0
            dropout=dropout if num_layers > 1 else 0.0,
            bidirectional=True,
            batch_first=True,
        )

        self.dropout = nn.Dropout(dropout)
        # 雙向 → output dim = hidden_dim * 2
        self.classifier = nn.Linear(hidden_dim * 2, num_classes)

    def forward(self,
                input_ids: torch.Tensor,
                lengths: torch.Tensor) -> torch.Tensor:
        """前向傳遞。

        Args:
            input_ids: (B, S) LongTensor，token IDs（含 padding，PAD=0）
            lengths  : (B,) LongTensor，每個 sequence 在 padding 之前的真實長度

        Returns:
            logits: (B, num_classes) FloatTensor
        """
        # 1. Embedding：(B, S) → (B, S, E)
        emb = self.embedding(input_ids)

        # 2. Pack padded sequence。lengths 必須是 CPU LongTensor（PyTorch 限制）。
        #    enforce_sorted=False → 不要求外部依長度降冪排序，內部會處理。
        packed = nn.utils.rnn.pack_padded_sequence(
            emb,
            lengths.cpu(),
            batch_first=True,
            enforce_sorted=False,
        )

        # 3. BiLSTM：取 final hidden state h_n
        #    h_n shape: (num_layers * 2, B, hidden_dim)
        #    layout 規則（PyTorch doc）：
        #      h_n[-2] = 最後一層 forward direction 的 final hidden  → (B, H)
        #      h_n[-1] = 最後一層 backward direction 的 final hidden → (B, H)
        _, (h_n, _) = self.bilstm(packed)
        last_forward = h_n[-2]
        last_backward = h_n[-1]
        # concat → (B, 2H)
        pooled = torch.cat([last_forward, last_backward], dim=-1)

        # 4. Dropout + Linear classifier → logits
        pooled = self.dropout(pooled)
        logits = self.classifier(pooled)  # (B, num_classes)

        return logits

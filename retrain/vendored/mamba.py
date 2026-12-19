# Copied unchanged from the first-stage repository, src/models/mamba.py at commit a586de4.
# Do not edit here; see retrain/README.md.
# -*- coding: utf-8 -*-
"""Mamba 序列分類模型（論文 2 — Cross-granularity，接進 C3 harness）。

縮法 = **last-valid-token**。資料是 post-padding（PAD 在尾端），所以不能用
out[:, -1]（那是 PAD 位置）；必須用 lengths gather 每筆序列「最後一個有效
token」的 hidden state。Mamba 的 selective scan 是因果掃描（位置 t 的狀態只
依賴 ≤ t 的輸入），配合 last-valid gather，尾端 PAD（在 gather 點 lengths-1
之後）不會污染序列表示，因此 Mamba 內部不需要 padding mask。

介面與 BiLSTMClassifier（last_hidden）/ TransformerClassifier（mean pool）
完全一致，便於 C3 harness 共用訓練 loop：
    forward(input_ids:(B,S), lengths:(B,)) -> logits:(B, num_classes)

Forward dimension flow（B = batch, S = seq_len, E = embedding_dim = d_model,
L = n_layers, C = num_classes）：

    input_ids  (B, S)
        → Embedding（繼承自 BaseClassifier，PAD=0）        → (B, S, E)
        → L 個 pre-norm 殘差 Mamba block：x = x + Mamba(norm(x))
        → final norm                                        → (B, S, E)
        → last-valid gather：idx = clamp(lengths-1, min=0)
          pooled = x[arange(B), idx]                         → (B, E)
        → Dropout → Linear(E, C)                             → logits (B, C)

起始超參（可調，未來做 per-scenario LR / 消融）：
    d_model  = 64   （= embedding_dim，直接吃 embedding 不額外投影）
    n_layers = 2
    d_state  = 16
    d_conv   = 4
    expand   = 2
    dropout  = 0.1  （pooled 前；Mamba block 內部不加 dropout）

num_classes 由建構參數決定（runtime = len(label2id)，論文 2 為 38），
final Linear 用它，不寫死。
"""
from __future__ import annotations

import torch
from torch import nn

from mamba_ssm import Mamba

from .base import BaseClassifier


class MambaClassifier(BaseClassifier):
    """Mamba（Mamba-1）序列分類器，使用 last-valid-token 縮法。

    Args:
        vocab_size   : vocabulary 大小（含 special tokens）
        num_classes  : 分類數量（runtime = len(label2id)，論文 2 為 38）
        embedding_dim: token embedding 維度，同時為 Mamba d_model（預設 64）
        n_layers     : pre-norm 殘差 Mamba block 層數（預設 2）
        d_state      : Mamba SSM state 維度（預設 16）
        d_conv       : Mamba 內部 causal conv kernel 大小（預設 4）
        expand       : Mamba 內部 expansion factor（預設 2）
        dropout      : pooled 後、classifier 前的 Dropout 率（預設 0.1；
                       Mamba block 內部不加 dropout）
        pad_token_id : PAD token id（預設 0，給 embedding 的 padding_idx 用）
    """

    def __init__(self,
                 vocab_size: int,
                 num_classes: int,
                 embedding_dim: int = 64,
                 n_layers: int = 2,
                 d_state: int = 16,
                 d_conv: int = 4,
                 expand: int = 2,
                 dropout: float = 0.1,
                 pad_token_id: int = 0) -> None:
        super().__init__(
            vocab_size=vocab_size,
            num_classes=num_classes,
            embedding_dim=embedding_dim,
            pad_token_id=pad_token_id,
        )

        self.n_layers = n_layers
        self.d_state = d_state
        self.d_conv = d_conv
        self.expand = expand
        self.dropout_rate = dropout

        # pre-norm 殘差 Mamba blocks：每層 x = x + Mamba(norm(x))
        self.norms = nn.ModuleList(
            [nn.LayerNorm(embedding_dim) for _ in range(n_layers)]
        )
        self.mambas = nn.ModuleList([
            Mamba(
                d_model=embedding_dim,
                d_state=d_state,
                d_conv=d_conv,
                expand=expand,
            )
            for _ in range(n_layers)
        ])
        # 最後一層 block 之後的 final norm（pre-norm 架構慣例）
        self.final_norm = nn.LayerNorm(embedding_dim)

        self.dropout = nn.Dropout(dropout)
        self.classifier = nn.Linear(embedding_dim, num_classes)

    def forward(self,
                input_ids: torch.Tensor,
                lengths: torch.Tensor) -> torch.Tensor:
        """前向傳遞。

        Args:
            input_ids: (B, S) LongTensor，token IDs（post-pad，PAD=0）
            lengths  : (B,) LongTensor，每筆序列在 padding 之前的真實長度

        Returns:
            logits: (B, num_classes) FloatTensor
        """
        # 1. Embedding：(B, S) → (B, S, E)
        x = self.embedding(input_ids)

        # 2. n_layers 個 pre-norm 殘差 Mamba block
        for norm, mamba in zip(self.norms, self.mambas):
            x = x + mamba(norm(x))
        x = self.final_norm(x)                              # (B, S, E)

        # 3. last-valid-token 縮法。
        #    post-pad → 尾端是 PAD，必須 gather 每筆 lengths-1 的位置，
        #    不可 x[:, -1]。clamp(min=0) 防 lengths=0 的極端（實務不會發生，加保險）。
        idx = (lengths - 1).clamp(min=0)                   # (B,)
        batch_idx = torch.arange(x.size(0), device=x.device)
        pooled = x[batch_idx, idx]                          # (B, E)

        # 4. Dropout + Linear classifier → logits
        pooled = self.dropout(pooled)
        logits = self.classifier(pooled)                   # (B, num_classes)
        return logits


# --------------------------------------------------------------------------- #
# 自我驗證 smoke：python -m src.models.mamba（需 mamba_ssm + CUDA，於 Colab T4）
# --------------------------------------------------------------------------- #
if __name__ == '__main__':
    torch.manual_seed(42)

    # 策略 A 設定示意（vocab=18, classes=38）
    model = MambaClassifier(vocab_size=18, num_classes=38).cuda()
    print(f'model: {model.__class__.__name__}')
    print(f'params: {model.count_parameters():,}')

    # Dummy batch (B=4, S=256)，含 padding
    input_ids = torch.randint(1, 18, (4, 256), dtype=torch.long)
    lengths = torch.tensor([5, 100, 200, 256], dtype=torch.long)
    for i, L in enumerate(lengths):
        input_ids[i, L:] = 0   # PAD=0
    input_ids = input_ids.cuda()
    lengths = lengths.cuda()

    model.eval()
    with torch.no_grad():
        logits = model(input_ids, lengths)

    print(f'logits.shape: {tuple(logits.shape)}  (expect (4, 38))')
    assert logits.shape == (4, 38), 'shape mismatch'
    assert torch.isfinite(logits).all().item(), 'logits contain NaN/Inf'
    print('OK')

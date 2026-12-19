# Copied unchanged from the first-stage repository, src/models/transformer.py at commit a586de4.
# Do not edit here; see retrain/README.md.
# -*- coding: utf-8 -*-
"""Transformer (encoder-only) 序列分類模型（Phase 2.4）。

採用 mean pooling（排除 padding）：對 transformer 輸出的 (B, S, E) 在序列維度
上取平均，但只對非 PAD 位置平均，避免 padding 拉低 representation。

預設超參數（Phase 2.4 起點，Phase 3.4 會做消融實驗）：
    embedding_dim   = 64    （與 BiLSTM 對齊，公平比較）
    num_heads       = 4     （head_dim = 16，整除 64）
    ff_dim          = 256   （4 × embedding_dim，標準 ratio）
    num_layers      = 4
    max_seq_length  = 256   （對齊 Phase 1.2 二階切分上限）
    dropout         = 0.1   （Transformer 標準，比 BiLSTM 0.3 小）

設計依據：`docs/phase_2_plan.md` § 5 (Phase 2.4)。
"""
from __future__ import annotations

import torch
from torch import nn

from .base import BaseClassifier


class TransformerClassifier(BaseClassifier):
    """Transformer encoder-only 分類器，用 mean pooling（排除 padding）。

    Forward dimension flow（B = batch, S = seq_len, E = embedding_dim,
    H = num_heads, F = ff_dim, L = num_layers, C = num_classes）：

        input_ids  (B, S)
            ├── Token Embedding         → (B, S, E)
            └── Pos   Embedding (learn) → (B, S, E)
                                         └── 兩者相加
            → TransformerEncoder (L 層, H heads, FF dim=F, batch_first=True)
              + src_key_padding_mask (B, S, bool, True=PAD 位置被忽略)
            → output (B, S, E)
            → Mean pooling（排除 PAD 位置）→ (B, E)
            → Dropout → Linear(E, C)
            → logits (B, C)

    Args:
        vocab_size     : vocabulary 大小（含 special tokens）
        num_classes    : 分類數量
        embedding_dim  : token + pos embedding 維度（必須被 num_heads 整除）
        num_heads      : multi-head attention 數量
        ff_dim         : feed-forward 中間層維度
        num_layers     : encoder 層數
        max_seq_length : 最大序列長度（決定 pos_embedding table 大小）
        dropout        : encoder layer 與 pooling 後的 dropout 率
        pad_token_id   : PAD token 的 id（預設 0，做 attention mask 用）
    """

    def __init__(self,
                 vocab_size: int,
                 num_classes: int,
                 embedding_dim: int = 64,
                 num_heads: int = 4,
                 ff_dim: int = 256,
                 num_layers: int = 4,
                 max_seq_length: int = 256,
                 dropout: float = 0.1,
                 pad_token_id: int = 0) -> None:
        super().__init__(
            vocab_size=vocab_size,
            num_classes=num_classes,
            embedding_dim=embedding_dim,
            pad_token_id=pad_token_id,
        )

        # Sanity：multi-head attention 要求 embedding_dim % num_heads == 0
        assert embedding_dim % num_heads == 0, (
            f'embedding_dim ({embedding_dim}) 必須被 num_heads ({num_heads}) 整除；'
            f'目前 head_dim = {embedding_dim / num_heads}')

        self.max_seq_length = max_seq_length
        self.num_heads = num_heads
        self.num_layers = num_layers
        self.ff_dim = ff_dim
        self.dropout_rate = dropout

        # Learnable positional embedding（max_seq_length × embedding_dim）
        self.pos_embedding = nn.Embedding(max_seq_length, embedding_dim)

        # 標準 post-norm Transformer encoder（norm_first=False，與 BERT 一致）
        encoder_layer = nn.TransformerEncoderLayer(
            d_model=embedding_dim,
            nhead=num_heads,
            dim_feedforward=ff_dim,
            dropout=dropout,
            batch_first=True,   # 輸入輸出皆 (B, S, E)；不設會變 (S, B, E)
            norm_first=False,
        )
        self.transformer = nn.TransformerEncoder(encoder_layer, num_layers=num_layers)

        self.dropout = nn.Dropout(dropout)
        self.classifier = nn.Linear(embedding_dim, num_classes)

    def forward(self,
                input_ids: torch.Tensor,
                lengths: torch.Tensor = None) -> torch.Tensor:
        """前向傳遞。

        Args:
            input_ids: (B, S) LongTensor，token IDs（PAD=0）
            lengths  : (B,) LongTensor，真實長度。Transformer 不直接用（用 attention
                       mask 代替），保留參數讓介面與 BiLSTMClassifier 一致，
                       便於 Phase 3 的訓練 loop 通用化。

        Returns:
            logits: (B, num_classes) FloatTensor
        """
        batch_size, seq_len = input_ids.shape

        # 1. Token + Positional embedding
        # positions = [0, 1, 2, ..., seq_len-1]，在每個 batch 重複；
        # 必須與 input_ids 同 device，否則 GPU 訓練時會 dtype/device mismatch
        positions = torch.arange(seq_len, device=input_ids.device)
        positions = positions.unsqueeze(0).expand(batch_size, -1)   # (B, S)
        emb = self.embedding(input_ids) + self.pos_embedding(positions)
        # emb: (B, S, E)

        # 2. Attention mask（PyTorch 約定：True = 該位置「被忽略」，不參與 attention）
        # 因此 PAD 位置應為 True
        attention_mask = (input_ids == self.pad_token_id)            # (B, S) bool

        # 3. Transformer encoder
        output = self.transformer(emb, src_key_padding_mask=attention_mask)
        # output: (B, S, E)

        # 4. Mean pooling（**排除 padding 位置**）
        # 注意：直接用 output.mean(dim=1) 會把 PAD 位置一起平均進來，污染表示。
        # 做法：把 PAD 位置設為 0，分母只算非 PAD 位置數量
        non_pad_mask = (~attention_mask).float().unsqueeze(-1)       # (B, S, 1)
        # clamp(min=1) 防止某筆全 PAD 的極端情況除以 0（實務上 lengths > 0 不會發生，
        # 但加保險，避免訓練中遇到髒資料時 NaN 傳染整個 batch）
        pooled = (output * non_pad_mask).sum(dim=1) / non_pad_mask.sum(dim=1).clamp(min=1)
        # pooled: (B, E)

        # 5. Dropout + classifier
        pooled = self.dropout(pooled)
        logits = self.classifier(pooled)                              # (B, C)
        return logits


# --------------------------------------------------------------------------- #
# 自我驗證 smoke：直接執行本檔即可看到模型參數量與 forward 輸出
# --------------------------------------------------------------------------- #
if __name__ == '__main__':
    torch.manual_seed(42)

    # 策略 A 設定（vocab=18, classes=27）
    model = TransformerClassifier(vocab_size=18, num_classes=27)
    print(f'model: {model.__class__.__name__}')
    print(f'params: {model.count_parameters():,}')

    # Dummy batch (B=4, S=256)，含 padding
    input_ids = torch.randint(1, 18, (4, 256), dtype=torch.long)
    lengths = torch.tensor([5, 100, 200, 256], dtype=torch.long)
    for i, L in enumerate(lengths):
        input_ids[i, L:] = 0   # PAD=0

    model.eval()
    with torch.no_grad():
        logits = model(input_ids, lengths)

    print(f'logits.shape: {tuple(logits.shape)}  (expect (4, 27))')
    print(f'logits.dtype: {logits.dtype}')
    print(f'logits stats: min={logits.min().item():.4f}, '
          f'max={logits.max().item():.4f}, '
          f'mean={logits.mean().item():.4f}')

    assert logits.shape == (4, 27), 'shape mismatch'
    assert logits.dtype == torch.float32, 'dtype mismatch'
    assert torch.isfinite(logits).all().item(), 'logits contain NaN/Inf'
    print('OK')

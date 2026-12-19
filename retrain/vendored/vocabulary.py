# Copied unchanged from the first-stage repository, src/data/vocabulary.py at commit a586de4.
# Do not edit here; see retrain/README.md.
# -*- coding: utf-8 -*-
"""序列 token 詞彙表（Phase 2.1）。

Token 形式：`(EventID:int, channel:str)` tuple，其中 channel 已在 sequence builder
階段統一為 lower-case。Special token：`<PAD>` (id=0)、`<UNK>` (id=1)。

設計依據：`docs/phase_2_plan.md` § 2.1.1 / § 2.1.2 / § 2.1.3。

策略 A 與策略 B 各自獨立 vocab（不共用），存到各自的 processed dir。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple, Union


# Special tokens（字串型；資料 token 為 tuple 型）
PAD_TOKEN: str = '<PAD>'
UNK_TOKEN: str = '<UNK>'
PAD_ID: int = 0
UNK_ID: int = 1

# Token 型別別名：special 為 str、資料 token 為 (EventID:int, channel:str)
Token = Union[str, Tuple[int, str]]


class Vocabulary:
    """Token vocabulary。

    - Special tokens：`<PAD>=0`、`<UNK>=1`
    - 資料 tokens：`(EventID:int, channel:str)` tuple，從 id=2 開始
    - 未知 token 一律編成 `<UNK>=1`，不會自動擴展 vocab
    """

    def __init__(self) -> None:
        self.token2id: Dict[Token, int] = {}
        self.id2token: Dict[int, Token] = {}
        self.frozen: bool = False
        # 預先註冊 special tokens
        self._register(PAD_TOKEN)   # → 0
        self._register(UNK_TOKEN)   # → 1
        assert self.token2id[PAD_TOKEN] == PAD_ID
        assert self.token2id[UNK_TOKEN] == UNK_ID

    # ------------------------------------------------------------------ #
    # 建構
    # ------------------------------------------------------------------ #
    def _register(self, token: Token) -> int:
        """加入新 token 並回傳其 id；若已存在直接回現有 id。"""
        if token in self.token2id:
            return self.token2id[token]
        new_id = len(self.token2id)
        self.token2id[token] = new_id
        self.id2token[new_id] = token
        return new_id

    def build_from_sequences(self, sequences: Iterable[Dict[str, Any]]) -> None:
        """掃描 sequences 內所有 tokens，註冊到 vocab。

        Sequences 形式：list of dict，每個 dict 至少含 `tokens` 鍵
        （見 `data/processed/strategy_*/sequences.pkl` 規格）。
        Token 已是 `(int, str)` tuple，channel 已 lower-case。
        """
        for s in sequences:
            for tok in s.get('tokens', []):
                # pickle 載入後 tuple 依然是 tuple；保險再轉一次
                t: Tuple[int, str] = tok if isinstance(tok, tuple) else tuple(tok)
                self._register(t)
        self.frozen = True

    # ------------------------------------------------------------------ #
    # 編解碼
    # ------------------------------------------------------------------ #
    def encode(self, token: Token) -> int:
        """Token → id；未知一律回 `<UNK>=1`。"""
        # list 來自 JSON load 時可能出現，正規化為 tuple
        if isinstance(token, list):
            token = tuple(token)  # type: ignore[assignment]
        return self.token2id.get(token, UNK_ID)

    def decode(self, token_id: int) -> Token:
        """id → token；找不到拋 KeyError（不靜默 fallback，避免 bug 隱形）。"""
        return self.id2token[token_id]

    def __len__(self) -> int:
        return len(self.token2id)

    def __contains__(self, token: Token) -> bool:
        if isinstance(token, list):
            token = tuple(token)  # type: ignore[assignment]
        return token in self.token2id

    # ------------------------------------------------------------------ #
    # 序列化
    # ------------------------------------------------------------------ #
    def save(self, path: Union[str, Path]) -> None:
        """儲存為 JSON。

        因 JSON 不支援 tuple key，改用 `tokens` 陣列（index = id）保存：
          - special token 存為 str（如 `"<PAD>"`）
          - 資料 token 存為 `[event_id, channel]` 二元陣列

        load() 依此規則反向重建。
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        ordered_tokens: List[Any] = []
        for tid in range(len(self)):
            tok = self.id2token[tid]
            if isinstance(tok, tuple):
                # (event_id, channel) → [event_id, channel]
                ordered_tokens.append([tok[0], tok[1]])
            else:
                # special token：str
                ordered_tokens.append(tok)

        data = {
            'metadata': {
                'pad_token': PAD_TOKEN,
                'unk_token': UNK_TOKEN,
                'pad_id': PAD_ID,
                'unk_id': UNK_ID,
                'vocab_size': len(self),
                'frozen': self.frozen,
            },
            'tokens': ordered_tokens,
        }
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, path: Union[str, Path]) -> 'Vocabulary':
        """從 save() 寫出的 JSON 還原。"""
        with open(Path(path), 'r', encoding='utf-8') as f:
            data = json.load(f)

        v = cls.__new__(cls)
        v.token2id = {}
        v.id2token = {}
        v.frozen = bool(data.get('metadata', {}).get('frozen', False))

        for tid, raw in enumerate(data['tokens']):
            if isinstance(raw, list):
                tok: Token = (int(raw[0]), str(raw[1]))
            else:
                tok = str(raw)
            v.token2id[tok] = tid
            v.id2token[tid] = tok

        # 一致性檢查：special token id 必須與常數一致
        if v.token2id.get(PAD_TOKEN) != PAD_ID:
            raise ValueError(
                f'載入的 vocab 中 PAD_TOKEN id={v.token2id.get(PAD_TOKEN)} '
                f'與常數 PAD_ID={PAD_ID} 不符')
        if v.token2id.get(UNK_TOKEN) != UNK_ID:
            raise ValueError(
                f'載入的 vocab 中 UNK_TOKEN id={v.token2id.get(UNK_TOKEN)} '
                f'與常數 UNK_ID={UNK_ID} 不符')
        return v

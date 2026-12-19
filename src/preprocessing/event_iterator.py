# -*- coding: utf-8 -*-
"""NDJSON / JSON Array 雙格式事件迭代器 (A1 複用適配)。

Adapted from paper 1 src/preprocessing/sequence_builder_a.py + sequence_builder_b.py
(commit 4bf8e84, Phase 1.3 frozen). 原論文 1 在兩 builder 內各自定義 `_iter_events()`
與 `_detect_format()` 並刻意鬆耦合 (builder_b docstring 明示「不 import builder_a
內部邏輯」)。

論文 2 設計選擇: 抽出為共用 module-level public API。原因:
  - 論文 2 後續 B1 (4-way schema dispatcher) / B2 (nested normalizer) 等模組
    都需要相同的 NDJSON/JSON Array 雙格式偵測與迭代邏輯
  - 共用 module 避免 4-5 處同樣邏輯重複,降低 maintenance burden
  - 規則 5「沿用論文 1 處理邏輯」核心是「相同行為」,而非「相同檔案結構」
  - 抽出後 iter_events 的行為與論文 1 _iter_events 完全一致 (邊界等價)

格式偵測規則 (與論文 1 一致):
  - 讀檔頭 4 bytes
  - 去除 BOM (UTF-8 BOM `0xEF 0xBB 0xBF`) 與前置空白
  - 第一非空白字元為 `[` → JSON Array,否則視為 NDJSON (JSON Lines)

NDJSON 容錯 (與論文 1 一致):
  - 空白行跳過
  - 單行 JSONDecodeError 跳過 (不 raise)

Usage:
    from pathlib import Path
    from src.preprocessing.event_iterator import iter_events

    for ev in iter_events(Path('some_mordor.json')):
        ...  # ev 為 dict
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterator


def _detect_format(path: Path) -> str:
    """偵測 JSON 檔格式。回傳 'JSON array' 或 'JSON Lines'。"""
    with open(path, 'rb') as f:
        chunk = f.read(4)
    text = chunk.lstrip(b'\xef\xbb\xbf').lstrip()
    return 'JSON array' if text.startswith(b'[') else 'JSON Lines'


def iter_events(path: Path) -> Iterator[Dict[str, Any]]:
    """逐筆 yield 事件 dict, 自動偵測 NDJSON / JSON Array。

    對齊論文 1 sequence_builder_a.py `_iter_events()` 行為:
      - JSON Array:  json.load 後逐筆 yield
      - JSON Lines:  逐行 strip, 空行跳過, JSONDecodeError 跳過
    """
    fmt = _detect_format(path)
    with open(path, 'r', encoding='utf-8') as f:
        if fmt == 'JSON array':
            for ev in json.load(f):
                yield ev
        else:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue

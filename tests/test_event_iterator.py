# -*- coding: utf-8 -*-
"""A1 event_iterator unit tests — NDJSON / JSON Array / BOM / 空檔 4 cases。

fixture 採 tempfile + inline byte string, 不依賴 data/ 任何實際資料
(對齊 tests/test_pre_sub_mapper.py 等 B3 風格)。
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from src.preprocessing.event_iterator import iter_events


def _write_tmp(content_bytes: bytes, suffix: str = '.json') -> Path:
    """寫 bytes 到 tempfile, 回傳 Path。caller 負責 unlink。"""
    f = tempfile.NamedTemporaryFile(
        mode='wb', suffix=suffix, delete=False)
    f.write(content_bytes)
    f.close()
    return Path(f.name)


# --------------------------------------------------------------------------- #
# Test 1: NDJSON (JSON Lines) 格式
# --------------------------------------------------------------------------- #
def test_iter_events_ndjson():
    """3 行 NDJSON, yield 3 個 dict, 順序與內容對齊。"""
    content = (
        b'{"EventID": 1, "Channel": "Sysmon"}\n'
        b'{"EventID": 3, "Channel": "Sysmon"}\n'
        b'{"EventID": 13, "Channel": "Sysmon"}\n'
    )
    p = _write_tmp(content)
    try:
        events = list(iter_events(p))
    finally:
        p.unlink()

    assert len(events) == 3
    assert events[0] == {'EventID': 1, 'Channel': 'Sysmon'}
    assert events[1] == {'EventID': 3, 'Channel': 'Sysmon'}
    assert events[2] == {'EventID': 13, 'Channel': 'Sysmon'}


# --------------------------------------------------------------------------- #
# Test 2: JSON Array 格式
# --------------------------------------------------------------------------- #
def test_iter_events_json_array():
    """JSON Array (`[ {...}, {...} ]`), yield 2 個 dict。"""
    content = (
        b'[\n'
        b'  {"EventID": 4624, "Channel": "Security"},\n'
        b'  {"EventID": 4688, "Channel": "Security"}\n'
        b']\n'
    )
    p = _write_tmp(content)
    try:
        events = list(iter_events(p))
    finally:
        p.unlink()

    assert len(events) == 2
    assert events[0] == {'EventID': 4624, 'Channel': 'Security'}
    assert events[1] == {'EventID': 4688, 'Channel': 'Security'}


# --------------------------------------------------------------------------- #
# Test 3: UTF-8 BOM 容忍 — NDJSON 模式 (對齊論文 1 行為)
# --------------------------------------------------------------------------- #
def test_iter_events_bom_tolerant_in_ndjson():
    """UTF-8 BOM (`0xEF 0xBB 0xBF`) 開頭的 NDJSON: BOM 行被跳過, 其餘行正常 yield。

    論文 1 _iter_events 用 `open(..., encoding='utf-8')` 而非 `utf-8-sig`,
    BOM 不被自動剝除 — 第一行 `\\ufeff{...}` 對 json.loads 會 raise,
    但 NDJSON loop 對單行 JSONDecodeError 跳過, 形成「BOM 行被跳過」的容忍效果。

    JSON Array 模式下 BOM 開頭會直接 raise (json.load 不容單行錯誤),
    此為論文 1 行為, 不在本 test 範圍 — 若 Phase 2 真遇到 BOM + JSON Array
    的實際資料, 再評估是否強化 (改 utf-8-sig)。
    """
    bom = b'\xef\xbb\xbf'
    content = bom + b'{"EventID": 2}\n{"EventID": 3}\n'
    p = _write_tmp(content)
    try:
        events = list(iter_events(p))
    finally:
        p.unlink()
    # BOM 行 (第一行) 被跳過, 第二行正常 yield
    assert events == [{'EventID': 3}]


# --------------------------------------------------------------------------- #
# Test 4: 空檔處理 (邊界 case)
# --------------------------------------------------------------------------- #
def test_iter_events_empty_file():
    """0 bytes 空檔, _detect_format 視為 JSON Lines (預設), iter 出 0 個事件。"""
    p = _write_tmp(b'')
    try:
        events = list(iter_events(p))
    finally:
        p.unlink()
    assert events == []

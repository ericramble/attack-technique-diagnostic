# -*- coding: utf-8 -*-
"""B1 開工前唯讀調查 — Mordor 4 種訓練端 schema 實檔結構。

對齊 tools/mordor_schema_survey.py 與 tools/list_apt3_playbook_full.py 風格:
純 in-memory, 僅 stdout, Windows cp950 處理, 引用 CAV 編號 (規則 16)。

3 子任務:
  1. 各 schema 第 1 事件: top-level keys + 全 leaf paths (dot notation) +
     5 個關鍵欄位 (EventID / timestamp / hostname / channel / process_guid) 定位
  2. 各 schema 前 100 事件 NFKC 正規化影響: 變更字串數比例 + 受影響 path top
     + 非 ASCII 字元 top 10 + 3 個差異範例
  3. 4 種 schema 共用欄位交集 + 各自獨有欄位 (採 leaf path 粒度, 含 nested)

引用:
  - CAV-003 (Empire 特殊字元 NFKC)
  - CAV-006 (winlogbeat 6.x 巢狀欄位)
  - CAV-007 (5 schema 共存)
  - 依賴 A1: src/preprocessing/event_iterator.iter_events

執行: python tools/list_schema_event_structures.py
不寫中間檔, 不修改 Mordor / B3 mapping / dispatcher 程式。
"""
from __future__ import annotations

import sys
import unicodedata
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for src.paths
from src.paths import MORDOR_RAW_DIR
from typing import Any, Dict, Iterable, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.preprocessing.event_iterator import iter_events  # noqa: E402


if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')


MORDOR_DIR = MORDOR_RAW_DIR

# 4 種訓練端 schema 各 1 樣本檔 (Step 1.3.22 任務指定)
SAMPLES: List[Tuple[str, str]] = [
    ('NXLog_hybrid',         'covenant_psremoting_command_2020-08-06115603.json'),
    ('OTRF_flat_v2',         'cmd_lsass_memory_dumpert_syscalls_2020-10-1822561997.json'),
    ('OTRF_flat',            'psh_lsass_memory_dump_comsvcs_2020-10-18T19500924.json'),
    ('winlogbeat_6x_preECS', 'empire_invoke_runas_2019-05-18204300.json'),
]

# 5 個 dispatcher 必然需要的欄位 (規格指定)
KEY_FIELDS_TO_LOCATE = {
    'EventID':   ['EventID', 'event_id', 'Event.System.EventID', 'EventCode'],
    'Timestamp': ['@timestamp', 'TimeCreated', 'UtcTime', '_time', 'EventReceivedTime',
                  'Event.System.TimeCreated_attributes.SystemTime'],
    'Hostname':  ['Hostname', 'host', 'host.name', 'Event.System.Computer', 'ComputerName',
                  'beat.hostname', 'agent.hostname'],
    'Channel':   ['Channel', 'channel', 'log_name', 'LogName', 'Event.System.Channel',
                  'winlog.channel', 'EventChannel'],
    'ProcessGuid': ['ProcessGuid', 'process_guid', 'process.entity_id', 'event_data.ProcessGuid',
                    'Event.EventData.ProcessGuid'],
}

NFKC_SAMPLE_N = 100   # 前 100 事件做 NFKC 統計
LEAF_VALUE_TRUNCATE = 60
NFKC_DIFF_TRUNCATE = 80
MAX_DEPTH = 5  # 遞迴遍歷 leaf path 最大深度


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _type_name(v: Any) -> str:
    return type(v).__name__


def _short(v: Any, limit: int = LEAF_VALUE_TRUNCATE) -> str:
    s = repr(v)
    return s if len(s) <= limit else s[: limit - 3] + '...'


def _iter_leaf_paths(d: Any,
                     prefix: str = '',
                     depth: int = 0) -> Iterable[Tuple[str, Any]]:
    """遞迴遍歷 dict / list, yield (dot-path, leaf-value)。

    Leaf 定義: 非 dict 也非 list (純值), 或 dict/list 已達 MAX_DEPTH。
    List 用 [*] 表示 (彙整, 不展開 index — 對 schema 分析夠用)。
    """
    if depth >= MAX_DEPTH:
        yield (prefix or '<root>', d)
        return
    if isinstance(d, dict):
        if not d:
            yield (prefix or '<empty_dict>', d)
            return
        for k, v in d.items():
            new_prefix = f'{prefix}.{k}' if prefix else str(k)
            yield from _iter_leaf_paths(v, new_prefix, depth + 1)
    elif isinstance(d, list):
        if not d:
            yield (f'{prefix}[*]' if prefix else '<empty_list>', d)
            return
        # list 內每元素都遍歷, 但 path 用 [*] 表示彙整
        new_prefix = f'{prefix}[*]'
        for item in d:
            yield from _iter_leaf_paths(item, new_prefix, depth + 1)
    else:
        yield (prefix or '<root>', d)


def _locate_field(event: Dict[str, Any],
                  candidate_paths: List[str]) -> List[Tuple[str, Any]]:
    """嘗試 candidate dot-paths, 回傳所有 hit (path, value)。"""
    all_leafs = dict(_iter_leaf_paths(event))
    hits: List[Tuple[str, Any]] = []
    # 直接 path match
    for cand in candidate_paths:
        if cand in all_leafs:
            hits.append((cand, all_leafs[cand]))
    # 嘗試 case-insensitive 末段比對 (對齊 paper 1 builder 風格)
    cand_lower_set = {c.lower() for c in candidate_paths}
    for p, v in all_leafs.items():
        if p.lower() in cand_lower_set and (p, v) not in hits:
            hits.append((p, v))
    return hits


def _first_event(path: Path) -> Dict[str, Any]:
    for ev in iter_events(path):
        return ev
    raise RuntimeError(f'{path.name} 內無事件')


def _first_n_events(path: Path, n: int) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    for ev in iter_events(path):
        events.append(ev)
        if len(events) >= n:
            break
    return events


# --------------------------------------------------------------------------- #
# 子任務 1: 各 schema 第 1 事件完整結構
# --------------------------------------------------------------------------- #
def subtask_1(schema_label: str, sample_path: Path) -> None:
    print('=' * 78)
    print(f'子任務 1 [{schema_label}] — {sample_path.name}')
    print('=' * 78)

    ev = _first_event(sample_path)
    if not isinstance(ev, dict):
        print(f'[ERROR] 第 1 事件非 dict: {type(ev).__name__}')
        return

    # (a) Top-level keys + value type
    print('\n--- (a) Top-level keys (含 value 類型與 sample) ---')
    for k in sorted(ev.keys()):
        v = ev[k]
        print(f'  {k:30s} type={_type_name(v):12s} value={_short(v)}')

    # (b) 全 leaf paths
    print('\n--- (b) 全 leaf paths (dot notation, max_depth=5) ---')
    leafs = list(_iter_leaf_paths(ev))
    # 排序方便閱讀
    leafs.sort(key=lambda x: x[0])
    print(f'總 leaf 數: {len(leafs)}')
    for path, val in leafs:
        print(f'  {path:60s} type={_type_name(val):10s} {_short(val)}')

    # (c) 5 個關鍵欄位定位
    print('\n--- (c) 5 個關鍵欄位定位 ---')
    for field_name, candidates in KEY_FIELDS_TO_LOCATE.items():
        hits = _locate_field(ev, candidates)
        if hits:
            for p, v in hits:
                print(f'  {field_name:12s} -> path={p!r:55s} value={_short(v)}')
        else:
            print(f'  {field_name:12s} -> [NOT FOUND] (candidates tried: {candidates})')


# --------------------------------------------------------------------------- #
# 子任務 2: NFKC 正規化影響 (前 N 事件)
# --------------------------------------------------------------------------- #
def subtask_2(schema_label: str, sample_path: Path) -> None:
    print('\n' + '=' * 78)
    print(f'子任務 2 [{schema_label}] — NFKC 影響 (前 {NFKC_SAMPLE_N} 事件)')
    print('=' * 78)

    events = _first_n_events(sample_path, NFKC_SAMPLE_N)
    print(f'\n實取事件數: {len(events)}')

    total_strings = 0
    nfkc_diff_count = 0
    affected_path_counter: Counter[str] = Counter()
    non_ascii_chars: Counter[str] = Counter()
    diff_examples: List[Tuple[str, str, str]] = []  # (path, orig, nfkc)

    for ev in events:
        for path, val in _iter_leaf_paths(ev):
            if not isinstance(val, str):
                continue
            total_strings += 1
            # 非 ASCII 字元統計
            for c in val:
                if ord(c) > 127:
                    non_ascii_chars[c] += 1
            # NFKC 比對
            normed = unicodedata.normalize('NFKC', val)
            if normed != val:
                nfkc_diff_count += 1
                affected_path_counter[path] += 1
                if len(diff_examples) < 3:
                    diff_examples.append((path, val, normed))

    ratio = (nfkc_diff_count / total_strings * 100) if total_strings else 0.0
    print(f'總 string leaf 數: {total_strings}')
    print(f'NFKC 改變內容的 string 數: {nfkc_diff_count} ({ratio:.2f}%)')

    print('\n--- 受影響欄位 path (top 20) ---')
    if not affected_path_counter:
        print('  (無)')
    else:
        for path, cnt in affected_path_counter.most_common(20):
            print(f'  {path:60s} {cnt:4d}')

    print('\n--- 非 ASCII 字元 top 10 ---')
    if not non_ascii_chars:
        print('  (無非 ASCII 字元)')
    else:
        for c, cnt in non_ascii_chars.most_common(10):
            try:
                name = unicodedata.name(c)
            except ValueError:
                name = '<unnamed>'
            print(f'  U+{ord(c):04X} {c!r:6s} ({name}): {cnt}')

    print('\n--- NFKC 差異範例 (前 3 個) ---')
    if not diff_examples:
        print('  (無)')
    else:
        for path, orig, normed in diff_examples:
            o = orig if len(orig) <= NFKC_DIFF_TRUNCATE else orig[: NFKC_DIFF_TRUNCATE - 3] + '...'
            n = normed if len(normed) <= NFKC_DIFF_TRUNCATE else normed[: NFKC_DIFF_TRUNCATE - 3] + '...'
            print(f'  path: {path}')
            print(f'    orig:  {o!r}')
            print(f'    nfkc:  {n!r}')


# --------------------------------------------------------------------------- #
# 子任務 3: 4 種 schema 共用欄位交集 + 獨有欄位
# --------------------------------------------------------------------------- #
def subtask_3(schema_to_paths: Dict[str, set]) -> None:
    print('\n' + '=' * 78)
    print('子任務 3 — 4 種 schema 共用欄位交集 + 獨有欄位 (採 leaf path 粒度,'
          ' max_depth=5, list 用 [*] 彙整)')
    print('=' * 78)

    schemas = list(schema_to_paths.keys())
    intersection = set.intersection(*schema_to_paths.values())
    print(f'\n--- 4-way 交集 (4 種 schema 都有的 path) ---')
    print(f'交集 path 數: {len(intersection)}')
    for p in sorted(intersection):
        print(f'  {p}')

    print('\n--- 各 schema 獨有 path (在其他 3 種都沒有, top 20) ---')
    for s in schemas:
        others_union = set.union(*[paths for k, paths in schema_to_paths.items() if k != s])
        unique = schema_to_paths[s] - others_union
        print(f'\n[{s}] 獨有 path 數: {len(unique)}')
        for p in sorted(unique)[:20]:
            print(f'  {p}')
        if len(unique) > 20:
            print(f'  ... (還有 {len(unique) - 20} 個未列)')


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main() -> None:
    # 路徑檢查 (fail-fast)
    missing = []
    for schema_label, fname in SAMPLES:
        if not (MORDOR_DIR / fname).exists():
            missing.append((schema_label, fname))
    if missing:
        print('[ERROR] 樣本檔不存在:', file=sys.stderr)
        for s, f in missing:
            print(f'  {s}: {f}', file=sys.stderr)
        sys.exit(1)

    # 子任務 1: 4 schema 各跑
    schema_to_paths: Dict[str, set] = {}
    for schema_label, fname in SAMPLES:
        sample_path = MORDOR_DIR / fname
        subtask_1(schema_label, sample_path)
        # 同時收集 paths 給子任務 3
        ev = _first_event(sample_path)
        schema_to_paths[schema_label] = {p for p, _ in _iter_leaf_paths(ev)}

    # 子任務 2: 4 schema 各跑 NFKC 統計
    for schema_label, fname in SAMPLES:
        subtask_2(schema_label, MORDOR_DIR / fname)

    # 子任務 3: 交集 + 獨有
    subtask_3(schema_to_paths)


if __name__ == '__main__':
    main()

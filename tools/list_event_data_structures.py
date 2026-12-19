# -*- coding: utf-8 -*-
"""B2 開工前唯讀調查 — Mordor 4 schema event_data 結構與 EventID-specific 欄位差異.

對齊 tools/list_schema_event_structures.py 風格 (Step 1.3.22):
純 in-memory, 僅 stdout, Windows cp950 處理, 引用 CAV 編號.

3 子任務:
  1. 多 EventID event_data 結構盤點 (4 schema × 前 5 unique EventID = 20 事件描述)
  2. winlogbeat 6.x 全 unique EventID event_data 欄位統計 + 出現率
  3. 4 schema 共同 EventID 下核心欄位路徑差異 (TargetUserName / CommandLine / etc.)

引用:
  - CAV-006 (winlogbeat 6.x 巢狀欄位)
  - CAV-007 (5 schema 共存; 訓練端 4-way)
  - 依賴 A1: src/preprocessing/event_iterator.iter_events
  - 對齊 B1: 樣本檔清單與 src/preprocessing/schema_dispatcher.py 一致

執行: python tools/list_event_data_structures.py
不寫中間檔, 不修改 Mordor / dispatcher 程式.

失敗條件 (規格指定, 任一觸發即留二次裁示):
  - 任一樣本 unique EventID < 5
  - winlogbeat 6.x event_data 不重複欄位 > 100
  - 4 schema 完全找不到共同 EventID
"""
from __future__ import annotations

import sys
from collections import Counter, OrderedDict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for src.paths
from src.paths import MORDOR_RAW_DIR
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.preprocessing.event_iterator import iter_events  # noqa: E402


if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')


MORDOR_DIR = MORDOR_RAW_DIR

# Step 1.3.24 任務指定 (OTRF flat v2 採 Step 1.3.23 修正後樣本)
SAMPLES: List[Tuple[str, str]] = [
    ('NXLog_hybrid',         'covenant_psremoting_command_2020-08-06115603.json'),
    ('OTRF_flat_v2',         'cmd_bitsadmin_download_psh_script_2020-10-2302365189.json'),
    ('OTRF_flat',            'psh_lsass_memory_dump_comsvcs_2020-10-18T19500924.json'),
    ('winlogbeat_6x_preECS', 'empire_invoke_runas_2019-05-18204300.json'),
]

WINLOGBEAT_LABEL = 'winlogbeat_6x_preECS'

# 識別 event_data 鍵的候選 (winlogbeat 6.x 'event_data', NXLog/OTRF 可能用 'EventData' 或無)
EVENT_DATA_KEYS = ('event_data', 'EventData')

# 識別 EventID 值的候選 (top-level)
EVENT_ID_KEYS = ('EventID', 'event_id', 'EventCode')

# 識別 Channel 值的候選 (top-level)
CHANNEL_KEYS = ('Channel', 'channel', 'log_name', 'LogName', 'EventChannel')

TOP_N_EVENTIDS_SUBTASK1 = 5
LEAF_VALUE_TRUNCATE = 60
MAX_DEPTH = 5

# 失敗條件門檻
MIN_UNIQUE_EVENTIDS = 5
MAX_WINLOGBEAT_EVENT_DATA_FIELDS = 100

# 子任務 3 比較欄位 (大小寫不敏感末段比對)
SUBTASK3_TARGET_FIELDS = [
    'SubjectUserName',
    'TargetUserName',
    'CommandLine',
    'Image',
    'ParentProcessGuid',
    'LogonType',
    'ProcessGuid',
]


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
    """遞迴遍歷, yield (dot-path, leaf-value). 對齊 list_schema_event_structures.py 行為.

    List 用 [*] 表示彙整 (不展開 index — schema 分析夠用).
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
        new_prefix = f'{prefix}[*]'
        for item in d:
            yield from _iter_leaf_paths(item, new_prefix, depth + 1)
    else:
        yield (prefix or '<root>', d)


def _detect_event_data_key(event: Dict[str, Any]) -> Optional[str]:
    """偵測 event 內哪個 top-level key 是 event_data 子結構 (必為 dict). None = 該 schema flat."""
    for k in EVENT_DATA_KEYS:
        if k in event and isinstance(event[k], dict):
            return k
    return None


def _detect_event_id(event: Dict[str, Any]) -> Optional[Any]:
    """從 top-level 取 EventID. 嘗試 int 轉型 (winlogbeat 6.x event_id 為 str)."""
    for k in EVENT_ID_KEYS:
        if k in event:
            v = event[k]
            try:
                return int(v)
            except (TypeError, ValueError):
                return v
    return None


def _detect_channel(event: Dict[str, Any]) -> Optional[str]:
    for k in CHANNEL_KEYS:
        if k in event:
            return event[k]
    return None


def _find_paths_by_field_name(event: Dict[str, Any],
                              field_name: str) -> List[Tuple[str, Any]]:
    """搜尋 leaf path 末段 = field_name (case-insensitive) 的所有 (path, value)."""
    target = field_name.lower()
    hits: List[Tuple[str, Any]] = []
    for path, val in _iter_leaf_paths(event):
        last = path.rsplit('.', 1)[-1].lstrip('[*]').lower()
        # 處理 path 結尾的 [*] (list 彙整) — 取最後一個非 [*] 段
        segs = [s for s in path.split('.') if s and s != '[*]']
        if segs and segs[-1].lower() == target:
            hits.append((path, val))
        elif last == target:
            hits.append((path, val))
    # 去重
    seen: Set[Tuple[str, str]] = set()
    out: List[Tuple[str, Any]] = []
    for p, v in hits:
        key = (p, _short(v))
        if key not in seen:
            seen.add(key)
            out.append((p, v))
    return out


# --------------------------------------------------------------------------- #
# 預掃描: 對每個 schema 一次性收集
#   - unique EventID 出現順序 + 每 EventID 第 1 事件 + 每 EventID 計數
#   - 對 winlogbeat 6.x: 每 EventID 的 event_data leaf paths union
# --------------------------------------------------------------------------- #
class SchemaScan:
    def __init__(self, label: str, path: Path) -> None:
        self.label = label
        self.path = path
        self.eventid_order: "OrderedDict[Any, None]" = OrderedDict()
        self.first_event_per_eid: Dict[Any, Dict[str, Any]] = {}
        self.count_per_eid: Counter = Counter()
        self.total_events: int = 0
        # 僅 winlogbeat 6.x 使用
        self.event_data_paths_per_eid: Dict[Any, Set[str]] = {}

    def scan(self, collect_event_data_per_eid: bool) -> None:
        for ev in iter_events(self.path):
            if not isinstance(ev, dict):
                continue
            self.total_events += 1
            eid = _detect_event_id(ev)
            if eid is None:
                continue
            self.count_per_eid[eid] += 1
            if eid not in self.eventid_order:
                self.eventid_order[eid] = None
                self.first_event_per_eid[eid] = ev
            if collect_event_data_per_eid:
                ed_key = _detect_event_data_key(ev)
                if ed_key is not None:
                    s = self.event_data_paths_per_eid.setdefault(eid, set())
                    for sub_path, _v in _iter_leaf_paths(ev[ed_key]):
                        s.add(sub_path)


# --------------------------------------------------------------------------- #
# 子任務 1: 多 EventID event_data 結構盤點
# --------------------------------------------------------------------------- #
def subtask_1(scan: SchemaScan) -> None:
    print('=' * 78)
    print(f'子任務 1 [{scan.label}] — {scan.path.name}')
    print('=' * 78)
    print(f'\n總事件數: {scan.total_events}')
    print(f'unique EventID 數: {len(scan.eventid_order)}')
    print('EventID 出現順序 (count):')
    for eid in scan.eventid_order:
        print(f'  EventID={eid!r}  count={scan.count_per_eid[eid]}')

    take = list(scan.eventid_order.keys())[:TOP_N_EVENTIDS_SUBTASK1]
    for idx, eid in enumerate(take, 1):
        ev = scan.first_event_per_eid[eid]
        ch = _detect_channel(ev)
        print()
        print(f'--- [{scan.label}] EventID #{idx}: EventID={eid!r}  Channel={ch!r} ---')

        # (a) 完整 top-level keys
        print('  (a) top-level keys (sorted):')
        for k in sorted(ev.keys()):
            v = ev[k]
            print(f'      {k:30s} type={_type_name(v):10s} {_short(v)}')

        # (b) event_data 子結構
        ed_key = _detect_event_data_key(ev)
        print('  (b) event_data substructure:')
        if ed_key is None:
            print('      [no discrete event_data key — schema is flat at top-level]')
        else:
            ed_val = ev[ed_key]
            paths = sorted(_iter_leaf_paths(ed_val), key=lambda x: x[0])
            print(f'      event_data key = {ed_key!r}, leaf 數 = {len(paths)}')
            for p, v in paths:
                print(f'        {p:55s} type={_type_name(v):10s} {_short(v)}')

        # (c) 其他 top-level nested dict (排除 event_data)
        print('  (c) other top-level nested dicts (leaf paths):')
        nested_keys = [k for k, v in ev.items()
                       if isinstance(v, (dict, list)) and k != ed_key
                       and not (isinstance(v, list) and len(v) == 0)
                       and not (isinstance(v, dict) and len(v) == 0)]
        if not nested_keys:
            print('      [none — top-level 除 event_data 外皆為純值或空]')
        else:
            for k in sorted(nested_keys):
                sub_paths = sorted(_iter_leaf_paths(ev[k], prefix=k),
                                   key=lambda x: x[0])
                print(f'      [{k}] leaf 數 = {len(sub_paths)}')
                for p, v in sub_paths:
                    print(f'        {p:55s} type={_type_name(v):10s} {_short(v)}')


# --------------------------------------------------------------------------- #
# 子任務 2: winlogbeat 6.x 全 unique EventID event_data 統計
# --------------------------------------------------------------------------- #
def subtask_2(scan: SchemaScan) -> None:
    print('\n' + '=' * 78)
    print(f'子任務 2 [{scan.label}] — winlogbeat 6.x 全 EventID event_data 統計')
    print('=' * 78)

    eids = list(scan.eventid_order.keys())
    print(f'\n樣本檔: {scan.path.name}')
    print(f'總事件數: {scan.total_events}')
    print(f'unique EventID 數: {len(eids)}')

    print('\n--- (a) 每 EventID 的 event_data 欄位 list (union 該 EID 全事件) ---')
    for eid in eids:
        cnt = scan.count_per_eid[eid]
        paths = sorted(scan.event_data_paths_per_eid.get(eid, set()))
        print(f'\n  EventID={eid!r}  count={cnt}  event_data fields={len(paths)}')
        for p in paths:
            print(f'    event_data.{p}')

    print('\n--- (b) event_data 欄位 cross-EventID 出現率 (union 視角) ---')
    field_to_eids: Dict[str, Set[Any]] = {}
    for eid, paths in scan.event_data_paths_per_eid.items():
        for p in paths:
            field_to_eids.setdefault(p, set()).add(eid)

    total_eids = len(eids)
    rows: List[Tuple[str, int, float, List[Any]]] = []
    for f, e_set in field_to_eids.items():
        n = len(e_set)
        ratio = (n / total_eids * 100) if total_eids else 0.0
        rows.append((f, n, ratio, sorted(e_set)))
    # 出現率高 → 低排序
    rows.sort(key=lambda r: (-r[1], r[0]))

    total_unique_fields = len(rows)
    print(f'  總不重複 event_data 欄位數: {total_unique_fields}')
    print(f'  (失敗門檻: > {MAX_WINLOGBEAT_EVENT_DATA_FIELDS})')
    print()
    print(f'  {"field":40s} {"#EIDs":>6s} {"ratio":>8s}  EventID list')
    print(f'  {"-"*40} {"-"*6} {"-"*8}  {"-"*30}')
    for f, n, r, e_list in rows:
        e_str = ','.join(str(x) for x in e_list)
        if len(e_str) > 50:
            e_str = e_str[:47] + '...'
        print(f'  {f:40s} {n:6d} {r:7.1f}%  {e_str}')


# --------------------------------------------------------------------------- #
# 子任務 3: 共同 EventID 下 4 schema 核心欄位路徑差異
# --------------------------------------------------------------------------- #
def subtask_3(scans: Dict[str, SchemaScan]) -> Tuple[Optional[Any], List[str]]:
    print('\n' + '=' * 78)
    print('子任務 3 — 共同 EventID 下 4 schema 核心欄位路徑差異')
    print('=' * 78)

    # 各 schema 的 EventID 集合 (用 int / 原值做交集; 已在 _detect_event_id 統一轉 int 若可)
    schema_eids: Dict[str, Set[Any]] = {
        label: set(s.eventid_order.keys()) for label, s in scans.items()
    }
    print('\n--- 各 schema 的 EventID 集合 ---')
    for label, eids in schema_eids.items():
        print(f'  {label:25s} count={len(eids)}  EIDs={sorted(eids, key=str)}')

    common = set.intersection(*schema_eids.values()) if schema_eids else set()
    print(f'\n--- 4 schema 共同 EventID ---')
    print(f'  intersection = {sorted(common, key=str)}')

    candidates: List[Tuple[Any, int]] = []
    for eid in common:
        # 用 4 schema 中 min count 為排序依據 — 越多越穩
        m = min(scans[lab].count_per_eid[eid] for lab in scans)
        candidates.append((eid, m))
    # 任務建議優先 Sysmon 1 或 Security 4624 (欄位最豐富);
    # 再來 Security 4688 (process create), 最後依 min count 排序.
    SUBTASK3_PREFERENCE = [1, 4624, 4688]
    def _rank(eid_pair: Tuple[Any, int]) -> Tuple[int, int, str]:
        eid, cnt = eid_pair
        try:
            i = SUBTASK3_PREFERENCE.index(eid) if isinstance(eid, int) else 9999
        except ValueError:
            i = 9999
        return (i, -cnt, str(eid))
    candidates.sort(key=_rank)

    if not candidates:
        print('\n  [FAIL] 4 schema 完全找不到共同 EventID — 觸發失敗條件 3')
        return None, []

    chosen, min_count = candidates[0]
    print(f'\n  選定共同 EventID = {chosen!r} (4 schema 最小 count = {min_count})')
    print(f'  排序偏好: Sysmon 1 / Security 4624 / Security 4688 / min count')
    print(f'  共同候選 ranking (top 5): {candidates[:5]}')

    # 取每 schema 的第 1 事件
    print(f'\n--- 共同 EventID={chosen!r} 下 5 個核心欄位的可達路徑 (大小寫不敏感末段比對) ---')
    print(f'\n  {"field":22s} | NXLog_hybrid          | OTRF_flat_v2          | OTRF_flat             | winlogbeat_6x_preECS')
    print(f'  {"-"*22}-+-{"-"*21}-+-{"-"*21}-+-{"-"*21}-+-{"-"*30}')
    # 直接列每欄位
    for field in SUBTASK3_TARGET_FIELDS:
        cells: List[str] = []
        for label in ('NXLog_hybrid', 'OTRF_flat_v2', 'OTRF_flat', WINLOGBEAT_LABEL):
            ev = scans[label].first_event_per_eid[chosen]
            hits = _find_paths_by_field_name(ev, field)
            if not hits:
                cells.append('<not found>')
            else:
                p, v = hits[0]
                cells.append(f'{p}={_short(v, 30)}')
        # 多行印出 (避免超寬)
        print(f'\n  field = {field}')
        for label, cell in zip(('NXLog_hybrid', 'OTRF_flat_v2', 'OTRF_flat', WINLOGBEAT_LABEL), cells):
            print(f'    {label:25s} -> {cell}')

    return chosen, [label for label in scans]


# --------------------------------------------------------------------------- #
# 失敗條件檢查
# --------------------------------------------------------------------------- #
def check_failures(scans: Dict[str, SchemaScan],
                   subtask3_chosen: Optional[Any]) -> List[str]:
    failures: List[str] = []
    # (1) unique EventID < 5
    for label, s in scans.items():
        n = len(s.eventid_order)
        if n < MIN_UNIQUE_EVENTIDS:
            failures.append(
                f'失敗條件 1: [{label}] unique EventID = {n} (< {MIN_UNIQUE_EVENTIDS}); '
                f'樣本檔 {s.path.name} 事件單一, 需換樣本'
            )
    # (2) winlogbeat 6.x event_data 欄位 > 100
    wls = scans.get(WINLOGBEAT_LABEL)
    if wls is not None:
        all_fields: Set[str] = set()
        for paths in wls.event_data_paths_per_eid.values():
            all_fields |= paths
        n_fields = len(all_fields)
        if n_fields > MAX_WINLOGBEAT_EVENT_DATA_FIELDS:
            failures.append(
                f'失敗條件 2: winlogbeat 6.x event_data 不重複欄位 = {n_fields} '
                f'(> {MAX_WINLOGBEAT_EVENT_DATA_FIELDS}); B2 設計範圍要重新評估'
            )
    # (3) 4 schema 無共同 EventID
    if subtask3_chosen is None:
        failures.append('失敗條件 3: 4 schema 完全找不到共同 EventID; B2 normalize 介面要重新設計')
    return failures


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main() -> None:
    missing = []
    for label, fname in SAMPLES:
        if not (MORDOR_DIR / fname).exists():
            missing.append((label, fname))
    if missing:
        print('[ERROR] 樣本檔不存在:', file=sys.stderr)
        for s, f in missing:
            print(f'  {s}: {f}', file=sys.stderr)
        sys.exit(1)

    scans: Dict[str, SchemaScan] = {}
    for label, fname in SAMPLES:
        s = SchemaScan(label, MORDOR_DIR / fname)
        s.scan(collect_event_data_per_eid=(label == WINLOGBEAT_LABEL))
        scans[label] = s

    # 子任務 1: 4 schema 各跑 (按 SAMPLES 順序)
    for label, _ in SAMPLES:
        subtask_1(scans[label])

    # 子任務 2: 僅 winlogbeat 6.x
    subtask_2(scans[WINLOGBEAT_LABEL])

    # 子任務 3: 4 schema 共同 EventID 比較
    chosen, _ = subtask_3(scans)

    # 失敗條件檢查
    print('\n' + '=' * 78)
    print('失敗條件檢查')
    print('=' * 78)
    failures = check_failures(scans, chosen)
    if not failures:
        print('\n  [PASS] 3 個失敗條件皆未觸發, B2 可進入 spec 階段')
    else:
        print('\n  [STOP] 觸發以下失敗條件, 請留二次裁示:')
        for f in failures:
            print(f'    - {f}')


if __name__ == '__main__':
    main()

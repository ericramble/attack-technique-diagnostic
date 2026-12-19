# -*- coding: utf-8 -*-
"""策略 A:以 ProcessGuid 分組建立事件序列 (A4 複用適配)。

Adapted from paper 1 src/preprocessing/sequence_builder_a.py (commit 4bf8e84,
Phase 1.3 frozen). 完整複製 paper 1 邏輯, 僅變動:
  - 移除原 `_iter_events()` 與 `_detect_format()` 定義
  - 改 `from .event_iterator import iter_events`
  - `load_events_dataframe()` 內 `_iter_events(path)` → `iter_events(path)`
  - 其他常數 (PREFIXES / MIN_SEQUENCE_LEN / SENTINEL_PROCESSGUID) 與函式
    (get_tool_prefix / load_events_dataframe / build_sequences_processguid / main)
    完全沿用 paper 1 邏輯

設計選擇: 論文 1 採「刻意鬆耦合」(builder_a 與 builder_b 各自定義 _iter_events),
論文 2 改採「event_iterator 共用 module」, 原因見 src/preprocessing/event_iterator.py
docstring。

主實驗用, 僅涵蓋帶 ProcessGuid 的 Sysmon 事件 (Phase 1.1 統計約 29.5%)。
不帶 ProcessGuid 的事件留給策略 B 處理。

設計依據: paper 1 `results/logs/decision_20260425_sequence_grouping.md`

PREFIXES 暫不擴充 (empire 系列暫保留 'other' 分類, 等 Phase 2 處理 empire_apt3
時再決定, 對齊 Phase 1.3 plan)。
"""
from __future__ import annotations

import pickle
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

from .event_iterator import iter_events
from .same_granularity_event_adapter import adapt_for_same_granularity_builder


PREFIXES = ['cmd', 'psh', 'msf', 'covenant', 'proxylogon', 'rdp', 'schtask', 'credential']
MIN_SEQUENCE_LEN = 2  # 單事件不算序列

# Sysmon 對「無法判定來源 process」的 fallback GUID。會把跨多日的無關事件誤合併,必須排除。
SENTINEL_PROCESSGUID = '{00000000-0000-0000-0000-000000000000}'


def get_tool_prefix(filename: str) -> str:
    for p in PREFIXES:
        if filename.startswith(p + '_'):
            return p
    return 'other'


def load_events_dataframe(raw_dir: Path) -> pd.DataFrame:
    """掃描 raw_dir 所有 *.json,回傳事件 DataFrame。

    僅保留下游需要的欄位,並附上 source_file / tool_prefix。
    """
    rows: List[Dict[str, Any]] = []
    for path in sorted(raw_dir.glob('*.json')):
        prefix = get_tool_prefix(path.name)
        for ev in iter_events(path):
            # C2.5 / CAV-013 對策: 4-schema adapter, 讓 winlogbeat 6.x 也能餵 8 欄位介面.
            # 3 個 flat schema (NXLog / OTRF v2 / OTRF flat) no-op shallow copy;
            # winlogbeat 6.x: B1 dispatch + B2 normalize + 3 rename (event_id/log_name/host.name).
            ev = adapt_for_same_granularity_builder(ev)
            rows.append({
                'EventID': ev.get('EventID'),
                'Channel': ev.get('Channel'),
                'ProcessGuid': ev.get('ProcessGuid'),
                '@timestamp': ev.get('@timestamp'),
                'UtcTime': ev.get('UtcTime'),
                'TimeCreated': ev.get('TimeCreated'),
                'Hostname': ev.get('Hostname'),
                'Image': ev.get('Image'),
                'tool_prefix': prefix,
                'source_file': path.name,
            })
    return pd.DataFrame(rows)


def build_sequences_processguid(events: pd.DataFrame) -> List[Dict[str, Any]]:
    """以 (ProcessGuid, source_file) 為複合鍵分組建立序列 (策略 A v2)。

    複合鍵設計理由 (決策日 2026-04-25): 實測 Mordor 同一個 ProcessGuid 會橫跨
    最多 21 個 atomic 技術 JSON 檔, 純 ProcessGuid 分組會把多個技術混成單一序列,
    造成標籤模糊與 train/test leakage。改以 (PG, source_file) 為單位後,
    同一個 process 在不同 atomic 測試裡的事件被視為獨立序列。

    流程:
      1. 過濾掉 `ProcessGuid` 為空的事件 (屬於策略 B 處理範圍)
      2. 過濾 sentinel ProcessGuid ({00000000-...})
      3. `Channel` 一律 lowercase (修正 Phase 1.1 發現的 Security/security 不一致)
      4. `EventID` 統一轉為 int (少數非 Sysmon 事件可能是字串)
      5. timestamp fallback: `@timestamp` → `UtcTime` → `TimeCreated`, 全失敗則捨棄
      6. 依 (ProcessGuid, source_file, timestamp) 排序後 group by 複合鍵
      7. 過濾長度 < MIN_SEQUENCE_LEN 的序列

    Args:
        events: 事件 DataFrame, 需含欄位
            EventID, Channel, ProcessGuid, @timestamp, UtcTime, TimeCreated,
            Hostname, Image, tool_prefix, source_file

    Returns:
        list of dict, each:
        {
            "process_guid": str,
            "source_file": str,
            "tokens": List[Tuple[int, str]],   # (EventID, channel_lower) by time
            "metadata": {
                "host": str,
                "image": str,
                "first_timestamp": str (ISO 8601),
                "last_timestamp": str (ISO 8601),
                "duration_seconds": float,
                "tool_prefix": str,
            },
        }
    """
    df = events.copy()

    # 1. 過濾無 ProcessGuid
    df = df[df['ProcessGuid'].notna() & (df['ProcessGuid'].astype(str) != '')]
    if df.empty:
        return []

    # 2. 排除 sentinel PG
    df = df[df['ProcessGuid'].astype(str) != SENTINEL_PROCESSGUID]
    if df.empty:
        return []

    # 3. Channel lowercase
    df['Channel'] = df['Channel'].fillna('').astype(str).str.lower()

    # 4. EventID 轉 int (無法轉者捨棄)
    df['EventID'] = pd.to_numeric(df['EventID'], errors='coerce')
    df = df[df['EventID'].notna()]
    df['EventID'] = df['EventID'].astype(int)

    # 5. timestamp fallback: @timestamp → UtcTime → TimeCreated
    df['_ts'] = pd.to_datetime(df['@timestamp'], errors='coerce', utc=True)
    if 'UtcTime' in df.columns:
        miss = df['_ts'].isna()
        if miss.any():
            df.loc[miss, '_ts'] = pd.to_datetime(
                df.loc[miss, 'UtcTime'], errors='coerce', utc=True)
    if 'TimeCreated' in df.columns:
        miss = df['_ts'].isna()
        if miss.any():
            df.loc[miss, '_ts'] = pd.to_datetime(
                df.loc[miss, 'TimeCreated'], errors='coerce', utc=True)
    df = df[df['_ts'].notna()]
    if df.empty:
        return []

    # 6. 排序:以 (ProcessGuid, source_file, _ts)
    df = df.sort_values(['ProcessGuid', 'source_file', '_ts'])

    # 7. group by 複合鍵 + 長度過濾
    sequences: List[Dict[str, Any]] = []
    for (pg, src_file), group in df.groupby(['ProcessGuid', 'source_file'], sort=False):
        if len(group) < MIN_SEQUENCE_LEN:
            continue
        tokens = list(zip(
            group['EventID'].tolist(),
            group['Channel'].tolist(),
        ))
        first_ts = group['_ts'].iloc[0]
        last_ts = group['_ts'].iloc[-1]
        duration = (last_ts - first_ts).total_seconds()

        hosts = group['Hostname'].dropna().astype(str).mode()
        images = group['Image'].dropna().astype(str).mode()
        # tool_prefix 在同一 source_file 內必為定值
        prefix_val = group['tool_prefix'].iloc[0] if 'tool_prefix' in group.columns else 'other'

        sequences.append({
            'process_guid': str(pg),
            'source_file': str(src_file),
            'tokens': tokens,
            'metadata': {
                'host': hosts.iloc[0] if not hosts.empty else '',
                'image': images.iloc[0] if not images.empty else '',
                'first_timestamp': first_ts.isoformat(),
                'last_timestamp': last_ts.isoformat(),
                'duration_seconds': float(duration),
                'tool_prefix': str(prefix_val) if pd.notna(prefix_val) else 'other',
            },
        })
    return sequences


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    raw_dir = project_root / 'data' / 'raw'
    out_dir = project_root / 'data' / 'processed' / 'strategy_a'
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f'[info] 載入 {raw_dir}')
    events = load_events_dataframe(raw_dir)
    n_total = len(events)
    print(f'[info] 事件總數: {n_total:,}')

    # ProcessGuid 覆蓋
    mask_pg = events['ProcessGuid'].notna() & (events['ProcessGuid'].astype(str) != '')
    n_with_pg = int(mask_pg.sum())
    n_without_pg = n_total - n_with_pg
    print(f'[info] 帶 ProcessGuid: {n_with_pg:,} ({n_with_pg/n_total*100:.1f}%)')
    print(f'[info] 無 ProcessGuid (策略 B 處理): {n_without_pg:,}')

    # Sentinel PG 過濾統計
    pg_subset_all = events[mask_pg]
    n_sentinel = int((pg_subset_all['ProcessGuid'].astype(str) == SENTINEL_PROCESSGUID).sum())
    print(f'[info] Sentinel PG ({SENTINEL_PROCESSGUID}) 事件數: {n_sentinel}')

    pg_subset = pg_subset_all[pg_subset_all['ProcessGuid'].astype(str) != SENTINEL_PROCESSGUID]

    # EventID 可解析率
    eid_numeric = pd.to_numeric(pg_subset['EventID'], errors='coerce')
    n_eid_invalid = int(eid_numeric.isna().sum())
    print(f'[info] 非 sentinel PG 子集中無法轉 int 的 EventID: {n_eid_invalid}')

    # Timestamp fallback 使用率 (只看可成功解析者,逐級遞補)
    ts_at = pd.to_datetime(pg_subset['@timestamp'], errors='coerce', utc=True)
    ts_utc = pd.to_datetime(pg_subset.get('UtcTime'), errors='coerce', utc=True) \
        if 'UtcTime' in pg_subset.columns else pd.Series([pd.NaT] * len(pg_subset), index=pg_subset.index)
    ts_tc = pd.to_datetime(pg_subset.get('TimeCreated'), errors='coerce', utc=True) \
        if 'TimeCreated' in pg_subset.columns else pd.Series([pd.NaT] * len(pg_subset), index=pg_subset.index)
    n_use_at = int(ts_at.notna().sum())
    n_use_utc = int((ts_at.isna() & ts_utc.notna()).sum())
    n_use_tc = int((ts_at.isna() & ts_utc.isna() & ts_tc.notna()).sum())
    n_use_none = int((ts_at.isna() & ts_utc.isna() & ts_tc.isna()).sum())
    print(f'[info] Timestamp 來源使用:@timestamp={n_use_at:,} '
          f'+ UtcTime fallback={n_use_utc:,} '
          f'+ TimeCreated fallback={n_use_tc:,} '
          f'/ 全部失敗={n_use_none}')

    # 唯一 PG / 唯一 (PG, file) — 觀察跨檔分散現象
    n_pg_unique = pg_subset['ProcessGuid'].nunique()
    n_pg_file_unique = pg_subset.groupby(['ProcessGuid', 'source_file']).ngroups
    print(f'[info] 唯一 ProcessGuid (不含 sentinel): {n_pg_unique}')
    print(f'[info] 唯一 (ProcessGuid, source_file) 組合: {n_pg_file_unique}')
    print(f'[info] 跨檔倍率: {n_pg_file_unique / n_pg_unique:.2f} (同一 PG 平均出現在這麼多檔裡)')

    # 找出跨檔最嚴重的 PG (前 5)
    pg_file_counts = pg_subset.groupby('ProcessGuid')['source_file'].nunique().sort_values(ascending=False)
    print('[info] 跨檔最嚴重的 ProcessGuid Top 5:')
    for pg_id, n_files in pg_file_counts.head(5).items():
        print(f'    {n_files:>3d} 檔: {pg_id}')

    # 單事件 (PG, file) 數
    pgfile_event_counts = pg_subset.groupby(['ProcessGuid', 'source_file']).size()
    n_singletons = int((pgfile_event_counts < MIN_SEQUENCE_LEN).sum())
    print(f'[info] 單事件 (PG, file) 將被過濾: {n_singletons}')

    # 主邏輯
    sequences = build_sequences_processguid(events)
    n_seq = len(sequences)
    print(f'[info] 最終序列數: {n_seq}')

    if sequences:
        lengths = np.array([len(s['tokens']) for s in sequences])
        durations = np.array([s['metadata']['duration_seconds'] for s in sequences])
        print(f'[info] 序列長度: min={lengths.min()}, max={lengths.max()}, '
              f'mean={lengths.mean():.1f}, median={np.median(lengths):.0f}, '
              f'p95={np.percentile(lengths, 95):.0f}, p99={np.percentile(lengths, 99):.0f}')
        print(f'[info] 持續時間(秒): min={durations.min():.1f}, max={durations.max():.1f}, '
              f'median={np.median(durations):.1f}')

        prefix_count = Counter(s['metadata']['tool_prefix'] for s in sequences)
        print('[info] 各前綴序列數:')
        for p in PREFIXES:
            print(f'    {p}: {prefix_count.get(p, 0)}')

        covered_events = int(lengths.sum())
        print(f'[info] 序列涵蓋事件數: {covered_events:,} '
              f'({covered_events/n_total*100:.1f}% of {n_total:,} total)')

    out_path = out_dir / 'sequences.pkl'
    with open(out_path, 'wb') as f:
        pickle.dump(sequences, f, protocol=pickle.HIGHEST_PROTOCOL)
    size_kb = out_path.stat().st_size / 1024
    print(f'[ok] 寫出: {out_path}  ({size_kb:.1f} KB)')


if __name__ == '__main__':
    main()

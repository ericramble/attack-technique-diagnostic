# -*- coding: utf-8 -*-
"""策略 B:混合分組建立事件序列 (A4 複用適配, Phase 1.2 子步驟 4)。

Adapted from paper 1 src/preprocessing/sequence_builder_b.py (commit 4bf8e84,
Phase 1.3 frozen). 完整複製 paper 1 邏輯, 僅變動:
  - 移除原 `_iter_events()` 與 `_detect_format()` 定義
  - 改 `from .event_iterator import iter_events`
  - `load_events_dataframe()` 內 `_iter_events(path)` → `iter_events(path)`
  - 其他常數 (PREFIXES / MIN_SEQUENCE_LEN / SENTINEL_PROCESSGUID /
    DEFAULT_TIME_WINDOW_SECONDS / MAX_BUCKET_EVENTS) 與全部函式邏輯沿用 paper 1

設計選擇: paper 1 builder_b docstring 明示「刻意鬆耦合, 不 import builder_a 內部邏輯」。
paper 2 改採共用 event_iterator module, 原因見 src/preprocessing/event_iterator.py docstring。

依 ProcessGuid 有效性分流:
  * 有效 PG (不是 sentinel) → 沿用策略 A 的 (ProcessGuid, source_file) 分組邏輯
  * 無 PG / sentinel PG       → 用 (Hostname, source_file, 60s tumbling bucket) 分組

兩堆序列合併輸出至 `data/processed/strategy_b/sequences.pkl`。
metadata.grouping_method 區分來源 ('processguid' / 'time_window'),
論文 Methods 章節必須清楚區分這是「異質序列」。

設計依據: paper 1 `results/logs/decision_20260425_sequence_grouping.md` § 8 + § 11

PREFIXES 暫不擴充 (empire 系列暫保留 'other' 分類, 等 Phase 2 處理 empire_apt3
時再決定, 對齊 Phase 1.3 plan)。
"""
from __future__ import annotations

import argparse
import pickle
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

from .event_iterator import iter_events
from .same_granularity_event_adapter import adapt_for_same_granularity_builder


PREFIXES = ['cmd', 'psh', 'msf', 'covenant', 'proxylogon', 'rdp', 'schtask', 'credential']
MIN_SEQUENCE_LEN = 2

# Sysmon 對「無法判定來源 process」的 fallback GUID。會把跨多日的無關事件誤合併,必須排除。
SENTINEL_PROCESSGUID = '{00000000-0000-0000-0000-000000000000}'

# 時間 bucket 寬度 (秒)。Phase 1.2 預設 60s。
# TODO: Phase 4 消融實驗評估 30s / 60s / 120s 三個窗寬對 BiLSTM/Transformer 的影響。
DEFAULT_TIME_WINDOW_SECONDS = 60

# 二階切分:當單一時間 bucket 的事件數 > MAX_BUCKET_EVENTS 時,
# 按 event-count 切成多段 (避免 14k+ token 序列導致 Transformer OOM)。
# 預設 256 對齊 Phase 3.4 max_seq_length 消融實驗的上界 (候選 64/128/256)。
# TODO: Phase 4 消融實驗會評估 N=128/256/512 的影響。
MAX_BUCKET_EVENTS = 256


def get_tool_prefix(filename: str) -> str:
    for p in PREFIXES:
        if filename.startswith(p + '_'):
            return p
    return 'other'


def load_events_dataframe(raw_dir: Path) -> pd.DataFrame:
    """掃描 raw_dir 所有 *.json,回傳事件 DataFrame。"""
    rows: List[Dict[str, Any]] = []
    for path in sorted(raw_dir.glob('*.json')):
        prefix = get_tool_prefix(path.name)
        for ev in iter_events(path):
            # C2.5 / CAV-013 對策: 4-schema adapter, 讓 winlogbeat 6.x 也能餵 8 欄位介面.
            # 3 個 flat schema (NXLog / OTRF v2 / OTRF flat) no-op shallow copy;
            # winlogbeat 6.x: B1 dispatch + B2 normalize + 3 rename (event_id/log_name/host.name).
            # UNKNOWN events (system internal EID 5857/40961 等, <2%): shallow copy, builder drops via EventID notna.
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


def _normalize(df: pd.DataFrame) -> pd.DataFrame:
    """共用預處理:Channel lowercase、EventID 轉 int、timestamp fallback chain。"""
    df = df.copy()
    df['Channel'] = df['Channel'].fillna('').astype(str).str.lower()
    df['EventID'] = pd.to_numeric(df['EventID'], errors='coerce')
    df = df[df['EventID'].notna()]
    df['EventID'] = df['EventID'].astype(int)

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
    return df


def _build_pg_sequences(pg_pile: pd.DataFrame) -> List[Dict[str, Any]]:
    """Pile 1:以 (ProcessGuid, source_file) 分組。沿用策略 A 邏輯, 但加 grouping_method。"""
    out: List[Dict[str, Any]] = []
    if pg_pile.empty:
        return out
    pg_sorted = pg_pile.sort_values(['ProcessGuid', 'source_file', '_ts'])
    for (pg, src_file), group in pg_sorted.groupby(['ProcessGuid', 'source_file'], sort=False):
        if len(group) < MIN_SEQUENCE_LEN:
            continue
        tokens = list(zip(group['EventID'].tolist(), group['Channel'].tolist()))
        first_ts = group['_ts'].iloc[0]
        last_ts = group['_ts'].iloc[-1]
        hosts = group['Hostname'].dropna().astype(str).mode()
        images = group['Image'].dropna().astype(str).mode()
        prefix_val = group['tool_prefix'].iloc[0] if 'tool_prefix' in group.columns else 'other'
        out.append({
            'process_guid': str(pg),
            'source_file': str(src_file),
            'tokens': tokens,
            'metadata': {
                'host': hosts.iloc[0] if not hosts.empty else '',
                'image': images.iloc[0] if not images.empty else '',
                'first_timestamp': first_ts.isoformat(),
                'last_timestamp': last_ts.isoformat(),
                'duration_seconds': float((last_ts - first_ts).total_seconds()),
                'tool_prefix': str(prefix_val) if pd.notna(prefix_val) else 'other',
                'grouping_method': 'processguid',
            },
        })
    return out


def _emit_time_window_chunk(group: pd.DataFrame,
                            host: Any,
                            src_file: str,
                            bucket: pd.Timestamp,
                            grouping_method: str,
                            split_index: int = None,
                            total_splits: int = None) -> Dict[str, Any]:
    """把一段 bucket (或其切分後的 chunk) 轉成單一序列 dict。"""
    tokens = list(zip(group['EventID'].tolist(), group['Channel'].tolist()))
    first_ts = group['_ts'].iloc[0]
    last_ts = group['_ts'].iloc[-1]
    images = group['Image'].dropna().astype(str).mode()
    prefix_val = group['tool_prefix'].iloc[0] if 'tool_prefix' in group.columns else 'other'

    metadata = {
        'host': str(host) if pd.notna(host) else '',
        'image': images.iloc[0] if not images.empty else '',
        'first_timestamp': first_ts.isoformat(),
        'last_timestamp': last_ts.isoformat(),
        'duration_seconds': float((last_ts - first_ts).total_seconds()),
        'tool_prefix': str(prefix_val) if pd.notna(prefix_val) else 'other',
        'grouping_method': grouping_method,
        'time_bucket_start': bucket.isoformat(),
    }
    if split_index is not None:
        metadata['split_index'] = int(split_index)
        metadata['total_splits'] = int(total_splits)

    return {
        'process_guid': None,
        'source_file': str(src_file),
        'tokens': tokens,
        'metadata': metadata,
    }


def _build_time_window_sequences(other_pile: pd.DataFrame,
                                 time_window_seconds: int,
                                 max_bucket_events: int = MAX_BUCKET_EVENTS) -> List[Dict[str, Any]]:
    """Pile 2:以 (Hostname, source_file, tumbling time bucket) 分組 + 二階切分。

    第一階段:bucket 對齊到 epoch 秒的整數倍:bucket_start = floor(epoch_s / W) * W。
    保證同 bucket 內所有事件 timestamp 差 ≤ W 秒。為何在 grouping key 內保留 source_file:
    避免不同 atomic 測試的事件被合併 (與策略 A 的設計動機一致)。

    第二階段:當單一 bucket 事件數 > max_bucket_events 時,按 event-count 切分。
    Mordor 的 Security/PowerShell 事件呈密集爆發 (單個 60s bucket 內可達 14k+ 事件),
    若不切會撐爆 Transformer 注意力 (O(n²) 記憶體), 也使 BiLSTM 在 truncate 後丟失過多資訊。

    切分後 metadata:
      * grouping_method = 'time_window_split'
      * split_index = 0, 1, 2, ...
      * total_splits = 該 bucket 切成幾段
    未切分 metadata:grouping_method = 'time_window', 無 split 欄位。
    """
    out: List[Dict[str, Any]] = []
    if other_pile.empty:
        return out
    epoch_s = (other_pile['_ts'].astype('int64') // 1_000_000_000)
    bucket_s = (epoch_s // time_window_seconds) * time_window_seconds
    other_pile = other_pile.assign(
        _bucket_start=pd.to_datetime(bucket_s, unit='s', utc=True)
    )
    other_sorted = other_pile.sort_values(
        ['Hostname', 'source_file', '_bucket_start', '_ts'])
    for (host, src_file, bucket), group in other_sorted.groupby(
            ['Hostname', 'source_file', '_bucket_start'], sort=False):
        n = len(group)
        if n < MIN_SEQUENCE_LEN:
            continue

        if n <= max_bucket_events:
            # 第一階段:bucket 不需切
            out.append(_emit_time_window_chunk(
                group, host, src_file, bucket,
                grouping_method='time_window',
            ))
        else:
            # 第二階段:按 event-count 切成 ceil(n / N) 段
            total_splits = (n + max_bucket_events - 1) // max_bucket_events
            for i in range(total_splits):
                start = i * max_bucket_events
                end = min(start + max_bucket_events, n)
                chunk = group.iloc[start:end]
                if len(chunk) < MIN_SEQUENCE_LEN:
                    continue  # 末段可能僅 1 筆, 過濾
                out.append(_emit_time_window_chunk(
                    chunk, host, src_file, bucket,
                    grouping_method='time_window_split',
                    split_index=i,
                    total_splits=total_splits,
                ))
    return out


def build_sequences_hybrid(events: pd.DataFrame,
                           time_window_seconds: int = DEFAULT_TIME_WINDOW_SECONDS,
                           max_bucket_events: int = MAX_BUCKET_EVENTS) -> List[Dict[str, Any]]:
    """混合策略主函式:依 ProcessGuid 有效性分流建立序列。

    流程:
      1. _normalize:Channel lowercase、EventID 轉 int、timestamp fallback
      2. 分流:
         - 有效 PG = ProcessGuid 非空且非 sentinel
         - 其餘 = 無 PG 或 sentinel PG
      3. Pile 1 (有效 PG) → (ProcessGuid, source_file) 分組
         metadata.grouping_method = 'processguid'
      4. Pile 2 (其餘) → (Hostname, source_file, time_bucket) 分組 + 二階切分
         未超過 N=MAX_BUCKET_EVENTS 的 bucket:grouping_method = 'time_window'
         超過 N 的 bucket:按 event-count 切成 ceil(n/N) 段,
                            grouping_method = 'time_window_split'
                            metadata 加 split_index / total_splits
      5. 兩 pile 合併並按 first_timestamp 排序輸出

    Args:
        events: 事件 DataFrame, 需含 EventID, Channel, ProcessGuid, @timestamp,
            UtcTime, TimeCreated, Hostname, Image, tool_prefix, source_file
        time_window_seconds: time bucket 寬度 (秒)。預設 60。

    Returns:
        list of dict, 每筆形如:
        {
            "process_guid": str | None,    # None 表示來自 time_window pile
            "source_file": str,
            "tokens": List[Tuple[int, str]],
            "metadata": {
                "host": str,
                "image": str,
                "first_timestamp": str (ISO 8601),
                "last_timestamp": str (ISO 8601),
                "duration_seconds": float,
                "tool_prefix": str,
                "grouping_method": "processguid" | "time_window" | "time_window_split",
                "time_bucket_start": str (ISO 8601, time_window 與 time_window_split 才有),
                "split_index": int (僅 time_window_split),
                "total_splits": int (僅 time_window_split),
            },
        }
    """
    df = _normalize(events)
    if df.empty:
        return []

    pg_str = df['ProcessGuid'].astype(str)
    has_valid_pg = (
        df['ProcessGuid'].notna()
        & (pg_str != '')
        & (pg_str != SENTINEL_PROCESSGUID)
    )
    pg_pile = df[has_valid_pg]
    other_pile = df[~has_valid_pg]

    sequences: List[Dict[str, Any]] = []
    sequences.extend(_build_pg_sequences(pg_pile))
    sequences.extend(_build_time_window_sequences(other_pile, time_window_seconds, max_bucket_events))

    sequences.sort(key=lambda s: s['metadata']['first_timestamp'])
    return sequences


def main() -> None:
    parser = argparse.ArgumentParser(
        description='策略 B:混合分組 + 二階切分 (Phase 1.2 子步驟 4)')
    parser.add_argument(
        '--no-split', action='store_true',
        help='停用二階切分, 產生 α baseline (預設輸出檔名 sequences_alpha_baseline.pkl)')
    parser.add_argument(
        '--time-window', type=int, default=DEFAULT_TIME_WINDOW_SECONDS,
        metavar='SEC',
        help=f'時間 bucket 寬度 (秒)。預設 {DEFAULT_TIME_WINDOW_SECONDS}')
    parser.add_argument(
        '--max-bucket-events', type=int, default=MAX_BUCKET_EVENTS,
        metavar='N',
        help=f'二階切分閾值 (單一 bucket 事件數 > N 即切分)。預設 {MAX_BUCKET_EVENTS}')
    parser.add_argument(
        '--output', type=str, default=None,
        help='輸出檔名 (相對於 data/processed/strategy_b/)。'
             '預設依 --no-split 自動決定')
    args = parser.parse_args()

    if args.no_split:
        max_bucket_events = 10**9   # 實質關閉切分
        default_output = 'sequences_alpha_baseline.pkl'
        print('[info] --no-split 模式:停用二階切分 (α baseline)')
    else:
        max_bucket_events = args.max_bucket_events
        default_output = 'sequences.pkl'
    output_name = args.output or default_output

    project_root = Path(__file__).resolve().parents[2]
    raw_dir = project_root / 'data' / 'raw'
    out_dir = project_root / 'data' / 'processed' / 'strategy_b'
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f'[info] 載入 {raw_dir}')
    events = load_events_dataframe(raw_dir)
    n_total = len(events)
    print(f'[info] 事件總數: {n_total:,}')

    # 分流前統計
    pg_str = events['ProcessGuid'].astype(str)
    n_valid_pg_events = int((events['ProcessGuid'].notna() & (pg_str != '') & (pg_str != SENTINEL_PROCESSGUID)).sum())
    n_sentinel = int((pg_str == SENTINEL_PROCESSGUID).sum())
    n_no_pg = int((events['ProcessGuid'].isna() | (pg_str == '')).sum())
    print(f'[info] 分流: 有效 PG={n_valid_pg_events:,} / sentinel={n_sentinel} / 無 PG={n_no_pg:,}')

    sequences = build_sequences_hybrid(
        events,
        time_window_seconds=args.time_window,
        max_bucket_events=max_bucket_events,
    )
    n_seq = len(sequences)
    n_label = '∞' if max_bucket_events >= 10**8 else str(max_bucket_events)
    print(f'[info] 最終序列數: {n_seq}  (time_window={args.time_window}s, N={n_label})')

    by_method = Counter(s['metadata']['grouping_method'] for s in sequences)
    n_pg_seq = by_method.get('processguid', 0)
    n_tw_seq = by_method.get('time_window', 0)
    n_tws_seq = by_method.get('time_window_split', 0)
    print(f'[info] grouping_method 分布: processguid={n_pg_seq} / '
          f'time_window={n_tw_seq} / time_window_split={n_tws_seq}')

    # 切分了幾個原始 bucket
    split_buckets = set()
    for s in sequences:
        if s['metadata']['grouping_method'] == 'time_window_split':
            key = (s['metadata']['host'], s['source_file'], s['metadata']['time_bucket_start'])
            split_buckets.add(key)
    print(f'[info] 被二階切分的原始 bucket 數: {len(split_buckets)}')

    if sequences:
        lengths = np.array([len(s['tokens']) for s in sequences])
        print(f'[info] 序列長度 (全體): min={lengths.min()}, max={lengths.max()}, '
              f'mean={lengths.mean():.1f}, median={np.median(lengths):.0f}, '
              f'p95={np.percentile(lengths, 95):.0f}, p99={np.percentile(lengths, 99):.0f}')

        # 各前綴
        prefix_count = Counter(s['metadata']['tool_prefix'] for s in sequences)
        print('[info] 各前綴序列數 (全體):')
        for p in PREFIXES:
            print(f'    {p}: {prefix_count.get(p, 0)}')

        # 涵蓋率
        covered = int(lengths.sum())
        print(f'[info] 序列涵蓋事件: {covered:,} ({covered/n_total*100:.1f}%)')

        # 三組 grouping_method 各自統計
        for label, method in [('PG  ', 'processguid'),
                               ('TW  ', 'time_window'),
                               ('TWs ', 'time_window_split')]:
            sub = [s for s in sequences if s['metadata']['grouping_method'] == method]
            if not sub:
                continue
            l = np.array([len(s['tokens']) for s in sub])
            cov = int(l.sum())
            print(f'[info] {label}pile: {len(sub):>4d} seq / events {cov:>6,} '
                  f'/ mean_len={l.mean():>6.1f} median={np.median(l):>3.0f} max={l.max()}')

    out_path = out_dir / output_name
    with open(out_path, 'wb') as f:
        pickle.dump(sequences, f, protocol=pickle.HIGHEST_PROTOCOL)
    print(f'[ok] 寫出: {out_path} ({out_path.stat().st_size/1024:.1f} KB)')


if __name__ == '__main__':
    main()

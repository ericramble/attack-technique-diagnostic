# -*- coding: utf-8 -*-
"""same_granularity_event_adapter: 適配 4-schema event 給同粒度 baseline sequence_builder 8 欄位介面.

Phase 1.3 Step 1.3.44 實作, 對齊 CAV-013 對策 (同粒度 baseline builder 對 winlogbeat 6.x 不相容).

設計動機 (Step 1.3.38 + 1.3.43 揭露):
  同粒度 baseline ``sequence_builder_a/b.load_events_dataframe()`` 用 8 個 top-level
  ``ev.get(...)`` 取值: EventID / Channel / ProcessGuid / @timestamp / UtcTime /
  TimeCreated / Hostname / Image. 3 個 flat schema (NXLog hybrid / OTRF flat v2 /
  OTRF flat) 8 欄位皆在 top-level, builder 直接可用. 但 winlogbeat 6.x preECS:
    - ``event_id`` (lowercase) 而非 ``EventID``
    - ``log_name`` 而非 ``Channel``
    - ``host.name`` 或 ``beat.hostname`` (nested) 而非 ``Hostname``
    - ``event_data.{ProcessGuid, UtcTime, Image}`` (nested) 而非 top-level
  結果: 同粒度 baseline builder 對 winlogbeat 6.x 事件 100% drop (EventID None →
  ``pd.to_numeric`` NaN → ``df = df[df['EventID'].notna()]`` 全濾掉) → 0 sequences.

本 adapter 銜接 B1 (schema_dispatcher) + B2 (event_normalizer) 並補 3 個 rename:

  winlogbeat 6.x event:
    1. ``dispatch(event)`` → schema_name (B1 unified_dict 不用, 已知 5-key
       projection 不適配 builder 的 8 欄位需求)
    2. ``normalize(event, schema_name)`` → shallow copy + 3 個 top-level 提升
       (B2 處理 ProcessGuid/UtcTime/Image)
    3. **本 adapter 補**: ``event_id`` → ``EventID``, ``log_name`` → ``Channel``,
       ``host.name`` (or ``beat.hostname``) → ``Hostname``

  其他 3 schema (NXLog hybrid / OTRF flat v2 / OTRF flat):
    ``normalize`` 已為 no-op (shallow copy), 8 欄位本就 top-level, adapter 直接
    return normalize 結果.

上游: ``schema_dispatcher.dispatch`` + ``event_normalizer.normalize``
下游: 同粒度 baseline ``sequence_builder_a/b.load_events_dataframe`` (vendored 於本 repo)

範圍邊界 (本 adapter 不做的事):
  - 不 mutate input event (深層 ``event_data`` dict 由 B2 保留, adapter 只
    shallow copy 後新增 top-level 欄位)
  - 不修改 B1 / B2 模組
  - 不改 同粒度 baseline builder 本身 (僅讓既有 builder 對 winlogbeat 6.x 可用; 整合
    入 builder 的 for-loop 留 Step 1.3.45)
  - 不做 NFKC 正規化 (對齊 B1 裁示, 實證 0% impact)
  - 不做 EventID-specific 邏輯 (對齊 B2 設計哲學)

對齊 CAV:
  - CAV-006 (跨資料集 schema 不同)
  - CAV-007 (Mordor 5 schema 共存)
  - CAV-013 (同粒度 baseline builder 對 winlogbeat 6.x 不相容)
"""
from __future__ import annotations

from typing import Any, Dict

from .event_normalizer import normalize
from .schema_dispatcher import SCHEMA_WINLOGBEAT_6X, dispatch


def adapt_for_same_granularity_builder(event: Dict[str, Any]) -> Dict[str, Any]:
    """讓單一 Mordor event 適配同粒度 baseline sequence_builder 8 欄位介面.

    對 3 flat schema (NXLog hybrid / OTRF flat v2 / OTRF flat): 8 欄位本就
    top-level, 直接 return ``normalize(event, schema_name)`` (shallow copy).

    對 winlogbeat 6.x: ``normalize`` 後加 3 個 top-level rename
    (event_id → EventID, log_name → Channel, host.name/beat.hostname → Hostname),
    讓 同粒度 baseline builder 的 ``ev.get('EventID')`` 等 8 個呼叫皆能取得 value.

    UNKNOWN 事件容錯 (Step 1.3.46 揭露): 部分 winlogbeat 6.x system internal
    events (EID 5857 service state / 40961 + 40962 PowerShell engine state /
    5858 / 20523 等, 佔 winlogbeat 6.x 約 0-2%) 無 ``event_data`` top-level 鍵,
    B1 ``dispatch`` 對其 raise ``ValueError``. 本 adapter 容錯: 對 UNKNOWN 事件
    返回 shallow copy of raw event, 讓 同粒度 baseline builder 自然處理 (這類事件 top-level
    無 ``EventID`` 大寫鍵, ``_normalize`` 階段 ``df = df[df['EventID'].notna()]``
    會 drop, 結果與 1.3.38 行為一致 — 不貢獻 sequences). 這保持 ECS 7.x 等
    真正 out-of-pool schema 不誤入 adapter pipeline.

    Args:
      event: Raw Mordor event dict (來自 ``iter_events``).

    Returns:
      新 dict (不 mutate input).
        - 4-way schema 之一: 含 同粒度 baseline builder 8 欄位需要的 top-level keys.
        - UNKNOWN (無法分類): shallow copy of raw event, 後續 builder drop.
    """
    try:
        schema_name, _unified = dispatch(event)
    except ValueError:
        # UNKNOWN 事件 (winlogbeat 6.x system internal / ECS 7.x / 其他):
        # 退回 shallow copy, 同粒度 baseline builder 用 EventID notna 過濾 (大概率 drop).
        # 這保持 1.3.38 對這類事件的處理一致, 不引入新行為.
        return dict(event)
    normalized = normalize(event, schema_name)

    if schema_name != SCHEMA_WINLOGBEAT_6X:
        # 其他 3 schema: normalize 已是 shallow copy, 8 欄位本就 top-level.
        return normalized

    # winlogbeat 6.x: B2 已提升 ProcessGuid/UtcTime/Image, 補 3 個 rename.
    result = dict(normalized)  # shallow copy 避免 mutate B2 的輸出

    # event_id → EventID (僅當 EventID 不存在於 top-level, 避免覆蓋既有值)
    if 'event_id' in result and 'EventID' not in result:
        result['EventID'] = result['event_id']

    # log_name → Channel
    if 'log_name' in result and 'Channel' not in result:
        result['Channel'] = result['log_name']

    # host.name (主要) 或 beat.hostname (fallback, Step 1.3.22 揭露兩者皆有) → Hostname
    if 'Hostname' not in result:
        host_obj = result.get('host')
        if isinstance(host_obj, dict) and 'name' in host_obj:
            result['Hostname'] = host_obj['name']
        else:
            beat_obj = result.get('beat')
            if isinstance(beat_obj, dict) and 'hostname' in beat_obj:
                result['Hostname'] = beat_obj['hostname']

    return result

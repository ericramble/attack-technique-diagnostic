# -*- coding: utf-8 -*-
"""B2 event normalizer — winlogbeat 6.x nested → flat 結構對齊 paper 1 builder.

Phase 1.3 Step 1.3.26 實作, 對齊三項裁示 (claude.ai 端依 Step 1.3.25 事實層揭露):

  1. **範圍 (方案 D)**: 只做 winlogbeat 6.x 的 3 欄位提升
     (`ProcessGuid` / `UtcTime` / `Image`), 不過濾任何 EID, 不對 134 個其他
     event_data 欄位處理, 不做 Security `ProcessName` → `Image` 命名統一.
  2. **unified 輸出欄位**: B1 + B2 處理後 4 schema 在 8 個 paper 1 builder 直接
     依賴的 top-level 欄位 (EventID / Channel / ProcessGuid / @timestamp /
     UtcTime / TimeCreated / Hostname / Image) 可一致以 ``ev.get('XXX')`` 取值
     (若該事件含該欄位).
  3. **非核心欄位處理**: winlogbeat 6.x event_data dict 保留不動, 提升 3 欄位
     後 raw event_data 透傳 (未來 Phase 2 可隨時撈 CommandLine / ParentProcessGuid
     等); 其他 3 schema (nxlog_hybrid / otrf_flat_v2 / otrf_flat) 本就 flat,
     原樣透傳 (return shallow copy).

範圍邊界 (B2 不做的事):
  - EID 過濾 (paper 1 builder schema-agnostic, 不分支 EID, 由 ProcessGuid
    存在性自然分流)
  - 命名統一 (Security `ProcessName` / Sysmon `Image` 並列, 不合併)
  - 展開 event_data 內非 3 欄位 (`CommandLine` / `TargetFilename` /
    `ScriptBlockText` 等仍留在 `event_data.*`)
  - mutate input event

依賴鏈:
  - 上游: ``src/preprocessing/event_iterator.iter_events`` (raw event) →
          ``src/preprocessing/schema_dispatcher.dispatch`` (4-way 分類 + 5 關鍵
          欄位淺層投影)
  - 本 module: 接受 raw event + ``schema_name``, 對 winlogbeat 6.x 做 nested
              → flat 結構展開, 其他 3 schema 透傳
  - 下游: ``src/preprocessing/sequence_builder_a/b.load_events_dataframe`` 用
          ``ev.get('ProcessGuid')`` / ``ev.get('Image')`` / ``ev.get('UtcTime')``
          等 top-level 取值 — normalize 後 4 schema 都可一致呼叫

B2 與 paper 1 builder 銜接邏輯:
  Paper 1 builder ``load_events_dataframe()`` 全部用 ``ev.get('top-level-key')``,
  無 ``event.get('event_data', {}).get('XXX')`` 這類 nested 取法 (Step 1.3.25
  子任務 1 完整 view 證實). winlogbeat 6.x 的 ProcessGuid / UtcTime / Image 在
  ``event_data`` 內 (Step 1.3.24 子任務 1 + 2 證實), 若不展開 builder 直接呼叫
  會拿到 None. B2 提升後 builder 不需要知道 schema 差異, 可一致呼叫
  ``ev.get('ProcessGuid')``.

CAV 引用:
  - CAV-006 (winlogbeat 6.x 巢狀欄位): B2 處理深層 nested
  - CAV-007 (Mordor 5 schema 共存): 訓練端 4-way 由 B1 + B2 共同處理
                                    (ECS 7.x → 論文 3 範圍, 由 B1 fail-fast)
"""
from __future__ import annotations

from typing import Any, Dict

from .schema_dispatcher import (
    SCHEMA_NXLOG_HYBRID,
    SCHEMA_OTRF_FLAT,
    SCHEMA_OTRF_FLAT_V2,
    SCHEMA_WINLOGBEAT_6X,
    TRAINING_POOL_SCHEMAS,
)

# Paper 1 builder 直接依賴的 8 top-level 欄位 (Step 1.3.25 / 1.3.26 子任務 1):
#   EventID / Channel / ProcessGuid / @timestamp / UtcTime / TimeCreated /
#   Hostname / Image
# B1 (schema_dispatcher) 處理 3 個 schema 命名差異: EventID / Channel / Hostname.
# B2 (本 module) 處理 winlogbeat 6.x 的 3 個 event_data 提升: 下方 3 欄位.
# 其餘 2 欄位 (@timestamp / TimeCreated) 由 builder fallback chain 自行處理.
WINLOGBEAT_PROMOTED_FIELDS = ('ProcessGuid', 'UtcTime', 'Image')


# --------------------------------------------------------------------------- #
# winlogbeat 6.x 專用展開
# --------------------------------------------------------------------------- #
def _normalize_winlogbeat_6x(event: Dict[str, Any]) -> Dict[str, Any]:
    """winlogbeat 6.x: event_data.{ProcessGuid, UtcTime, Image} → top-level.

    回傳新 dict (top-level shallow copy); 不 mutate input event.

    Behaviour:
      - 若 ``event_data`` 不是 dict (缺鍵或非 dict): 直接 shallow copy 透傳,
        不新增任何 top-level 欄位.
      - 若 ``event_data`` 內缺 ``ProcessGuid`` / ``UtcTime`` / ``Image`` 任一,
        該欄位不提升 (top-level 不新增 None).
        範例: PowerShell 4103 事件 event_data 只有 ``ContextInfo`` / ``Payload``,
        三欄位皆缺, normalize 後 top-level 不含任何提升欄位.
      - event_data dict 保留不動 (raw 透傳).
    """
    new_event = dict(event)
    event_data = event.get('event_data')
    if not isinstance(event_data, dict):
        return new_event
    for field in WINLOGBEAT_PROMOTED_FIELDS:
        if field in event_data:
            new_event[field] = event_data[field]
    return new_event


# --------------------------------------------------------------------------- #
# 主 API
# --------------------------------------------------------------------------- #
def normalize(event: Dict[str, Any], schema_name: str) -> Dict[str, Any]:
    """依 ``schema_name`` 對 event 做結構展開, 回傳新 dict (不 mutate input).

    處理規則 (對齊裁示 1):
      - ``winlogbeat_6x``: 把 ``event_data.{ProcessGuid, UtcTime, Image}`` 提升
        到 top-level (若存在); event_data dict 保留.
      - ``nxlog_hybrid`` / ``otrf_flat_v2`` / ``otrf_flat``: no-op 透傳
        (本就 flat 結構, 返回 shallow copy 以保證下游 mutate 不影響 input).

    Args:
      event: raw event dict (來自 ``iter_events``).
      schema_name: B1 ``dispatch(event)`` 回傳的 schema 名 (4-way 之一).

    Raises:
      ValueError: ``event`` 非 dict, 或 ``schema_name`` 不在 4-way 訓練 pool 內
                  (ECS 7.x → 論文 3 範圍, 由上游 B1 fail-fast 處理, 不應流入此).
    """
    if not isinstance(event, dict):
        raise ValueError(
            f'normalize expects dict event, got {type(event).__name__}'
        )
    if schema_name not in TRAINING_POOL_SCHEMAS:
        raise ValueError(
            f'schema_name {schema_name!r} not in training pool '
            f'{sorted(TRAINING_POOL_SCHEMAS)}'
        )
    if schema_name == SCHEMA_WINLOGBEAT_6X:
        return _normalize_winlogbeat_6x(event)
    # 其他 3 schema (nxlog_hybrid / otrf_flat_v2 / otrf_flat) no-op 透傳.
    # 仍返回 shallow copy: 避免下游 builder mutate result 時意外影響 raw input.
    return dict(event)

# -*- coding: utf-8 -*-
"""B1: 4-way schema dispatcher — Mordor 訓練端事件分類 + 淺層欄位投影。

Phase 1.3 Step 1.3.23 (2026-05-15) 實作, 對齊三項裁示:
  1. B1 兼做欄位投影但只「淺層」: classify_schema + 5 個關鍵欄位命名統一。
     event_data 展開、EventID-specific 欄位 mapping、深層 nested unwind 全留 B2。
  2. classify_schema 規則邏輯**字面複製**自 tools/mordor_schema_survey.py 的
     classify_schema(top_keys) (Step 1.3.6 凍結), 不 cross-import (tools/ → src/
     邊界乾淨)。返回 schema 名採 lowercase 短名 (nxlog_hybrid / otrf_flat_v2 /
     otrf_flat / winlogbeat_6x), 與 survey 'NXLog_hybrid' 等 source-of-truth 採
     一一對應 mapping (見 _SURVEY_TO_DISPATCHER_NAME)。
  3. 不做 NFKC 正規化: Mordor 訓練端 4 schema 各前 100 事件 NFKC 影響為 0%
     (Step 1.3.22 子任務 2 實證), APT3 Empire Commands 全 ASCII (Step 1.3.17
     子任務 4 實證), 雙重 YAGNI。

範圍邊界 (B1 不做的事):
  - event_data 展開 (winlogbeat 6.x event_data.* nested) → B2
  - EventID-specific 欄位 mapping (e.g. Sysmon 1 vs 3 vs 11) → B2
  - NFKC 正規化 → 已實證不需要 (CAV-003 後續更新為「理論風險, 實證 0%」)
  - 訓練 pool 外的 schema (ECS 7.x → 論文 3, UNKNOWN → fail-fast)

依賴: src/preprocessing/event_iterator.py iter_events (上游)
下游: B2 normalizer (處理 event_data 展開) + sequence_builder_a/b
       (用統一欄位名 EventID / Hostname / Channel / Timestamp / ProcessGuid)

CAV 引用:
  - CAV-006 (跨資料集 schema 不同): B1 處理識別 + 淺層投影, B2 處理深層 nested
  - CAV-007 (Mordor 5 schema 共存): 訓練端 4-way 由 B1 處理, ECS 7.x 留論文 3
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

# --------------------------------------------------------------------------- #
# 公開 schema 名 (lowercase 短名) — 對齊 mordor_schema_survey naming
# --------------------------------------------------------------------------- #
SCHEMA_NXLOG_HYBRID = 'nxlog_hybrid'
SCHEMA_OTRF_FLAT_V2 = 'otrf_flat_v2'
SCHEMA_OTRF_FLAT = 'otrf_flat'
SCHEMA_WINLOGBEAT_6X = 'winlogbeat_6x'

# 4-way 訓練端範圍 (B1 處理對象)
TRAINING_POOL_SCHEMAS = frozenset({
    SCHEMA_NXLOG_HYBRID,
    SCHEMA_OTRF_FLAT_V2,
    SCHEMA_OTRF_FLAT,
    SCHEMA_WINLOGBEAT_6X,
})

# 統一欄位名 (B1 投影輸出 top-level)
UNIFIED_FIELDS = ('EventID', 'Hostname', 'Channel', 'Timestamp', 'ProcessGuid')


# --------------------------------------------------------------------------- #
# classify_schema — 字面複製 mordor_schema_survey.classify_schema 規則順序
# --------------------------------------------------------------------------- #
def classify_schema(event: Dict[str, Any]) -> str:
    """依事件 top-level keys 分類 4 種訓練端 schema。

    規則來源: tools/mordor_schema_survey.py classify_schema(top_keys) 字面複製
    (Step 1.3.6 凍結), 規則順序保持一致以避免分類漂移。

    Raises:
      ValueError: 事件屬 ECS 7.x (訓練 pool 外, 論文 3 範圍) 或 UNKNOWN schema。
                  fail-fast 風格 — B1 範圍外的事件不該 silent pass。
    """
    if not isinstance(event, dict):
        raise ValueError(
            f'classify_schema expects dict, got {type(event).__name__}'
        )
    top_keys = set(event.keys())

    # 規則 1: ECS 7.x — 訓練 pool 外 (論文 3 Caldera)
    if 'winlog' in top_keys or 'ecs' in top_keys:
        raise ValueError(
            'event matches ECS 7.x schema (winlog/ecs key present); '
            'out of B1 training-pool scope (paper 3 Caldera range). '
            f'top_keys sample: {sorted(top_keys)[:8]}'
        )

    # 規則 2: winlogbeat 6.x preECS
    if '@metadata' in top_keys and 'event_id' in top_keys and 'event_data' in top_keys:
        return SCHEMA_WINLOGBEAT_6X

    # 規則 3: NXLog hybrid
    if '@version' in top_keys and 'EventReceivedTime' in top_keys:
        return SCHEMA_NXLOG_HYBRID

    # 規則 4: OTRF flat (無 @timestamp)
    if 'EventID' in top_keys and '@timestamp' not in top_keys:
        return SCHEMA_OTRF_FLAT

    # 規則 5: OTRF flat v2 (有 @timestamp 但無 @metadata/@version/winlog/ecs)
    if ('@timestamp' in top_keys
            and 'EventID' in top_keys
            and '@metadata' not in top_keys
            and '@version' not in top_keys
            and 'winlog' not in top_keys
            and 'ecs' not in top_keys):
        return SCHEMA_OTRF_FLAT_V2

    # 規則 6: UNKNOWN — 訓練 pool 外, fail-fast
    raise ValueError(
        'event matches none of the 4 training-pool schemas '
        f'(nxlog_hybrid / otrf_flat_v2 / otrf_flat / winlogbeat_6x). '
        f'top_keys sample: {sorted(top_keys)[:8]}'
    )


# --------------------------------------------------------------------------- #
# project_to_unified_schema — 5 關鍵欄位命名統一 (淺層投影)
# --------------------------------------------------------------------------- #
def _get_nested(event: Dict[str, Any], dotted_path: str) -> Optional[Any]:
    """以 dot-notation 取 nested value, 任一層缺/非 dict 即回 None。"""
    cur: Any = event
    for seg in dotted_path.split('.'):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(seg)
        if cur is None:
            return None
    return cur


def project_to_unified_schema(event: Dict[str, Any], schema_name: str) -> Dict[str, Any]:
    """對 5 個關鍵欄位做命名統一, 返回新 dict (不 mutate input)。

    輸出 dict 結構:
      {
        'EventID':     int | None,
        'Hostname':    str | None,
        'Channel':     str | None,
        'Timestamp':   str | None,
        'ProcessGuid': str | None,
        'schema':      str,   # = schema_name 參數
        'raw':         dict,  # 原 event reference (不複製, 下游 B2 / builder 可繼續取深層欄位)
      }

    源欄位選擇 (依 Step 1.3.22 子任務 1 揭露):
      nxlog_hybrid:    EventID / Hostname / Channel / @timestamp / ProcessGuid
      otrf_flat_v2:    EventID / Hostname / Channel / TimeCreated / None
      otrf_flat:       EventID / Hostname / Channel / TimeCreated / None
      winlogbeat_6x:   event_id / host.name (fb beat.hostname) / log_name / @timestamp / None

    ProcessGuid 在 3 種 schema 為 None — 對齊論文 1 builder 寬鬆風格 (.get() 取值)。
    若 winlogbeat 6.x 的 Sysmon 事件需要 ProcessGuid, 由 B2 normalizer 從
    event_data.ProcessGuid 提取, 不在 B1 範圍。

    Raises:
      ValueError: schema_name 不在 TRAINING_POOL_SCHEMAS 內。
    """
    if schema_name not in TRAINING_POOL_SCHEMAS:
        raise ValueError(
            f'schema_name {schema_name!r} not in training pool '
            f'{sorted(TRAINING_POOL_SCHEMAS)}'
        )
    if not isinstance(event, dict):
        raise ValueError(
            f'project_to_unified_schema expects dict event, '
            f'got {type(event).__name__}'
        )

    if schema_name == SCHEMA_NXLOG_HYBRID:
        return {
            'EventID':     event.get('EventID'),
            'Hostname':    event.get('Hostname'),
            'Channel':     event.get('Channel'),
            'Timestamp':   event.get('@timestamp'),
            'ProcessGuid': event.get('ProcessGuid'),
            'schema':      schema_name,
            'raw':         event,
        }

    if schema_name == SCHEMA_OTRF_FLAT_V2:
        return {
            'EventID':     event.get('EventID'),
            'Hostname':    event.get('Hostname'),
            'Channel':     event.get('Channel'),
            'Timestamp':   event.get('TimeCreated'),
            'ProcessGuid': None,
            'schema':      schema_name,
            'raw':         event,
        }

    if schema_name == SCHEMA_OTRF_FLAT:
        return {
            'EventID':     event.get('EventID'),
            'Hostname':    event.get('Hostname'),
            'Channel':     event.get('Channel'),
            'Timestamp':   event.get('TimeCreated'),
            'ProcessGuid': None,
            'schema':      schema_name,
            'raw':         event,
        }

    # SCHEMA_WINLOGBEAT_6X
    # Hostname: host.name 優先, fallback beat.hostname (Step 1.3.22 揭露兩者皆有)
    hostname = _get_nested(event, 'host.name') or _get_nested(event, 'beat.hostname')
    return {
        'EventID':     event.get('event_id'),
        'Hostname':    hostname,
        'Channel':     event.get('log_name'),
        'Timestamp':   event.get('@timestamp'),
        'ProcessGuid': None,
        'schema':      schema_name,
        'raw':         event,
    }


# --------------------------------------------------------------------------- #
# dispatch — classify + project 一次完成
# --------------------------------------------------------------------------- #
def dispatch(event: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """一次完成 classify + project, 返回 (schema_name, unified_dict)。"""
    schema_name = classify_schema(event)
    unified = project_to_unified_schema(event, schema_name)
    return schema_name, unified

# Copied unchanged from the first-stage repository, src/training/metrics.py at commit a586de4.
# Do not edit here; see retrain/README.md.
# -*- coding: utf-8 -*-
"""訓練 / 評估指標（Phase 2.5 子任務 Q）。

提供：
  * top_k_accuracy：Top-K Accuracy（K=3, 5）
  * compute_metrics：一次算出 accuracy / Macro-F1 / Weighted-F1 /
                     per-class F1 / Top-K accuracy / present/absent classes
  * torch_to_numpy：把含 grad 的 tensor 安全轉 numpy

設計重點（與 Phase 1.3 推導的訓練約束對齊）：
  * `labels=range(num_classes)` 與 `zero_division=0` 一起用，
    確保 27 類都被計入 macro，缺類 F1=0 而非 raise warning。
  * `present_classes` / `absent_classes` 明確揭露單源檔技術造成的 fold 缺類，
    給 Phase 3 報表與論文 Limitations 直接用。
"""
from __future__ import annotations

from typing import Dict, List, Optional, Union

import numpy as np
import torch
from sklearn.metrics import accuracy_score, f1_score


# label key 型別：未提供 id2label 時為 int，提供時為 str (technique_id)
LabelKey = Union[int, str]


def top_k_accuracy(logits: np.ndarray,
                   labels: np.ndarray,
                   k: int) -> float:
    """計算 Top-K Accuracy。

    Args:
        logits: (N, num_classes) numpy array
        labels: (N,) numpy array of int labels
        k     : top-k 數量

    Returns:
        accuracy: float in [0, 1]，「label 出現在 top-k 預測」的比例
    """
    # argsort 升冪排序，取最後 k 個 = top-k 預測 id
    top_k_preds = np.argsort(logits, axis=-1)[:, -k:]
    # 對每個 sample，檢查其 label 是否落在它的 top-k 集合中
    correct = np.array(
        [labels[i] in top_k_preds[i] for i in range(len(labels))]
    )
    return float(correct.mean())


def compute_metrics(logits: np.ndarray,
                    labels: np.ndarray,
                    num_classes: int = 27,
                    id2label: Optional[Dict[int, str]] = None) -> Dict[str, object]:
    """計算所有 metrics。

    Args:
        logits     : (N, num_classes) numpy array
        labels     : (N,) numpy array of int labels
        num_classes: 類別總數（預設 27，對齊 Phase 1.3 統計）
        id2label   : 可選 int → str（technique_id）反向 mapping，
                     提供時 per_class_f1 的 key 會用 technique_id 字串

    Returns:
        dict 含：
          'accuracy'        : 總體 accuracy
          'macro_f1'        : Macro-averaged F1（**主要指標**）
          'weighted_f1'     : Weighted F1（參考用）
          'per_class_f1'    : {label_key: f1}，長度 == num_classes
          'top_3_accuracy'  : Top-3 accuracy
          'top_5_accuracy'  : Top-5 accuracy
          'present_classes' : test set 中實際出現的 class id 列表（升冪）
          'absent_classes'  : test set 中沒有出現的 class id 列表（升冪）

    所有 numeric 都用 float 包裝，確保 JSON serializable。
    """
    preds = np.argmax(logits, axis=-1)
    label_range = list(range(num_classes))

    # Macro-F1：缺類 f1=0（zero_division=0）；強制涵蓋 27 類（labels=label_range）
    macro_f1 = f1_score(
        labels, preds,
        labels=label_range,
        average='macro',
        zero_division=0,
    )
    weighted_f1 = f1_score(
        labels, preds,
        labels=label_range,
        average='weighted',
        zero_division=0,
    )
    per_class_f1_arr = f1_score(
        labels, preds,
        labels=label_range,
        average=None,
        zero_division=0,
    )

    # 包裝 per-class：若有 id2label 用字串 key，否則用 int key
    per_class_f1: Dict[LabelKey, float]
    if id2label is not None:
        per_class_f1 = {
            id2label[i]: float(per_class_f1_arr[i]) for i in label_range
        }
    else:
        per_class_f1 = {i: float(per_class_f1_arr[i]) for i in label_range}

    accuracy = accuracy_score(labels, preds)
    top_3 = top_k_accuracy(logits, labels, k=3)
    top_5 = top_k_accuracy(logits, labels, k=5)

    present_classes = sorted(np.unique(labels).tolist())
    absent_classes = [c for c in label_range if c not in present_classes]

    return {
        'accuracy': float(accuracy),
        'macro_f1': float(macro_f1),
        'weighted_f1': float(weighted_f1),
        'per_class_f1': per_class_f1,
        'top_3_accuracy': float(top_3),
        'top_5_accuracy': float(top_5),
        'present_classes': present_classes,
        'absent_classes': absent_classes,
    }


def torch_to_numpy(tensor: torch.Tensor) -> np.ndarray:
    """把 PyTorch tensor 安全轉 numpy（detach grad、搬到 CPU）。"""
    return tensor.detach().cpu().numpy()

# Copied unchanged from the first-stage repository, src/training/splitter.py at commit a586de4.
# Do not edit here; see retrain/README.md.
# -*- coding: utf-8 -*-
"""Stratified Group K-Fold splitter（Phase 2.5 子任務 R）。

提供：
  * make_splitter           ：建立 sklearn StratifiedGroupKFold
  * get_fold_indices        ：產生 K 個 (train_idx, test_idx)
  * analyze_fold_distribution：揭露每個 fold 的類別分布與缺類情況

設計依據：
  Phase 1.3 推導出「以 source_file 為 group key」+「Stratified（盡量均衡類別）」
  以同時避免 train/test leakage 與 fold 缺類問題。
  9 個單源檔 technique 在 5-fold 下必有 4 個 fold 缺類，本模組透過 absent_summary
  清楚揭露，方便 Phase 3 報表與論文 Limitations。
"""
from __future__ import annotations

from collections import Counter
from typing import Dict, List, Optional, Tuple

import numpy as np
from sklearn.model_selection import StratifiedGroupKFold


# --------------------------------------------------------------------------- #
# Splitter 與 fold indices
# --------------------------------------------------------------------------- #
def make_splitter(n_splits: int = 5,
                  random_state: int = 42) -> StratifiedGroupKFold:
    """建立 Stratified GroupKFold splitter（sklearn 1.4+）。

    保證：
      1. 同一 group（source_file）的所有樣本只出現在同一個 fold（避免 leakage）
      2. 在 group 約束下，盡量讓各 fold 的類別分布平衡
    """
    return StratifiedGroupKFold(
        n_splits=n_splits,
        shuffle=True,
        random_state=random_state,
    )


def get_fold_indices(labels: np.ndarray,
                     groups: np.ndarray,
                     n_splits: int = 5,
                     random_state: int = 42) -> List[Tuple[np.ndarray, np.ndarray]]:
    """產生 K folds 的 (train_idx, test_idx) 序列。

    Args:
        labels      : (N,) int array — technique id
        groups      : (N,) array — 每個 sample 的 group key（通常是 source_file）
        n_splits    : fold 數
        random_state: 隨機種子（可重現）

    Returns:
        List 長度 = n_splits，每元素 (train_idx, test_idx)。
    """
    splitter = make_splitter(n_splits, random_state)
    # sklearn 不真的用 X，但需要一個跟 labels 同長度的 array
    X_dummy = np.zeros(len(labels))
    return list(splitter.split(X_dummy, labels, groups))


# --------------------------------------------------------------------------- #
# 分布分析（揭露 fold 缺類）
# --------------------------------------------------------------------------- #
def analyze_fold_distribution(labels: np.ndarray,
                              groups: np.ndarray,
                              fold_indices: List[Tuple[np.ndarray, np.ndarray]],
                              num_classes: int = 27,
                              id2label: Optional[Dict[int, str]] = None) -> Dict[str, object]:
    """分析每個 fold 的類別分布；揭露單源檔技術造成的 test fold 缺類。

    Args:
        labels      : (N,) int labels
        groups      : (N,) group keys
        fold_indices: get_fold_indices() 結果
        num_classes : 類別總數
        id2label    : 可選 int → str（technique_id），用來把缺類列表變人類可讀

    Returns:
        dict：
          n_splits        : fold 數
          total_samples   : 總樣本數
          total_groups    : 唯一 group 數
          fold_stats      : list of dict（每 fold 一筆）
            fold_idx                  : fold 編號 (0-based)
            train_size / test_size    : 樣本數
            train_groups / test_groups: 唯一 group 數
            train_classes_present     : train 出現的 class 數量
            test_classes_present      : test 出現的 class 數量
            test_classes_absent       : test 缺類的 class id 列表（升冪）
            test_classes_absent_names : 對應 technique 名稱（無 id2label 則 []）
            test_class_distribution   : {class_id: count} test 內樣本數分布
          absent_summary  : {class_id: 在多少 fold 中缺類} 跨 fold 統計

    所有 numeric 都是 Python 原生 int / float，方便 JSON 序列化。
    """
    n_splits = len(fold_indices)
    total_samples = int(len(labels))
    total_groups = int(len(np.unique(groups)))

    fold_stats: List[Dict[str, object]] = []
    absent_counter: Counter = Counter()

    for fold_idx, (train_idx, test_idx) in enumerate(fold_indices):
        train_labels = labels[train_idx]
        test_labels = labels[test_idx]
        train_groups_set = set(groups[train_idx].tolist())
        test_groups_set = set(groups[test_idx].tolist())

        train_classes_present = set(int(x) for x in train_labels.tolist())
        test_classes_present = set(int(x) for x in test_labels.tolist())
        test_classes_absent = sorted(
            c for c in range(num_classes) if c not in test_classes_present
        )

        test_class_distribution = {
            int(k): int(v) for k, v in Counter(test_labels.tolist()).items()
        }

        for c in test_classes_absent:
            absent_counter[c] += 1

        stat: Dict[str, object] = {
            'fold_idx': int(fold_idx),
            'train_size': int(len(train_idx)),
            'test_size': int(len(test_idx)),
            'train_groups': int(len(train_groups_set)),
            'test_groups': int(len(test_groups_set)),
            'train_classes_present': int(len(train_classes_present)),
            'test_classes_present': int(len(test_classes_present)),
            'test_classes_absent': test_classes_absent,
            'test_classes_absent_names': (
                [id2label[c] for c in test_classes_absent if c in id2label]
                if id2label is not None else []
            ),
            'test_class_distribution': test_class_distribution,
        }
        fold_stats.append(stat)

    absent_summary = {int(k): int(v) for k, v in absent_counter.items()}

    return {
        'n_splits': int(n_splits),
        'total_samples': total_samples,
        'total_groups': total_groups,
        'fold_stats': fold_stats,
        'absent_summary': absent_summary,
    }

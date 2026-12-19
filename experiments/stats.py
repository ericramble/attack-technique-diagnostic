"""Fold-level intervals and tests with the Nadeau-Bengio correction, and Holm's method
(docs/diagnostic_study_plan.md section 7, item 25).

For k fold-level values x (one model's metric, or paired differences), the corrected
variance of the mean is (1/k + n_test/n_train) * s^2 instead of s^2 / k, where
n_test/n_train is the mean over folds of the test-to-training size ratio; t with k - 1
degrees of freedom (Nadeau & Bengio, Machine Learning 2003; Bouckaert & Frank, PAKDD 2004).
"""
from __future__ import annotations

import numpy as np
from scipy import stats


def nb(x, ratio: float) -> dict:
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    k = len(x)
    if k < 2:
        return {"n": k, "mean": float(x.mean()) if k else float("nan"), "ci95": [float("nan")] * 2, "p": float("nan")}
    se = np.sqrt((1 / k + ratio) * x.var(ddof=1))
    q = stats.t.ppf(0.975, k - 1)
    tval = x.mean() / se if se > 0 else (np.inf if x.mean() else 0.0)
    return {"n": k, "mean": float(x.mean()), "ci95": [float(x.mean() - q * se), float(x.mean() + q * se)],
            "p": float(2 * stats.t.sf(abs(tval), k - 1)), "ratio": float(ratio)}


def holm(pvals) -> list:
    """Holm step-down adjusted p-values (same order as the input)."""
    p = np.asarray(pvals, dtype=float)
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p[i]))
        adj[i] = running
    return adj.tolist()

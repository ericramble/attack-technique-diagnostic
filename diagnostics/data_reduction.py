"""Analysis B of docs/diagnostic_study_plan.md section 7, item 20: controlled reduction
of same-technique training files.

    <python with sklearn 1.6> -m diagnostics.data_reduction --data-root build/retrain_data_x

For every (strategy, test fold k, technique t) whose training folds hold >= 2 files of t:
keep one of t's training files (each in turn), drop every sequence of t's other training
files, retrain, and compare t's recall on the attack sequences of the test fold with the
unreduced model. Template features, 12 classes, deduplicated data; logreg and rf (seed 0);
labels orig (primary) and refined_drop (secondary).
Output: results/diagnostics/data_reduction.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy import stats

from experiments.data import load_cell
from experiments.evaluate import attack_ids
from experiments.models import fit_predict_sklearn

ROOT = Path(__file__).resolve().parents[1]


def recall(pred, true, mask, t):
    k = mask & (true == t)
    return float((pred[k] == t).mean()) if k.any() else float("nan")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()
    pairs = []
    for labels in ("orig", "refined_drop"):
        for s in "ab":
            cell = load_cell("template", labels, "12", s, a.data_root, dedup=True)
            att = attack_ids(s)
            files, y = np.array(cell.files), np.array(cell.labels)
            is_att = np.array([i in att for i in cell.seq_ids])
            for k in range(5):
                tr, te = cell.train_test(k)
                for model in ("logreg", "rf"):
                    full = np.array(fit_predict_sklearn(model, 0, [cell.tokens[i] for i in tr], y[tr],
                                                        [cell.tokens[i] for i in te], cell.label_space)[0])
                    for t in sorted(set(y[te]) & set(cell.evaluable)):
                        tfiles = sorted({files[i] for i in tr if y[i] == t})
                        if len(tfiles) < 2:
                            continue
                        r_full = recall(full, y[te], is_att[te], t)
                        if r_full != r_full:
                            continue                     # no attack sequence of t in this test fold
                        reduced = []
                        for keep in tfiles:
                            sub = np.array([i for i in tr if not (y[i] == t and files[i] != keep)])
                            pred = np.array(fit_predict_sklearn(model, 0, [cell.tokens[i] for i in sub], y[sub],
                                                                [cell.tokens[i] for i in te], cell.label_space)[0])
                            reduced.append(recall(pred, y[te], is_att[te], t))
                        pairs.append({"labels": labels, "strategy": s, "fold": k, "technique": t, "model": model,
                                      "n_train_files": len(tfiles), "recall_full": r_full,
                                      "recall_reduced": float(np.mean(reduced)), "diff": r_full - float(np.mean(reduced))})
                        print(pairs[-1], flush=True)
    summary = {}
    for labels in ("orig", "refined_drop"):
        for model in ("logreg", "rf"):
            d = np.array([p["diff"] for p in pairs if p["labels"] == labels and p["model"] == model])
            n = len(d)
            h = stats.t.ppf(0.975, n - 1) * d.std(ddof=1) / np.sqrt(n) if n > 1 else float("nan")
            pos, neg = int((d > 0).sum()), int((d < 0).sum())
            summary[f"{labels}|{model}"] = {
                "n_pairs": n, "mean_diff": float(d.mean()), "ci95": [float(d.mean() - h), float(d.mean() + h)],
                "n_positive": pos, "n_negative": neg, "n_zero": n - pos - neg,
                "sign_test_p": float(stats.binomtest(pos, pos + neg).pvalue) if pos + neg else float("nan"),
                "effect_detected": bool(d.mean() - h > 0)}
    out = {"pairs": pairs, "summary": summary}
    (ROOT / "results" / "diagnostics" / "data_reduction.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()

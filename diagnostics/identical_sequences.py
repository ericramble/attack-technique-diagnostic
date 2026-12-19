"""Share of test sequences with an identical sequence in the training fold
(docs/diagnostic_study_plan.md section 7, item 43; post hoc).

    <python with scikit-learn 1.6> -m diagnostics.identical_sequences --data-root build/retrain_data_x

Deduplicated data, 38 classes, both features and strategies, labels orig and L1
(refined_drop). Two splits: the frozen file-level folds, and the sequence-level random
split of item 28 (StratifiedKFold(5, shuffle=True, random_state=42) on the labels of the
cell). For every test sequence: does the training fold contain a sequence with exactly the
same token sequence (any label), and one with the same tokens and the same label? Reported
overall and, for orig labels, separately for attack sequences (inside the attack process
tree) and background sequences.
Output: results/diagnostics/identical_sequences.json
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

import numpy as np
from sklearn.model_selection import StratifiedKFold

from experiments import config as C
from experiments.data import load_cell
from experiments.evaluate import attack_ids

ROOT = Path(__file__).resolve().parents[1]


def shares(cell, folds, att):
    keys = [tuple(t) for t in cell.tokens]
    res = collections.defaultdict(lambda: [0, 0, 0])      # group -> [n, identical_any, identical_same_label]
    for k in range(C.N_SPLITS):
        tr = np.where(folds != k)[0]
        any_keys = {keys[i] for i in tr}
        lab_keys = {(keys[i], cell.labels[i]) for i in tr}
        for i in np.where(folds == k)[0]:
            groups = ["all", "attack" if cell.seq_ids[i] in att else "background"]
            for g in groups:
                r = res[g]
                r[0] += 1
                r[1] += keys[i] in any_keys
                r[2] += (keys[i], cell.labels[i]) in lab_keys
    return {g: {"n": n, "identical_any": a / n, "identical_same_label": b / n} for g, (n, a, b) in res.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()
    out = []
    for s in "ab":
        att = attack_ids(s)
        for feature in ("template", "eid"):
            for labels in ("orig", "refined_drop"):
                cell = load_cell(feature, labels, "38", s, a.data_root, dedup=True)
                y = np.array(cell.labels)
                rnd = np.empty(len(y), int)
                for k, (_, te) in enumerate(StratifiedKFold(C.N_SPLITS, shuffle=True, random_state=42).split(y, y)):
                    rnd[te] = k
                for split, folds in (("file", np.asarray(cell.folds)), ("random", rnd)):
                    r = shares(cell, folds, att)
                    out.append({"strategy": s, "feature": feature, "labels": labels, "split": split, **r})
                    print(s, feature, labels, split, {g: (v["n"], round(v["identical_any"], 3), round(v["identical_same_label"], 3))
                                                      for g, v in r.items()})
    (ROOT / "results" / "diagnostics" / "identical_sequences.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

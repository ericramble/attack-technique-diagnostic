"""Repeated file-grouped folds for the power analysis (docs/diagnostic_study_plan.md
section 7, item 41).

    <python with scikit-learn 1.6> -m experiments.repeated_folds --data-root build/retrain_data_x

Repetition 0 is the frozen file-level split (tests/fixtures/stage2_file_folds.json).
Repetitions 1-9: StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=r) over the
deduplicated sequences of each strategy, groups = source file, stratified by the original
technique label. Every file gets one fold per repetition. The result is written once and
shared by every later analysis: tests/fixtures/repeated_file_folds.json.
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

import numpy as np
import sklearn
from sklearn.model_selection import StratifiedGroupKFold

from experiments import config as C
from experiments.data import load_cell, load_fold_fixture

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "repeated_file_folds.json"
N_REPEATS = 10


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()
    frozen = load_fold_fixture()
    out = {"source": f"StratifiedGroupKFold(n_splits={C.N_SPLITS}, shuffle=True, random_state=r), scikit-learn {sklearn.__version__}; "
                     "repetition 0 = frozen split", "n_repeats": N_REPEATS, "n_splits": C.N_SPLITS, "strategies": {}}
    for s in "ab":
        cell = load_cell("eid", "orig", "38", s, a.data_root, dedup=True)
        files, y = np.array(cell.files), np.array(cell.labels)
        reps = [{f: frozen["strategies"][s]["file_fold"][f] for f in sorted(set(files))}]
        for r in range(1, N_REPEATS):
            ff = {}
            for k, (_, te) in enumerate(StratifiedGroupKFold(C.N_SPLITS, shuffle=True, random_state=r).split(files, y, files)):
                for f in set(files[te]):
                    ff[f] = k
            reps.append(dict(sorted(ff.items())))
        # coverage: evaluable techniques with no training file in some fold
        label_of = dict(zip(files, y))
        missing = []
        for r, ff in enumerate(reps):
            for k in range(C.N_SPLITS):
                train_labels = {label_of[f] for f, fk in ff.items() if fk != k}
                missing += [{"repeat": r, "fold": k, "technique": t} for t in cell.evaluable if t not in train_labels]
        out["strategies"][s] = {"file_fold": reps, "evaluable_without_training_file": missing,
                                "files_per_fold": [dict(collections.Counter(ff.values())) for ff in reps]}
        print(s, "files", len(reps[0]), "missing evaluable/train:", len(missing))
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

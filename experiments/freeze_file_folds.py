"""Freeze the second-stage fold of every source file, per strategy.

    <python with scikit-learn 1.6.0> -m experiments.freeze_file_folds --data-root <extracted retrain_data.zip>

The split is recomputed through retrain.run.load_strategy, which first verifies the
inputs and fold statistics against tests/fixtures/stage2_fold_split_truth.json.
The result, tests/fixtures/stage2_file_folds.json, lets every experiment variant
(new features, refined labels, 12 classes) reuse exactly the same file-level folds
without depending on the scikit-learn version. It also records the 12 multi-source
("evaluable") techniques.
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

from retrain.run import load_strategy

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "stage2_file_folds.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()
    result = {"source": "retrain.run.load_strategy (verified against stage2_fold_split_truth.json), scikit-learn 1.6.0",
              "n_splits": 5, "strategies": {}}
    evaluable_sets = []
    for strategy in ("a", "b"):
        data = load_strategy(strategy, a.data_root)
        seqs = data["dataset"].sequences
        file_fold, file_label = {}, {}
        for fold, (_, test_idx) in enumerate(data["folds"]):
            for i in test_idx:
                f = seqs[i]["source_file"]
                if file_fold.setdefault(f, fold) != fold:
                    raise SystemExit(f"file {f} appears in two test folds")
                file_label[f] = seqs[i]["label_technique_id"]
        files_per_tid = collections.defaultdict(set)
        for f, t in file_label.items():
            files_per_tid[t].add(f)
        evaluable = sorted(t for t, fs in files_per_tid.items() if len(fs) >= 2)
        evaluable_sets.append(evaluable)
        result["strategies"][strategy] = {
            "file_fold": dict(sorted(file_fold.items())),
            "file_label": dict(sorted(file_label.items())),
            "n_sequences_per_fold": [int(len(t)) for _, t in data["folds"]],
        }
        print(f"strategy {strategy}: {len(file_fold)} files, {len(files_per_tid)} techniques, "
              f"{len(evaluable)} evaluable, sequences per fold {result['strategies'][strategy]['n_sequences_per_fold']}")
    if evaluable_sets[0] != evaluable_sets[1]:
        raise SystemExit("the evaluable techniques differ between strategies")
    result["evaluable_techniques"] = evaluable_sets[0]
    OUT.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("written", OUT)


if __name__ == "__main__":
    main()

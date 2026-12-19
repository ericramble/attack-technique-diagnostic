"""Build the 61-file fold-split fixture from the ORIGINAL training fold logs.

The fold JSON files written by the original run record each fold's distribution.
Freezing them lets the retraining prove that it uses exactly the same splits.
MD5 digests of the input files are recorded as they are on this machine.

    python -m retrain.make_fold_fixture
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "results" / "phase_4_paper2_c3"
DATA = ROOT / "data" / "processed"
OUT = ROOT / "tests" / "fixtures" / "stage2_fold_split_truth.json"
INPUTS = [
    "labels/label_mapping.json",
    "strategy_a/sequences.pkl", "strategy_a/vocab.json",
    "strategy_b/sequences.pkl", "strategy_b/vocab.json",
]


def md5(path: Path) -> str:
    """Digest of a file; JSON line endings are normalized (CRLF on Windows, LF elsewhere)."""
    data = path.read_bytes()
    if path.suffix == ".json":
        data = data.replace(bytes([13, 10]), bytes([10]))
    return hashlib.md5(data).hexdigest()


def folds_of(scenario: str) -> list:
    return [
        json.loads((LOGS / scenario / f"fold_{k}.json").read_text(encoding="utf-8"))["fold_distribution"]
        for k in range(5)
    ]


def main() -> None:
    strategies = {}
    for strategy, prefix in (("a", "A"), ("b", "B")):
        bilstm, transformer = folds_of(f"{prefix}_BiLSTM"), folds_of(f"{prefix}_Transformer")
        if bilstm != transformer:
            raise SystemExit(f"strategy {strategy}: the two original runs disagree on fold splits")
        strategies[strategy] = bilstm
    payload = {
        "source": "fold_distribution of results/phase_4_paper2_c3/{A,B}_BiLSTM (original run, "
                  "2026-05-16), identical to the Transformer runs",
        "sklearn_version": "1.6.0",
        "n_splits": 5,
        "random_state": 42,
        "input_md5": {rel: md5(DATA / rel) for rel in INPUTS},
        "strategies": strategies,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

"""Guards for the retraining protocol (docs/retraining_plan.md)."""
from __future__ import annotations

import inspect
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"

pytest.importorskip("torch")
pytest.importorskip("sklearn")

from retrain import protocol as P  # noqa: E402
from retrain import run, train_core  # noqa: E402


def test_protocol_values_are_frozen():
    assert P.EPOCHS == 80
    assert P.SNAPSHOT_EPOCHS == (10, 20, 40, 80)
    assert P.SEEDS == (42, 43, 44)
    assert P.SPLIT_SEED == 42
    assert [(s["name"], s["lr"]) for s in P.SCENARIOS] == [
        ("A_BiLSTM", 1e-3), ("A_Transformer", 1e-4), ("B_BiLSTM", 3e-4),
        ("B_Transformer", 1e-4), ("A_Mamba", 1e-3), ("B_Mamba", 1e-3),
    ]


def test_training_function_cannot_receive_held_out_data():
    params = set(inspect.signature(train_core.train_fold).parameters)
    assert not {p for p in params if any(w in p.lower() for w in ("test", "val", "eval", "patience"))}
    source = inspect.getsource(train_core)
    assert "metrics" not in source.split('"""', 2)[2]


def test_runner_never_reads_held_out_indices():
    assert '["folds"][fold][0]' in inspect.getsource(run.main)
    assert '["folds"][fold][1]' not in inspect.getsource(run.main)
    assert "compute_metrics" not in inspect.getsource(run)


@pytest.mark.skipif(not (DATA / "strategy_a" / "sequences.pkl").exists(), reason="local data not present")
@pytest.mark.parametrize("strategy,total", [("a", 2055), ("b", 3201)])
def test_stage2_fold_splits_match_original_run(strategy, total):
    truth = json.loads(run.FIXTURE.read_text(encoding="utf-8"))
    assert all(f["train_size"] + f["test_size"] == total for f in truth["strategies"][strategy])
    data = run.load_strategy(strategy, DATA)  # raises SystemExit on any mismatch
    held_out = sorted(i for _, test in data["folds"] for i in test.tolist())
    assert held_out == list(range(total))

"""Checks of the experiment framework (experiments/).

    python -m pytest tests/test_experiments.py -q

Needs the extracted retrain data (build/retrain_data_x or $RETRAIN_DATA) and, for the
metric-parity test, the retraining predictions (build/retrain_results_x/preds);
tests that need missing inputs are skipped.
"""
import glob
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from experiments import config as C
from experiments.data import build_vocab, encode, load_cell, load_fold_fixture
from experiments.evaluate import run_metrics

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("RETRAIN_DATA", ROOT / "build" / "retrain_data_x"))
PREDS = ROOT / "build" / "retrain_results_x" / "preds"
need_data = pytest.mark.skipif(not (DATA / "strategy_a" / "sequences.pkl").exists(), reason="retrain data not extracted")


@need_data
@pytest.mark.parametrize("strategy", ["a", "b"])
def test_folds_match_frozen_split(strategy):
    cell = load_cell("eid", "orig", "38", strategy, DATA)
    expected = load_fold_fixture()["strategies"][strategy]["n_sequences_per_fold"]
    assert [int((cell.folds == k).sum()) for k in range(5)] == expected
    # every source file sits in exactly one fold
    by_file = pd.Series(cell.folds).groupby(pd.Series(cell.files)).nunique()
    assert (by_file == 1).all()


@need_data
@pytest.mark.parametrize("strategy", ["a", "b"])
def test_twelve_classes_only_remove_sequences(strategy):
    full = load_cell("eid", "orig", "38", strategy, DATA)
    sub = load_cell("eid", "orig", "12", strategy, DATA)
    assert set(sub.labels) == set(sub.evaluable) and len(sub.label_space) == 12
    fold_of = dict(zip(full.seq_ids, full.folds))
    assert all(fold_of[s] == f for s, f in zip(sub.seq_ids, sub.folds))
    assert len(sub.seq_ids) == sum(l in sub.evaluable for l in full.labels)


def test_vocab_uses_training_tokens_only():
    vocab = build_vocab([["x", "x", "y"], ["x", "z", "z"]], min_count=2)
    assert set(vocab) == {C.PAD, C.UNK, "x", "z"}          # y occurs once -> <UNK>
    ids, length = encode(["x", "q", "z"], vocab, max_len=6)  # q never seen in training -> <UNK>
    assert ids == [vocab["x"], 1, vocab["z"], 0, 0, 0] and length == 3


def test_encode_matches_vendored_truncation():
    from retrain.vendored.dataset import _pad_to_max, _truncate_pre_post
    vocab = {C.PAD: 0, C.UNK: 1, **{f"t{i}": i + 2 for i in range(400)}}
    toks = [f"t{i}" for i in range(300)]
    ids, length = encode(toks, vocab)
    ref = _truncate_pre_post([vocab[t] for t in toks], 256)
    assert ids == _pad_to_max(ref, 256) and length == len(ref)


@pytest.mark.skipif(not PREDS.exists(), reason="retraining predictions not extracted")
def test_metrics_equal_published_analysis():
    """macro_f1_ev12 and top1 must equal retrain/analyze.py on the published runs."""
    per_run = pd.read_csv(ROOT / "results" / "retrain_stage2" / "epoch80_per_run.csv")
    evaluable = load_fold_fixture()["evaluable_techniques"]
    checked = 0
    for seed_pos, seed in enumerate((42, 43, 44)):
        for f in sorted(glob.glob(str(PREDS / f"seed{seed}" / "epoch80" / "preds_*_same.parquet")))[::7]:
            p = pd.read_parquet(f)
            frames = [pd.read_parquet(g, columns=["true_tid", "true_label_id"])
                      for g in glob.glob(str(Path(f).parent / f"preds_{p.scenario.iloc[0]}_fold*_same.parquet"))]
            ids = pd.concat(frames).drop_duplicates().sort_values("true_label_id")
            label_space = ids["true_tid"].tolist()
            df = pd.DataFrame({"true": p.true_tid, "pred": p.pred_tid, "top5": p.top5_tids})
            m = run_metrics(df, label_space, evaluable)
            ref = per_run[(per_run.scenario == p.scenario.iloc[0]) & (per_run.seed_pos == seed_pos)
                          & (per_run.fold == int(p.fold.iloc[0]))].iloc[0]
            assert m["macro_f1_ev12"] == pytest.approx(ref.macro_evaluable, abs=1e-12)
            assert m["top1"] == pytest.approx(ref.accuracy, abs=1e-12)
            assert m["top3"] == pytest.approx(ref.top3, abs=1e-12)
            checked += 1
    assert checked >= 6


@pytest.mark.parametrize("strategy", ["a", "b"])
def test_dedup_removes_only_the_two_copies(strategy):
    from experiments import config as C
    full = load_cell("eid", "orig", "38", strategy, DATA)
    ded = load_cell("eid", "orig", "38", strategy, DATA, dedup=True)
    assert set(full.files) - set(ded.files) == set(C.DUPLICATE_COPIES)
    assert len(full.files) - len(ded.files) == sum(f in C.DUPLICATE_COPIES for f in full.files)


def test_parent_mapping_and_evaluable_parents():
    import collections
    from experiments import config as C
    fx = json.loads((ROOT / "tests" / "fixtures" / "stage2_file_folds.json").read_text())
    for s in "ab":
        fl = {f: t for f, t in fx["strategies"][s]["file_label"].items() if f not in C.DUPLICATE_COPIES}
        assert len(set(fl.values())) == 38
        n = collections.Counter(C.parent(t) for t in fl.values())
        assert len(n) == 27
        assert tuple(sorted(p for p, v in n.items() if v >= 2)) == C.EVALUABLE_PARENTS
    assert C.parent(C.BACKGROUND) == C.BACKGROUND


def test_nb_and_holm():
    import numpy as np
    from experiments.stats import holm, nb
    x = np.array([0.1, 0.2, 0.15, 0.05, 0.12])
    plain = nb(x, 0.0)
    corrected = nb(x, 0.25)
    w = lambda r: r["ci95"][1] - r["ci95"][0]
    assert abs(w(corrected) / w(plain) - np.sqrt((0.2 + 0.25) / 0.2)) < 1e-9
    assert holm([0.01, 0.04, 0.03]) == [0.03, 0.06, 0.06]

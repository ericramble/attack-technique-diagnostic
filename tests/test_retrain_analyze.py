"""The aggregation code must reproduce the already published numbers from the ORIGINAL predictions."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "results" / "phase_5_crossgran"

pytest.importorskip("sklearn")
pytest.importorskip("pyarrow")
pytest.importorskip("scipy")

from retrain import analyze as A  # noqa: E402

needs_old = pytest.mark.skipif(not (OLD / "preds_A_Mamba_fold4_cross.parquet").exists(),
                               reason="original prediction files not present")

# Table 5-1 of the manuscript: evaluable-12, all-38, Top-3, Top-5 (mean, std)
TABLE_5_1 = {
    "A_BiLSTM": ((0.0673, 0.0489), (0.0213, 0.0154), (0.1282, 0.0813), (0.1689, 0.1096)),
    "A_Transformer": ((0.0411, 0.0145), (0.0130, 0.0046), (0.1035, 0.0732), (0.1439, 0.0966)),
    "A_Mamba": ((0.0692, 0.0473), (0.0219, 0.0149), (0.1073, 0.0636), (0.1388, 0.0787)),
    "B_BiLSTM": ((0.0605, 0.0360), (0.0191, 0.0114), (0.1200, 0.1042), (0.1567, 0.1222)),
    "B_Transformer": ((0.0403, 0.0228), (0.0127, 0.0072), (0.0952, 0.0234), (0.1357, 0.0269)),
    "B_Mamba": ((0.0627, 0.0433), (0.0198, 0.0137), (0.1043, 0.0810), (0.1435, 0.0876)),
}


@pytest.fixture(scope="module")
def old_result():
    return A.analyze([OLD], A.CG.load_step_order())


def read(name):
    return json.loads((OLD / name).read_text(encoding="utf-8"))


@needs_old
def test_reproduces_published_aggregate_table(old_result):
    for scenario, expected in TABLE_5_1.items():
        got = old_result["aggregate"][scenario]
        for key, (mean, std) in zip(("macro_evaluable", "macro38", "top3", "top5"), expected):
            assert got[key] == pytest.approx([mean, std], abs=5.1e-5), (scenario, key)


@needs_old
def test_reproduces_gap_and_architecture_statistics(old_result):
    published = read("metrics_summary.json")
    for scenario, row in published["rq5_tactic_main"].items():
        got = old_result["gap"][scenario]
        for key in ("delta_mean", "delta_std", "p_ttest", "p_wilcoxon", "sens7_delta_mean"):
            assert got[key] == pytest.approx(row[key], abs=1e-9), (scenario, key)
        assert got["ci95"] == pytest.approx(row["ci95"], abs=1e-9)
        assert got["verdict"] == "gap detected"
    arch = read("arch_comparison.json")
    for side in ("cross", "same"):
        for label, row in arch[side].items():
            got = old_result["architecture"][side][label]
            assert got["mean_diff"] == pytest.approx(row["mean_diff"], abs=1e-9), (side, label)
            assert got["p_ttest"] == pytest.approx(row["p_ttest"], abs=1e-9)


@needs_old
def test_reproduces_technique_and_chain_tables(old_result):
    published = read("metrics_summary.json")
    for scenario, row in published["rq5_technique_descriptive"].items():
        for tid, cell in row["per_tid"].items():
            got = old_result["technique"][scenario][tid]
            assert (got["n"], got["f1"]) == (cell["n"], pytest.approx(cell["f1_mean"], abs=1e-9))
    for scenario, row in published["rq6_chain_position"].items():
        for segment, cell in row.items():
            got = old_result["chain"][scenario][segment]
            assert (got["n"], got["accuracy"]) == (cell["n"], pytest.approx(cell["tactic_accuracy_mean"], abs=1e-9))


@needs_old
def test_identical_seeds_average_to_the_single_run(old_result):
    tripled = A.analyze([OLD, OLD, OLD], A.CG.load_step_order())
    for scenario in A.SCENARIOS:
        assert tripled["gap"][scenario]["delta_mean"] == pytest.approx(old_result["gap"][scenario]["delta_mean"])
        assert tripled["gap"][scenario]["ci95"] == pytest.approx(old_result["gap"][scenario]["ci95"])


@needs_old
def test_refuses_incomplete_input(tmp_path):
    shutil.copy(OLD / "preds_A_BiLSTM_fold0_same.parquet", tmp_path)
    with pytest.raises(SystemExit):
        A.analyze([tmp_path], A.CG.load_step_order())


def test_verdict_rule():
    assert A.gap_verdict((0.01, 0.05)) == "gap detected"
    assert A.gap_verdict((-0.01, 0.05)) == "no detectable gap"
    assert A.gap_verdict((-0.05, -0.01)).startswith("reversed")

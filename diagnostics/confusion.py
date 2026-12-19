"""Phase 1 (docs/diagnostic_study_plan.md 5.1): test-side confusion matrices of the epoch-80 models.

    python diagnostics/confusion.py [--preds build/retrain_results_x/preds] [--out-dir results/diagnostics/phase1_confusion]

For each scenario it sums the same-granularity test predictions over 5 folds and
3 seeds (each test sequence counted once per seed) and writes:
  <scenario>_counts.csv       38 x 38 counts, rows = true technique, columns = predicted
  <scenario>_row_norm.csv     the same, each row divided by its total (recall view)
  <scenario>.png              heat map of the row-normalized matrix; evaluable techniques
                              first, a line separates them from the 26 single-source ones
and summary.json with, per scenario, the share of predictions into single-source
techniques and the techniques most often predicted (prediction "sinks").
"""
import argparse
import glob
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("--preds", default=str(ROOT / "build" / "retrain_results_x" / "preds"))
ap.add_argument("--out-dir", default=str(ROOT / "results" / "diagnostics" / "phase1_confusion"))
a = ap.parse_args()
out = Path(a.out_dir)
out.mkdir(parents=True, exist_ok=True)

summary = {}
for scenario in ["A_BiLSTM", "A_Transformer", "A_Mamba", "B_BiLSTM", "B_Transformer", "B_Mamba"]:
    frames = [pd.read_parquet(f, columns=["true_tid", "pred_tid", "source_file"])
              for f in glob.glob(str(Path(a.preds) / "seed*" / "epoch80" / f"preds_{scenario}_fold*_same.parquet"))]
    assert len(frames) == 15, (scenario, len(frames))
    df = pd.concat(frames, ignore_index=True)
    n_files = df.groupby("true_tid")["source_file"].nunique()
    evaluable = sorted(n_files[n_files >= 2].index)
    single = sorted(n_files[n_files < 2].index)
    order = evaluable + single
    cm = pd.crosstab(df["true_tid"], df["pred_tid"]).reindex(index=order, columns=order, fill_value=0)
    cm.to_csv(out / f"{scenario}_counts.csv")
    norm = cm.div(cm.sum(axis=1).replace(0, np.nan), axis=0).fillna(0)
    norm.round(4).to_csv(out / f"{scenario}_row_norm.csv")

    sinks = df["pred_tid"].value_counts(normalize=True).head(5)
    summary[scenario] = {
        "n_predictions": int(len(df)),
        "share_predicted_single_source": float(df["pred_tid"].isin(single).mean()),
        "top_predicted": [[t, float(v)] for t, v in sinks.items()],
        "recall_evaluable": {t: float(norm.loc[t, t]) for t in evaluable},
        "n_distinct_predicted": int(df["pred_tid"].nunique()),
    }

    fig, ax = plt.subplots(figsize=(11, 10))
    im = ax.imshow(norm.to_numpy(), cmap="Blues", vmin=0, vmax=1)
    ax.set_xticks(range(len(order)), order, rotation=90, fontsize=6)
    ax.set_yticks(range(len(order)), order, fontsize=6)
    for pos in (len(evaluable) - 0.5,):
        ax.axhline(pos, color="crimson", lw=0.8)
        ax.axvline(pos, color="crimson", lw=0.8)
    ax.set_xlabel("Predicted technique")
    ax.set_ylabel("True technique (first 12: multi-source / evaluable)")
    ax.set_title(f"{scenario}: same-granularity test, epoch 80, 5 folds x 3 seeds (row-normalized)")
    fig.colorbar(im, fraction=0.03)
    fig.tight_layout()
    fig.savefig(out / f"{scenario}.png", dpi=150)
    plt.close(fig)
    print(scenario, round(summary[scenario]["share_predicted_single_source"], 3), summary[scenario]["top_predicted"][:3])

(out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
print("written", out)

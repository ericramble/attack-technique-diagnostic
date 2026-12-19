"""Train and predict one or more cells of the factorial design.

    python -m experiments.run --data-root <extracted retrain_data.zip> \
        --feature eid --labels orig --classes 12 --strategies a,b \
        --models majority,logreg,rf[,BiLSTM,Transformer,Mamba] [--seeds 42,43,44] [--folds 0,1,2,3,4] \
        [--out results/experiments]

Writes, per (cell, strategy, model, seed, fold):
  <out>/<cell>/strategy_<s>/<model>/seed<S>/fold_<k>.parquet   seq_id, source_file, true, pred, top5
  <out>/<cell>/strategy_<s>/<model>/seed<S>/fold_<k>.json      settings, sizes, train loss, runtime (written last)
Existing runs are skipped, so an interrupted job can be restarted. No metric is
computed here (see experiments/evaluate.py). Deterministic models run for the first
seed only. Mamba needs CUDA and mamba_ssm.
"""
from __future__ import annotations

import argparse
import json
import platform
import subprocess
import time
from pathlib import Path

import pandas as pd

from experiments import config as C
from experiments.data import load_cell
from experiments.models import fit_predict_deep, fit_predict_sklearn

ROOT = Path(__file__).resolve().parents[1]


def code_version() -> str:
    stamp = ROOT / "experiments" / "CODE_VERSION"
    if stamp.exists():
        return stamp.read_text(encoding="utf-8").strip()
    try:
        return subprocess.check_output(["git", "-C", str(ROOT), "describe", "--always", "--dirty"], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    ap.add_argument("--feature", required=True, choices=C.FEATURES)
    ap.add_argument("--labels", required=True, choices=C.LABELS)
    ap.add_argument("--classes", required=True, choices=C.CLASSES)
    ap.add_argument("--strategies", default="a,b")
    ap.add_argument("--models", required=True)
    ap.add_argument("--seeds", default=",".join(map(str, C.SEEDS)))
    ap.add_argument("--folds", default="0,1,2,3,4")
    ap.add_argument("--out", default=ROOT / "results" / "experiments", type=Path)
    ap.add_argument("--dedup", action="store_true", help="leave out the duplicate raw-file copies (plan 7.19)")
    a = ap.parse_args()

    import numpy as np
    import sklearn
    environment = {"python": platform.python_version(), "sklearn": sklearn.__version__, "numpy": np.__version__,
                   "code_version": code_version()}
    models = a.models.split(",")
    device = "cpu"
    if any(m in C.DEEP_MODELS for m in models):
        import torch
        device = "cuda" if torch.cuda.is_available() else "cpu"
        environment.update(torch=torch.__version__, device=device,
                           gpu=torch.cuda.get_device_name(0) if device == "cuda" else None)
    print(json.dumps(environment), flush=True)

    for strategy in a.strategies.split(","):
        cell = load_cell(a.feature, a.labels, a.classes, strategy, a.data_root, dedup=a.dedup)
        print(f"cell {cell.name} strategy {strategy}: {cell.meta}", flush=True)
        for model in models:
            if model == "Mamba" and device != "cuda":
                print("skip Mamba: needs CUDA + mamba_ssm", flush=True)
                continue
            seeds = list(map(int, a.seeds.split(",")))
            if model in C.DETERMINISTIC:
                seeds = seeds[:1]
            for seed in seeds:
                for fold in map(int, a.folds.split(",")):
                    base = a.out / cell.name / f"strategy_{strategy}" / model / f"seed{seed}" / f"fold_{fold}"
                    if base.with_suffix(".json").exists():
                        continue
                    tr, te = cell.train_test(fold)
                    start = time.time()
                    args = ([cell.tokens[i] for i in tr], [cell.labels[i] for i in tr],
                            [cell.tokens[i] for i in te], cell.label_space)
                    if model in C.SKLEARN_MODELS:
                        pred, top5, extra = fit_predict_sklearn(model, C.SEEDS.index(seed), *args)
                    else:
                        pred, top5, extra = fit_predict_deep(model, strategy, seed, *args, device=device)
                    base.parent.mkdir(parents=True, exist_ok=True)
                    pd.DataFrame({"seq_id": [cell.seq_ids[i] for i in te], "source_file": [cell.files[i] for i in te],
                                  "true": [cell.labels[i] for i in te], "pred": pred, "top5": top5}
                                 ).to_parquet(base.with_suffix(".parquet"), index=False)
                    base.with_suffix(".json").write_text(json.dumps({
                        "cell": cell.name, "strategy": strategy, "model": model, "seed": seed, "fold": fold,
                        "dedup": a.dedup, "n_train": int(len(tr)), "n_test": int(len(te)), "n_classes": len(cell.label_space),
                        "label_space": cell.label_space, "runtime_s": time.time() - start,
                        "environment": environment, **extra}, indent=1), encoding="utf-8")
                    print(f"{cell.name} {strategy} {model} seed{seed} fold{fold} done "
                          f"({time.time() - start:.0f}s)", flush=True)


if __name__ == "__main__":
    main()

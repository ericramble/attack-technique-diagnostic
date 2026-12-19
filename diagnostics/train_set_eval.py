"""Phase 1 (docs/diagnostic_study_plan.md 5.1): how well do the epoch-80 checkpoints fit their training folds?

    <python with scikit-learn 1.6.0 and torch> -m diagnostics.train_set_eval \
        --data-root <extracted retrain_data.zip> --ckpt-root build/reinference_check_x/out \
        [--scenarios A_BiLSTM,...] [--seeds 42,43,44] [--out-dir results/diagnostics/phase1_train]

The data and fold split are loaded through retrain.run.load_strategy, which refuses
to run unless the inputs and splits match tests/fixtures/stage2_fold_split_truth.json.
Models are evaluated in eval mode (no dropout) on the training indices of each fold.
Per run it writes one JSON with:
  loss_weighted    cross-entropy with the fold's balanced class weights (the training objective)
  loss_unweighted  plain cross-entropy
  top1, top3       accuracy
  macro_f1_present Macro-F1 over the classes present in the training fold
  macro_f1_evaluable12  Macro-F1 averaged over the 12 multi-source techniques
and a parquet of per-sequence true / predicted label ids (for confusion matrices).
Mamba needs CUDA and mamba_ssm (run on Colab); the other models run on CPU.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import f1_score
from torch.utils.data import DataLoader, Subset

from retrain import protocol as P
from retrain.run import build_model, load_strategy
from retrain.train_core import balanced_class_weights
from retrain.vendored.dataset import build_label2id

ROOT = Path(__file__).resolve().parents[1]


@torch.no_grad()
def forward(model, dataset, indices, device, batch_size):
    loader = DataLoader(Subset(dataset, list(map(int, indices))), batch_size=batch_size, shuffle=False, num_workers=0)
    model.eval()
    logits, labels = [], []
    for batch in loader:
        logits.append(model(batch["input_ids"].to(device), batch["length"].to(device)).cpu())
        labels.append(batch["label"])
    return torch.cat(logits), torch.cat(labels)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    ap.add_argument("--ckpt-root", default=ROOT / "build" / "reinference_check_x" / "out", type=Path)
    ap.add_argument("--scenarios", default=",".join(s["name"] for s in P.SCENARIOS))
    ap.add_argument("--seeds", default=",".join(map(str, P.SEEDS)))
    ap.add_argument("--epoch", type=int, default=P.EPOCHS)
    ap.add_argument("--out-dir", default=ROOT / "results" / "diagnostics" / "phase1_train", type=Path)
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    by_name = {s["name"]: s for s in P.SCENARIOS}
    label2id, id2label = build_label2id(args.data_root / "labels" / "label_mapping.json")
    cache: dict = {}
    for name in args.scenarios.split(","):
        scenario = by_name[name]
        if scenario["model"] == "Mamba" and device != "cuda":
            print(f"skip {name}: Mamba needs CUDA + mamba_ssm", flush=True)
            continue
        if scenario["strategy"] not in cache:
            data = load_strategy(scenario["strategy"], args.data_root)
            seqs = data["dataset"].sequences
            files = {}
            for s in seqs:
                files.setdefault(s["label_technique_id"], set()).add(s["source_file"])
            data["evaluable_ids"] = sorted(label2id[t] for t, fs in files.items() if len(fs) >= 2)
            cache[scenario["strategy"]] = data
        data = cache[scenario["strategy"]]
        for seed in map(int, args.seeds.split(",")):
            for fold in range(P.N_SPLITS):
                out_json = args.out_dir / f"seed{seed}" / name / f"fold_{fold}.json"
                if out_json.exists():
                    continue
                start = time.time()
                ckpt = torch.load(args.ckpt_root / f"seed{seed}" / f"epoch{args.epoch:02d}" / name / f"fold_{fold}.pt",
                                  map_location=device, weights_only=False)
                model = build_model(scenario["model"], data["vocab_size"], data["num_classes"])
                model.load_state_dict(ckpt["state_dict"], strict=True)
                model.to(device)
                train_idx = data["folds"][fold][0]
                logits, y = forward(model, data["dataset"], train_idx, device, P.BATCH_SIZE)
                weights = torch.tensor(balanced_class_weights(data["labels"][train_idx], data["num_classes"]))
                pred = logits.argmax(1).numpy()
                top3 = torch.topk(logits, 3, dim=1).indices.numpy()
                yn = y.numpy()
                present = sorted(set(yn.tolist()))
                per_class = f1_score(yn, pred, labels=list(range(data["num_classes"])), average=None, zero_division=0)
                ev_present = [c for c in data["evaluable_ids"] if c in present]
                record = {
                    "scenario": name, "seed": seed, "fold": fold, "epoch": args.epoch, "n_train": int(len(yn)),
                    "n_classes_present": len(present),
                    "loss_weighted": float(torch.nn.functional.cross_entropy(logits, y, weight=weights)),
                    "loss_unweighted": float(torch.nn.functional.cross_entropy(logits, y)),
                    "top1": float((pred == yn).mean()),
                    "top3": float(np.mean([t in row for t, row in zip(yn, top3)])),
                    "macro_f1_present": float(per_class[present].mean()),
                    "macro_f1_evaluable12": float(per_class[ev_present].mean()),
                    "n_evaluable_present": len(ev_present),
                    "device": device, "runtime_s": time.time() - start,
                }
                out_json.parent.mkdir(parents=True, exist_ok=True)
                pd.DataFrame({"true_label_id": yn, "pred_label_id": pred,
                              "source_file": [data["dataset"].sequences[i]["source_file"] for i in train_idx]}
                             ).to_parquet(out_json.with_suffix(".parquet"), index=False)
                out_json.write_text(json.dumps(record, indent=1), encoding="utf-8")
                print(f"{name} seed{seed} fold{fold}: top1 {record['top1']:.3f} macroF1 {record['macro_f1_present']:.3f} "
                      f"loss_w {record['loss_weighted']:.3f} ({record['runtime_s']:.0f}s)", flush=True)


if __name__ == "__main__":
    main()

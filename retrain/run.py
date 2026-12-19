"""Retrain all scenarios under the frozen protocol.

    python -m retrain.run --data-root <dir> --out-dir <new dir>

<data-root> holds labels/label_mapping.json and strategy_{a,b}/{sequences.pkl,vocab.json}.
Output: <out-dir>/seed<S>/epoch<EE>/<scenario>/fold_<k>.pt   (dict with 'state_dict')
        <out-dir>/seed<S>/runs/<scenario>/fold_<k>.json      (written last; marks completion)

Training refuses to start unless the fold splits and input files match
tests/fixtures/stage2_fold_split_truth.json.
"""
from __future__ import annotations

import argparse
import json
import pickle
import platform
import subprocess
import time
from pathlib import Path

import numpy as np
import sklearn
import torch
from torch.utils.data import Subset

from retrain import protocol as P
from retrain.make_fold_fixture import INPUTS, md5
from retrain.train_core import balanced_class_weights, train_fold
from retrain.vendored.dataset import TTPSequenceDataset, build_label2id
from retrain.vendored.splitter import analyze_fold_distribution, get_fold_indices
from retrain.vendored.vocabulary import Vocabulary

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "stage2_fold_split_truth.json"


def build_model(name: str, vocab_size: int, num_classes: int) -> torch.nn.Module:
    if name == "BiLSTM":
        from retrain.vendored.bilstm import BiLSTMClassifier
        return BiLSTMClassifier(vocab_size=vocab_size, num_classes=num_classes)
    if name == "Transformer":
        from retrain.vendored.transformer import TransformerClassifier
        return TransformerClassifier(vocab_size=vocab_size, num_classes=num_classes,
                                     max_seq_length=P.MAX_SEQ_LENGTH)
    if name == "Mamba":
        from retrain.vendored.mamba import MambaClassifier  # needs CUDA + mamba_ssm
        return MambaClassifier(vocab_size=vocab_size, num_classes=num_classes)
    raise ValueError(name)


def load_strategy(strategy: str, data_root: Path) -> dict:
    """Load one strategy and verify its splits against the fixture."""
    truth = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for rel in INPUTS:
        if md5(data_root / rel) != truth["input_md5"][rel]:
            raise SystemExit(f"input differs from the frozen fixture: {rel}")
    label2id, id2label = build_label2id(data_root / "labels" / "label_mapping.json")
    vocab = Vocabulary.load(data_root / f"strategy_{strategy}" / "vocab.json")
    pkl = data_root / f"strategy_{strategy}" / "sequences.pkl"
    with open(pkl, "rb") as handle:
        sequences = pickle.load(handle)
    labels = np.array([label2id[s["label_technique_id"]] for s in sequences])
    groups = np.array([s["source_file"] for s in sequences])
    folds = get_fold_indices(labels, groups, n_splits=P.N_SPLITS, random_state=P.SPLIT_SEED)
    stats = analyze_fold_distribution(labels, groups, folds, num_classes=len(label2id), id2label=id2label)
    if json.loads(json.dumps(stats["fold_stats"])) != truth["strategies"][strategy]:
        raise SystemExit(f"strategy {strategy}: fold splits differ from the original training run")
    dataset = TTPSequenceDataset(sequences_pkl_path=pkl, vocab=vocab, label2id=label2id,
                                 max_seq_length=P.MAX_SEQ_LENGTH,
                                 truncate_strategy=P.TRUNCATE_STRATEGY)
    return {"dataset": dataset, "labels": labels, "folds": folds,
            "vocab_size": len(vocab), "num_classes": len(label2id)}


def code_version() -> str:
    stamp = ROOT / "retrain" / "CODE_VERSION"  # written into the zip bundle
    if stamp.exists():
        return stamp.read_text(encoding="utf-8").strip()
    try:
        return subprocess.check_output(["git", "-C", str(ROOT), "describe", "--always", "--dirty"],
                                       text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown (no git checkout)"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--scenarios", default=",".join(s["name"] for s in P.SCENARIOS))
    ap.add_argument("--seeds", default=",".join(map(str, P.SEEDS)))
    ap.add_argument("--folds", default=",".join(map(str, range(P.N_SPLITS))))
    ap.add_argument("--smoke", action="store_true",
                    help="1 epoch, to check that the code runs; output is not a result")
    args = ap.parse_args()

    if sklearn.__version__ != P.SKLEARN_VERSION:
        raise SystemExit(f"scikit-learn {P.SKLEARN_VERSION} required, found {sklearn.__version__}")
    epochs = 1 if args.smoke else P.EPOCHS
    snapshots = (1,) if args.smoke else P.SNAPSHOT_EPOCHS
    out = args.out_dir / "smoke" if args.smoke else args.out_dir
    device = "cuda" if torch.cuda.is_available() else "cpu"
    by_name = {s["name"]: s for s in P.SCENARIOS}
    scenarios = [by_name[n] for n in args.scenarios.split(",")]
    environment = {
        "python": platform.python_version(), "torch": torch.__version__,
        "sklearn": sklearn.__version__, "numpy": np.__version__, "device": device,
        "gpu": torch.cuda.get_device_name(0) if device == "cuda" else None,
        "code_version": code_version(),
    }
    print(json.dumps(environment), flush=True)

    cache: dict = {}
    trained = skipped = 0
    for seed in map(int, args.seeds.split(",")):
        for scenario in scenarios:
            name, strategy = scenario["name"], scenario["strategy"]
            if strategy not in cache:
                cache[strategy] = load_strategy(strategy, args.data_root)
                print(f"strategy {strategy}: splits match the original run", flush=True)
            data = cache[strategy]
            for fold in map(int, args.folds.split(",")):
                record = out / f"seed{seed}" / "runs" / name / f"fold_{fold}.json"
                if record.exists():
                    print(f"SKIP (already complete) seed={seed} {name} fold={fold}", flush=True)
                    skipped += 1
                    continue
                train_idx = data["folds"][fold][0]

                def save(epoch: int, state: dict) -> None:
                    target = out / f"seed{seed}" / f"epoch{epoch:02d}" / name
                    target.mkdir(parents=True, exist_ok=True)
                    torch.save({"state_dict": state, "seed": seed, "epoch": epoch,
                                "scenario": name, "fold": fold}, target / f"fold_{fold}.pt")

                start = time.time()
                losses = train_fold(
                    build_model=lambda: build_model(scenario["model"], data["vocab_size"], data["num_classes"]),
                    train_data=Subset(data["dataset"], train_idx.tolist()),
                    class_weights=balanced_class_weights(data["labels"][train_idx], data["num_classes"]),
                    lr=scenario["lr"], seed=seed, epochs=epochs, snapshot_epochs=snapshots,
                    on_snapshot=save, batch_size=P.BATCH_SIZE, weight_decay=P.WEIGHT_DECAY,
                    max_grad_norm=P.MAX_GRAD_NORM, device=device,
                )
                record.parent.mkdir(parents=True, exist_ok=True)
                record.write_text(json.dumps({
                    "scenario": name, "seed": seed, "fold": fold, "epochs": epochs,
                    "lr": scenario["lr"], "train_size": int(len(train_idx)),
                    "train_loss": losses, "runtime_s": time.time() - start,
                    "smoke": args.smoke, "environment": environment,
                }, indent=1), encoding="utf-8")
                trained += 1
                print(f"done seed={seed} {name} fold={fold} loss={losses[-1]:.4f} "
                      f"{time.time() - start:.0f}s", flush=True)

    print(f"trained {trained}, skipped {skipped}", flush=True)
    if trained == 0:
        raise SystemExit("nothing was trained: every requested fold already exists in --out-dir")


if __name__ == "__main__":
    main()

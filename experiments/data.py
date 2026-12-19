"""Data cells of the factorial design: feature x labels x classes, per strategy.

A cell is the list of sequences that enter training and testing, each with
seq_id, source_file, label and tokens (list of str), plus the frozen fold of its
source file (tests/fixtures/stage2_file_folds.json). Folds never depend on the cell.

Features
  eid       (Event ID, Channel) tokens of the existing second-stage sequences
  template  event-template tokens (phase 5; data/variants/template/strategy_<s>.pkl)
Labels
  orig          every sequence keeps its source file's technique
  refined_drop  refined labels (phase 3); background sequences removed
  refined_bg    refined labels; background sequences form one extra class
Classes
  38  all techniques
  12  only the 12 multi-source techniques (single-source sequences removed)
  p27 parent techniques (section 7, item 27): every label mapped to its parent
  p11 parent techniques, only the 11 parents with >= 2 source files
"""
from __future__ import annotations

import json
import pickle
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Sequence

import numpy as np

from experiments import config as C

ROOT = Path(__file__).resolve().parents[1]
FOLD_FIXTURE = ROOT / "tests" / "fixtures" / "stage2_file_folds.json"
VARIANTS = ROOT / "data" / "variants"


def load_fold_fixture() -> dict:
    return json.loads(FOLD_FIXTURE.read_text(encoding="utf-8"))


@dataclass
class Cell:
    name: str
    strategy: str
    seq_ids: List[str]
    files: List[str]
    labels: List[str]
    tokens: List[List[str]]
    folds: np.ndarray
    label_space: List[str]
    evaluable: List[str]
    meta: Dict[str, object] = field(default_factory=dict)

    def train_test(self, fold: int):
        return np.where(self.folds != fold)[0], np.where(self.folds == fold)[0]


def _eid_sequences(strategy: str, data_root: Path) -> List[dict]:
    seqs = pickle.load(open(data_root / f"strategy_{strategy}" / "sequences.pkl", "rb"))
    return [{"seq_id": f"{strategy}:{i}", "source_file": s["source_file"], "label": s["label_technique_id"],
             "tokens": [f"{t[0]}|{t[1]}" for t in s["tokens"]]} for i, s in enumerate(seqs)]


def _template_sequences(strategy: str) -> List[dict]:
    path = VARIANTS / "template" / f"strategy_{strategy}.pkl"
    if not path.exists():
        raise FileNotFoundError(f"{path} not built yet (phase 5)")
    return pickle.load(open(path, "rb"))


def _apply_refined(seqs: List[dict], feature: str, strategy: str, mode: str) -> List[dict]:
    path = VARIANTS / "labels" / f"{feature}_strategy_{strategy}.json"
    if not path.exists():
        raise FileNotFoundError(f"{path} not built yet (phase 3)")
    refined = json.loads(path.read_text(encoding="utf-8"))["labels"]   # seq_id -> technique or BACKGROUND
    out = []
    for s in seqs:
        lab = refined[s["seq_id"]]
        if lab == C.BACKGROUND and mode == "refined_drop":
            continue
        out.append({**s, "label": lab})
    return out


def load_cell(feature: str, labels: str, classes: str, strategy: str, data_root: Path,
              dedup: bool = False) -> Cell:
    if feature not in C.FEATURES or labels not in C.LABELS or classes not in C.CLASSES:
        raise ValueError((feature, labels, classes))
    fixture = load_fold_fixture()
    file_fold = fixture["strategies"][strategy]["file_fold"]
    evaluable = fixture["evaluable_techniques"]
    seqs = _eid_sequences(strategy, data_root) if feature == "eid" else _template_sequences(strategy)
    if dedup:
        seqs = [s for s in seqs if s["source_file"] not in C.DUPLICATE_COPIES]
    if labels != "orig":
        seqs = _apply_refined(seqs, feature, strategy, labels)
    if classes == "12":
        keep = set(evaluable) | {C.BACKGROUND}
        seqs = [s for s in seqs if s["label"] in keep]
    if classes in C.PARENT_CLASSES:
        evaluable = list(C.EVALUABLE_PARENTS)
        seqs = [{**s, "label": C.parent(s["label"])} for s in seqs]
        if classes == "p11":
            keep = set(evaluable) | {C.BACKGROUND}
            seqs = [s for s in seqs if s["label"] in keep]
    missing = {s["source_file"] for s in seqs} - set(file_fold)
    if missing:
        raise SystemExit(f"source files without a frozen fold: {sorted(missing)[:3]}")
    label_space = sorted({s["label"] for s in seqs})
    return Cell(
        name=f"{feature}-{labels}-{classes}", strategy=strategy,
        seq_ids=[s["seq_id"] for s in seqs], files=[s["source_file"] for s in seqs],
        labels=[s["label"] for s in seqs], tokens=[s["tokens"] for s in seqs],
        folds=np.array([file_fold[s["source_file"]] for s in seqs]),
        label_space=label_space, evaluable=evaluable,
        meta={"n_sequences": len(seqs), "n_classes": len(label_space)})


# ---------------------------------------------------------------- vocabulary
def build_vocab(train_tokens: Sequence[Sequence[str]], min_count: int = C.MIN_TOKEN_COUNT) -> Dict[str, int]:
    """Fold-local vocabulary from training sequences only. 0 = <PAD>, 1 = <UNK>."""
    counts = Counter(t for seq in train_tokens for t in seq)
    vocab = {C.PAD: 0, C.UNK: 1}
    for tok in sorted(t for t, n in counts.items() if n >= min_count):
        vocab[tok] = len(vocab)
    return vocab


def encode(tokens: Sequence[str], vocab: Dict[str, int], max_len: int = C.MAX_SEQ_LENGTH):
    """Ids with pre_post truncation (first max_len/2 + last max_len/2) and post padding,
    as in retrain/vendored/dataset.py; returns (ids, true_length)."""
    ids = [vocab.get(t, 1) for t in tokens]
    if len(ids) > max_len:
        half = max_len // 2
        ids = ids[:half] + ids[-half:]
    length = len(ids)
    return ids + [0] * (max_len - length), length

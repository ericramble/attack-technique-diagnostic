"""Frozen retraining protocol (docs/retraining_plan.md, fixed 2026-11-29).

Changing a value here changes a pre-specified protocol. Do not edit after the
first production run.
"""
from __future__ import annotations

SCENARIOS = [
    {"name": "A_BiLSTM", "strategy": "a", "model": "BiLSTM", "lr": 1e-3},
    {"name": "A_Transformer", "strategy": "a", "model": "Transformer", "lr": 1e-4},
    {"name": "B_BiLSTM", "strategy": "b", "model": "BiLSTM", "lr": 3e-4},
    {"name": "B_Transformer", "strategy": "b", "model": "Transformer", "lr": 1e-4},
    {"name": "A_Mamba", "strategy": "a", "model": "Mamba", "lr": 1e-3},
    {"name": "B_Mamba", "strategy": "b", "model": "Mamba", "lr": 1e-3},
]

EPOCHS = 80                      # primary model = state after this epoch
SNAPSHOT_EPOCHS = (10, 20, 40, 80)  # 10/20/40 are descriptive only
SEEDS = (42, 43, 44)             # model initialization and batch order
SPLIT_SEED = 42                  # fold split; never varies with the model seed
N_SPLITS = 5

BATCH_SIZE = 32
MAX_SEQ_LENGTH = 256
TRUNCATE_STRATEGY = "pre_post"
MAX_GRAD_NORM = 1.0
WEIGHT_DECAY = 1e-5
SKLEARN_VERSION = "1.6.0"

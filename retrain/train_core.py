"""Fixed-epoch training of one fold.

This module receives TRAINING data only. It performs no evaluation, no early
stopping and no model selection, and must not import any metric code.
The optimization step mirrors the first-stage Trainer.train_epoch.
"""
from __future__ import annotations

from typing import Callable, Dict, Iterable, List

import numpy as np
import torch
from sklearn.utils.class_weight import compute_class_weight
from torch import nn
from torch.utils.data import DataLoader, Dataset


def balanced_class_weights(train_labels: np.ndarray, num_classes: int) -> np.ndarray:
    """'balanced' weights from the training fold; absent classes get 1.0."""
    present = np.unique(train_labels)
    weights = np.ones(num_classes, dtype=np.float32)
    weights[present] = compute_class_weight(class_weight="balanced", classes=present, y=train_labels)
    return weights


def train_fold(
    *,
    build_model: Callable[[], nn.Module],
    train_data: Dataset,
    class_weights: np.ndarray,
    lr: float,
    seed: int,
    epochs: int,
    snapshot_epochs: Iterable[int],
    on_snapshot: Callable[[int, Dict[str, torch.Tensor]], None],
    batch_size: int,
    weight_decay: float,
    max_grad_norm: float,
    device: str,
) -> List[float]:
    """Train for exactly `epochs` epochs and return the mean loss of each epoch.

    `on_snapshot(epoch, state_dict)` is called after each epoch listed in
    `snapshot_epochs` (1-based).
    """
    torch.manual_seed(seed)
    model = build_model().to(device)
    loader = DataLoader(train_data, batch_size=batch_size, shuffle=True, num_workers=0)
    loss_fn = nn.CrossEntropyLoss(weight=torch.tensor(class_weights, dtype=torch.float32, device=device))
    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=weight_decay)

    wanted = set(snapshot_epochs)
    losses: List[float] = []
    for epoch in range(1, epochs + 1):
        model.train()
        total, batches = 0.0, 0
        for batch in loader:
            optimizer.zero_grad()
            logits = model(batch["input_ids"].to(device), batch["length"].to(device))
            loss = loss_fn(logits, batch["label"].to(device))
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=max_grad_norm)
            optimizer.step()
            total += loss.item()
            batches += 1
        losses.append(total / batches)
        if epoch in wanted:
            on_snapshot(epoch, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()})
    return losses

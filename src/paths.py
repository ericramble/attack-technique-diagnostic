"""Locations of data that live outside the repository.

Each location can be set with an environment variable; the defaults are folders inside the
repository (data/raw/ is not tracked by git), so a clone works once the raw OTRF recordings
are placed or linked there. No absolute path of any particular machine is written here.

    MORDOR_RAW_DIR   OTRF Security-Datasets (Mordor) JSON exports, including non-atomic sets
                     default: data/raw/mordor
    ATOMIC_RAW_DIR   the 61 atomic recordings of the study pool
                     default: data/raw/mordor_atomic
    PAPER1_REPO      the authors' earlier repository (only for the label-mapping tools)
                     default: a sibling folder named paper1-bilstm-transformer-attack-prediction
"""
from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

MORDOR_RAW_DIR = Path(os.environ.get("MORDOR_RAW_DIR", REPO_ROOT / "data" / "raw" / "mordor"))
ATOMIC_RAW_DIR = Path(os.environ.get("ATOMIC_RAW_DIR", REPO_ROOT / "data" / "raw" / "mordor_atomic"))
PAPER1_REPO = Path(os.environ.get("PAPER1_REPO", REPO_ROOT.parent / "paper1-bilstm-transformer-attack-prediction"))

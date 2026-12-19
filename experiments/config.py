"""Fixed settings of the diagnostic study (docs/diagnostic_study_plan.md, sections 2-4).

Do not change a value after the first production run of a cell; record any change
in section 7 of the plan instead.
"""
from __future__ import annotations

from retrain import protocol as P

SEEDS = (42, 43, 44)
N_SPLITS = 5
MAX_SEQ_LENGTH = P.MAX_SEQ_LENGTH          # 256, pre_post truncation (128 + 128)
MIN_TOKEN_COUNT = 2                         # fold-local vocabulary: rarer tokens -> <UNK>
PAD, UNK = "<PAD>", "<UNK>"

# Deep models: architecture, optimizer and schedule of the retraining protocol.
EPOCHS = P.EPOCHS
BATCH_SIZE = P.BATCH_SIZE
WEIGHT_DECAY = P.WEIGHT_DECAY
MAX_GRAD_NORM = P.MAX_GRAD_NORM
DEEP_LR = {(s["model"], s["strategy"]): s["lr"] for s in P.SCENARIOS}
DEEP_MODELS = ("BiLSTM", "Transformer", "Mamba")

# Simple models (plan section 4).
RF_TREES = 300
LR_C = 1.0
LR_MAX_ITER = 5000
SKLEARN_MODELS = ("majority", "logreg", "rf")
DETERMINISTIC = {"majority", "logreg"}      # run once (first seed); seeds do not change them

FEATURES = ("eid", "template")
LABELS = ("orig", "refined_drop", "refined_bg")
CLASSES = ("38", "12", "p27", "p11")
PARENT_CLASSES = ("p27", "p11")             # parent-technique labels (section 7, item 27)
BACKGROUND = "__background__"

# Byte-identical copies of two raw files (section 7, item 19). With --dedup these copies
# are left out; the originals (Atomic-style cmd_/psh_ names) stay, folds unchanged.
DUPLICATE_COPIES = (
    "credential_dumping_sam_reg_cmd_save_cmd_sam_copy_esentutl_2020-10-1900290001.json",
    "credential_access_lsass_memory_psh_lsass_memory_dump_comsvcs_2020-10-18T19500924.json",
)


def parent(technique: str) -> str:
    """Parent technique: the ATT&CK id before the dot (section 7, item 27); background unchanged."""
    return technique if technique == BACKGROUND else technique.split(".")[0]


# Parents with >= 2 source files after deduplication (section 7, item 27; fixed before any result).
EVALUABLE_PARENTS = ("T1003", "T1021", "T1053", "T1055", "T1069", "T1071", "T1087", "T1218", "T1546", "T1547",
                     "T1569")

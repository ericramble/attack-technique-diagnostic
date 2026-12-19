"""Exploratory follow-up to the shortcut check (not pre-registered; defined after seeing
results/diagnostics/shortcut_check.json): attack detection WITHIN a single image name.

    <python with sklearn 1.6> -m diagnostics.shortcut_within_image --data-root build/retrain_data_x

The pre-registered same-image subset still lets the image name discriminate (e.g.
powershell.exe sequences are mostly attack, svchost.exe almost all background). Here
the out-of-fold scores of the exe-masked template model (random forest, seeds 0-2,
frozen file folds) are evaluated separately inside each image name with at least 10
attack and 10 background sequences; inside one image the image-only model has no
information, so its AP equals the base rate.
Output: results/diagnostics/shortcut_within_image.json
"""
from __future__ import annotations

import argparse
import json
import ntpath
import pickle
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

from diagnostics.shortcut_check import fit_scores, mask_exe
from experiments import config as C
from experiments.data import load_cell

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()
    res = {"note": "exploratory, defined after the pre-registered check", "model": "rf, exe-masked templates"}
    for s in ("a", "b"):
        cell = load_cell("template", "refined_bg", "38", s, a.data_root)
        pub = pickle.load(open(a.data_root / f"strategy_{s}" / "sequences.pkl", "rb"))
        img = np.array([ntpath.basename(pub[int(i.split(":")[1])]["metadata"].get("image") or "").lower() or "(none)"
                        for i in cell.seq_ids])
        y = np.array([lab != C.BACKGROUND for lab in cell.labels], dtype=int)
        tok = [[mask_exe(t) for t in seq] for seq in cell.tokens]
        score = np.zeros(len(y))
        for fold in range(5):
            tr, te = cell.train_test(fold)
            score[te] = np.mean([fit_scores("rf", sd, [tok[i] for i in tr], y[tr], [tok[i] for i in te])
                                 for sd in (0, 1, 2)], axis=0)
        # time-window sequences are further split by whether they contain PowerShell-channel
        # events (PowerShell events are attributed by PID, and PowerShell is mostly attack)
        has_ps = np.array([any("powershell" in str(ch).lower() for _, ch in pub[int(i.split(":")[1])]["tokens"])
                           for i in cell.seq_ids])
        grp = np.array([m + ("|with_powershell_events" if h else "|no_powershell_events") if m == "(none)" else m
                        for m, h in zip(img, has_ps)])
        out = {}
        for m in sorted(set(img)) + sorted(set(grp) - set(img)):
            k = (img == m) if m in set(img) else (grp == m)
            na, nb = int(y[k].sum()), int((1 - y[k]).sum())
            if na >= 10 and nb >= 10:
                out[m] = {"n_attack": na, "n_background": nb, "base_rate": na / (na + nb),
                          "ap": float(average_precision_score(y[k], score[k])),
                          "roc_auc": float(roc_auc_score(y[k], score[k]))}
        res[f"strategy_{s}"] = out
        print(s, json.dumps(out, indent=1))
    (ROOT / "results" / "diagnostics" / "shortcut_within_image.json").write_text(json.dumps(res, indent=1),
                                                                                encoding="utf-8")


if __name__ == "__main__":
    main()

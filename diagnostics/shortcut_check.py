"""Shortcut check of attack-versus-background detection (docs/diagnostic_study_plan.md
section 7, item 17).

    <python with sklearn 1.6> -m diagnostics.shortcut_check --data-root build/retrain_data_x

Binary task (attack = inside the attack process tree after phase 3, background otherwise)
on the frozen file-level folds, three inputs: the process image name alone, the full
event templates, and the templates with executable names masked. Average precision of
the attack class per fold, overall and on the same-image subset (images that occur with
both labels). Output: results/diagnostics/shortcut_check.json
"""
from __future__ import annotations

import argparse
import json
import ntpath
import pickle
import re
from pathlib import Path

import numpy as np
from scipy import stats
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import MaxAbsScaler

from experiments import config as C
from experiments.data import load_cell
from experiments.models import bag_features

ROOT = Path(__file__).resolve().parents[1]
_EXE = re.compile(r"[a-z0-9_.$~-]*[a-z0-9_$~-]\.exe\b")
_SYSTEM = re.compile(r"(?<=\|)system(?=\||$)")


def mask_exe(token: str) -> str:
    return _SYSTEM.sub("<exe>", _EXE.sub("<exe>", token))


def ci(x):
    x = np.asarray([v for v in x if v == v])
    h = stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))
    return [float(x.mean() - h), float(x.mean() + h)]


def fit_scores(model, seed, tr_tok, tr_y, te_tok):
    vec = DictVectorizer()
    Xtr = vec.fit_transform([bag_features(t) for t in tr_tok])
    Xte = vec.transform([bag_features(t) for t in te_tok])
    if model == "logreg":
        clf = make_pipeline(MaxAbsScaler(), LogisticRegression(C=C.LR_C, max_iter=C.LR_MAX_ITER, class_weight="balanced"))
    else:
        clf = RandomForestClassifier(C.RF_TREES, class_weight="balanced", random_state=seed, n_jobs=-1)
    clf.fit(Xtr, tr_y)
    return clf.predict_proba(Xte)[:, list(clf.classes_).index(1)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()
    res = {"task": "attack vs background, phase 3 labels", "metric": "average precision of the attack class"}
    for s in ("a", "b"):
        cell = load_cell("template", "refined_bg", "38", s, a.data_root)
        pub = pickle.load(open(a.data_root / f"strategy_{s}" / "sequences.pkl", "rb"))
        img = [ntpath.basename(pub[int(i.split(":")[1])]["metadata"].get("image") or "").lower() or "(none)"
               for i in cell.seq_ids]
        y = np.array([lab != C.BACKGROUND for lab in cell.labels], dtype=int)
        both = {m for m in set(img) if {y[k] for k in range(len(y)) if img[k] == m} == {0, 1}}
        same = np.array([m in both for m in img])
        inputs = {"image_only": [[m] for m in img], "template": cell.tokens,
                  "template_exe_masked": [[mask_exe(t) for t in seq] for seq in cell.tokens]}
        out = {"n": int(len(y)), "n_attack": int(y.sum()), "same_image_names": sorted(both),
               "n_same_image": int(same.sum()), "n_same_image_attack": int(y[same].sum()), "folds": {}}
        per = {}
        for fold in range(5):
            tr, te = cell.train_test(fold)
            f = {"base_rate": float(y[te].mean()), "base_rate_same": float(y[te][same[te]].mean())
                 if same[te].any() else float("nan"), "n_test": int(len(te)), "n_test_same": int(same[te].sum())}
            for name, tok in inputs.items():
                for model in ("logreg", "rf"):
                    seeds = [0] if model == "logreg" else [0, 1, 2]
                    sc = np.mean([fit_scores(model, sd, [tok[i] for i in tr], y[tr], [tok[i] for i in te])
                                  for sd in seeds], axis=0)
                    yt, st = y[te], same[te]
                    f[f"{name}|{model}"] = float(average_precision_score(yt, sc)) if yt.any() else float("nan")
                    f[f"{name}|{model}|same"] = float(average_precision_score(yt[st], sc[st])) \
                        if yt[st].any() and (~yt[st].astype(bool)).any() else float("nan")
            out["folds"][fold] = f
            print(s, fold, {k: round(v, 3) for k, v in f.items() if isinstance(v, float)}, flush=True)
        F = out["folds"]
        summ = {}
        for model in ("logreg", "rf"):
            g = lambda k: [F[i][k] for i in range(5)]
            masked, image = g(f"template_exe_masked|{model}"), g(f"image_only|{model}")
            msame, bsame = g(f"template_exe_masked|{model}|same"), g("base_rate_same")
            diff = [m - i for m, i in zip(masked, image)]
            lift = [m - b for m, b in zip(msame, bsame)]
            summ[model] = {
                "ap_mean": {k: float(np.nanmean(g(f"{k}|{model}"))) for k in inputs},
                "ap_same_mean": {k: float(np.nanmean(g(f"{k}|{model}|same"))) for k in inputs},
                "base_rate_mean": float(np.mean(g("base_rate"))), "base_rate_same_mean": float(np.nanmean(bsame)),
                "i_masked_minus_image_ci95": ci(diff),
                "ii_masked_same_minus_base_ci95": ci(lift),
                "criterion_i": ci(diff)[0] > 0, "criterion_ii": ci(lift)[0] > 0}
            summ[model]["passes"] = summ[model]["criterion_i"] and summ[model]["criterion_ii"]
        out["summary"] = summ
        res[f"strategy_{s}"] = out
    path = ROOT / "results" / "diagnostics" / "shortcut_check.json"
    path.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps({s: res[f"strategy_{s}"]["summary"] for s in "ab"}, indent=1))


if __name__ == "__main__":
    main()

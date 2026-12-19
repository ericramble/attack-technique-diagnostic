"""Diagnostics requested by the advisor (2026-12-05) on the existing second-stage data.

Usage (repo root, a Python with pandas, pyarrow and scikit-learn):
    python diagnostics/advisor_diagnostics.py \
        [--data build/colab_upload/retrain_data.zip] \
        [--preds build/retrain_results_x/preds] [--runs build/retrain_results_x/out] \
        [--out results/diagnostics/advisor_20261205.json]

Read-only on the data, predictions and run logs of the fixed-epoch retraining
(epoch 80, seeds 42/43/44). Sections:
  A  discriminability of the (event_id, channel) token sequences
  B  process image behind each labeled sequence (label-noise indicator)
  C  training loss of the deep models (first vs last epoch)
  D  deep models on the 12 multi-source techniques, and predictions into single-source classes
  E  per fold: share of test sequences whose technique occurs in that fold's training files
  F  simple ML baselines on the same source-file folds, 38-class and 12-class,
     with Macro-F1 computed exactly as retrain/analyze.py (per-class F1 over the
     label space, averaged over the 12 evaluable techniques, then over folds)
"""
import argparse
import collections
import glob
import json
import ntpath
import pickle
import statistics as st
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import MaxAbsScaler

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--data", default=str(ROOT / "build" / "colab_upload" / "retrain_data.zip"))
ap.add_argument("--preds", default=str(ROOT / "build" / "retrain_results_x" / "preds"))
ap.add_argument("--runs", default=str(ROOT / "build" / "retrain_results_x" / "out"))
ap.add_argument("--out", default=str(ROOT / "results" / "diagnostics" / "advisor_20261205.json"))
a = ap.parse_args()

# Windows system / background processes (basename of the sequence's process image).
BACKGROUND = {
    "svchost.exe", "system", "conhost.exe", "wmiprvse.exe", "lsass.exe", "services.exe", "runtimebroker.exe",
    "taskhostw.exe", "ctfmon.exe", "backgroundtaskhost.exe", "csrss.exe", "logonui.exe", "sppsvc.exe",
    "trustedinstaller.exe", "compattelrunner.exe", "officeclicktorun.exe", "ngen.exe", "mscorsvw.exe",
    "networkwatcheragent.exe", "searchindexer.exe", "searchprotocolhost.exe", "searchfilterhost.exe", "dns.exe",
    "microsoft.activedirectory.webservices.exe", "sihost.exe", "dllhost.exe", "spoolsv.exe", "smss.exe",
    "wininit.exe", "winlogon.exe", "msmpeng.exe", "tiworker.exe", "sdxhelper.exe", "explorer.exe"}

zf = zipfile.ZipFile(a.data)
out = {"inputs": {"data": a.data, "preds": a.preds, "runs": a.runs, "epoch": 80}}


def tok(t):
    return f"{t[0]}|{t[1]}"


for S in "AB":
    seqs = pickle.loads(zf.read(f"strategy_{S.lower()}/sequences.pkl"))
    vocab = json.loads(zf.read(f"strategy_{S.lower()}/vocab.json"))["metadata"]["vocab_size"]
    res = out[f"strategy_{S}"] = {"n_sequences": len(seqs), "vocab_size": vocab}
    y = np.array([x["label_technique_id"] for x in seqs])

    # ---- A. discriminability
    f2l = collections.defaultdict(set)
    files_per_tid = collections.defaultdict(set)
    for x in seqs:
        f2l[x["source_file"]].add(x["label_technique_id"])
        files_per_tid[x["label_technique_id"]].add(x["source_file"])
    multi = sorted(t for t, fs in files_per_tid.items() if len(fs) >= 2)
    key2 = collections.defaultdict(collections.Counter)
    bag2 = collections.defaultdict(collections.Counter)
    for x in seqs:
        k = tuple(tok(t) for t in x["tokens"])
        key2[k][x["label_technique_id"]] += 1
        bag2[tuple(sorted(collections.Counter(k).items()))][x["label_technique_id"]] += 1
    n = len(seqs)
    lens = [len(x["tokens"]) for x in seqs]
    top = sorted(key2.items(), key=lambda kv: -sum(kv[1].values()))[:5]
    res["A_discriminability"] = {
        "n_files": len(f2l), "n_techniques": len(files_per_tid), "files_with_more_than_one_label": sum(len(v) > 1 for v in f2l.values()),
        "length_median": st.median(lens), "share_len_le_2": sum(l <= 2 for l in lens) / n,
        "distinct_exact_sequences": len(key2),
        "share_sequences_shared_with_another_technique": sum(sum(c.values()) for c in key2.values() if len(c) > 1) / n,
        "top1_ceiling_memorize_exact_sequence_pooled": sum(max(c.values()) for c in key2.values()) / n,
        "top1_ceiling_bag_of_events_pooled": sum(max(c.values()) for c in bag2.values()) / n,
        "most_frequent_sequences": [{"tokens": list(k), "count": sum(c.values()), "n_techniques": len(c)} for k, c in top]}

    # ---- B. process images
    imgs = [ntpath.basename((x["metadata"].get("image") or "system").lower()) for x in seqs]
    cnt = collections.Counter(imgs)
    res["B_process_images"] = {
        "share_background_processes": sum(v in BACKGROUND for v in imgs) / n,
        "share_svchost": cnt["svchost.exe"] / n,
        "top10": [[k, v / n] for k, v in cnt.most_common(10)]}

    # ---- D. deep models on the evaluable subset
    rows = []
    for f in glob.glob(str(Path(a.preds) / "seed*" / "epoch80" / f"preds_{S}_*_same.parquet")):
        p = pd.read_parquet(f, columns=["scenario", "true_tid", "pred_tid"])
        e = p[p.true_tid.isin(multi)]
        rows.append({"scenario": p.scenario.iloc[0], "top1_all": float((p.true_tid == p.pred_tid).mean()),
                     "top1_evaluable_subset": float((e.true_tid == e.pred_tid).mean()),
                     "share_predictions_into_single_source": float((~p.pred_tid.isin(multi)).mean())})
    res["D_deep_models"] = pd.DataFrame(rows).groupby("scenario").mean().round(4).to_dict(orient="index")

    # ---- E. folds (fold of each file, from the deep models' test predictions)
    f2fold = {}
    for f in glob.glob(str(Path(a.preds) / "seed42" / "epoch80" / f"preds_{S}_BiLSTM_fold*_same.parquet")):
        p = pd.read_parquet(f, columns=["fold", "source_file"])
        for sf in p.source_file.unique():
            f2fold[sf] = int(p.fold.iloc[0])
    fold = np.array([f2fold[x["source_file"]] for x in seqs])
    res["E_learnable_share_per_fold"] = [float(np.isin(y[fold == k], list(set(y[fold != k]))).mean()) for k in range(5)]

    # ---- F. ML baselines (bag of events + event bigrams + log length)
    feats = []
    for x in seqs:
        t = [tok(v) for v in x["tokens"]]
        c = collections.Counter(t)
        c.update(collections.Counter(f"{p}>{q}" for p, q in zip(t, t[1:])))
        c["__loglen"] = float(np.log1p(len(t)))
        feats.append(c)
    X = DictVectorizer().fit_transform(feats)
    label_space = sorted(set(y))

    class Majority:
        def fit(self, X, y):
            self.c = collections.Counter(y).most_common(1)[0][0]
            return self

        def predict(self, X):
            return np.array([self.c] * X.shape[0])

    models = {
        "majority_class": Majority,
        "logistic_regression_balanced": lambda: make_pipeline(
            MaxAbsScaler(), LogisticRegression(max_iter=5000, class_weight="balanced")),
        "random_forest_balanced": lambda: RandomForestClassifier(
            300, class_weight="balanced", random_state=0, n_jobs=-1)}
    base = res["F_baselines"] = {}
    for setting, mask, labels in (("38_class", np.ones(n, bool), label_space),
                                  ("12_class", np.isin(y, multi), multi)):
        for name, make in models.items():
            acc, mf1 = [], []
            for k in range(5):
                tr, te = (fold != k) & mask, (fold == k) & mask
                pr = make().fit(X[tr], y[tr]).predict(X[te])
                acc.append(float((pr == y[te]).mean()))
                pc = f1_score(y[te], pr, labels=labels, average=None, zero_division=0)
                mf1.append(float(np.mean([pc[labels.index(t)] for t in multi])))
            base[f"{setting}/{name}"] = {"top1_mean": float(np.mean(acc)), "top1_sd": float(np.std(acc, ddof=1)),
                                         "macro_f1_evaluable12_mean": float(np.mean(mf1)),
                                         "macro_f1_evaluable12_sd": float(np.std(mf1, ddof=1))}
            print(S, setting, name, {k: round(v, 4) for k, v in base[f"{setting}/{name}"].items()}, flush=True)

# ---- C. training loss
tl = collections.defaultdict(lambda: {"first": [], "last": []})
for f in glob.glob(str(Path(a.runs) / "seed*" / "runs" / "*" / "fold_*.json")):
    j = json.load(open(f))
    tl[j["scenario"]]["first"].append(j["train_loss"][0])
    tl[j["scenario"]]["last"].append(j["train_loss"][-1])
out["C_train_loss"] = {s: {"first_mean": float(np.mean(v["first"])), "last_mean": float(np.mean(v["last"])),
                           "last_min": float(np.min(v["last"])), "last_max": float(np.max(v["last"])),
                           "n_runs": len(v["last"])} for s, v in sorted(tl.items())}
out["C_train_loss"]["ln38"] = float(np.log(38))

Path(a.out).parent.mkdir(parents=True, exist_ok=True)
Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
print("written", a.out)

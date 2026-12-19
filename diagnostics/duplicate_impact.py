"""Impact of the two byte-identical duplicate raw files on saved results.

    <python with sklearn 1.6> -m diagnostics.duplicate_impact

Duplicates (same MD5):
  cmd_sam_copy_esentutl_2020-10-1900290001.json
    == credential_dumping_sam_reg_cmd_save_cmd_sam_copy_esentutl_2020-10-1900290001.json  (T1003.002)
  psh_lsass_memory_dump_comsvcs_2020-10-18T19500924.json
    == credential_access_lsass_memory_psh_lsass_memory_dump_comsvcs_2020-10-18T19500924.json  (T1003.001)
A test sequence is "leaked" when its file's twin sits in a training fold. For every saved
run, Top-1 and Evaluable-12 Macro-F1 are recomputed without the leaked test sequences
(mean over seeds within a fold, then over folds). Covers the published second-stage runs
(build/retrain_results_x, epoch 80, same-granularity test) and results/experiments.
Output: results/diagnostics/duplicate_impact.json
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

ROOT = Path(__file__).resolve().parents[1]
PAIRS = [("cmd_sam_copy_esentutl_2020-10-1900290001.json",
          "credential_dumping_sam_reg_cmd_save_cmd_sam_copy_esentutl_2020-10-1900290001.json"),
         ("psh_lsass_memory_dump_comsvcs_2020-10-18T19500924.json",
          "credential_access_lsass_memory_psh_lsass_memory_dump_comsvcs_2020-10-18T19500924.json")]


def leaked_files(file_fold, fold):
    out = set()
    for x, y in PAIRS:
        for f, twin in ((x, y), (y, x)):
            if file_fold[f] == fold and file_fold[twin] != fold:
                out.add(f)
    return out


def metrics(t, p, evaluable):
    return {"top1": float(np.mean(t == p)),
            "f1_ev12": float(np.mean(f1_score(t, p, labels=evaluable, average=None, zero_division=0)))}


def main() -> None:
    fx = json.loads((ROOT / "tests" / "fixtures" / "stage2_file_folds.json").read_text())
    evaluable = fx["evaluable_techniques"]
    rows = []
    for f in glob.glob(str(ROOT / "build" / "retrain_results_x" / "preds" / "seed*" / "epoch80" / "*_same.parquet")):
        d = pd.read_parquet(f)
        rows.append(("published_" + d.scenario.iloc[0], d.strategy.iloc[0].lower(), f.split("seed")[1][:2],
                     int(d.fold.iloc[0]), d.source_file.to_numpy(), d.true_tid.to_numpy(), d.pred_tid.to_numpy()))
    for j in glob.glob(str(ROOT / "results" / "experiments" / "*" / "strategy_*" / "*" / "seed*" / "fold_*.json")):
        m = json.load(open(j))
        d = pd.read_parquet(Path(j).with_suffix(".parquet"))
        rows.append((f"{m['cell']}|{m['model']}", m["strategy"], str(m["seed"]), int(m["fold"]),
                     d.source_file.to_numpy(), d.true.to_numpy(), d.pred.to_numpy()))
    recs = []
    for name, s, seed, fold, files, t, p in rows:
        leak = np.isin(files, list(leaked_files(fx["strategies"][s]["file_fold"], fold)))
        a, b = metrics(t, p, evaluable), metrics(t[~leak], p[~leak], evaluable)
        recs.append({"run": name, "strategy": s, "seed": seed, "fold": fold, "n_leaked": int(leak.sum()),
                     "n_test": int(len(t)), "top1": a["top1"], "top1_dedup": b["top1"],
                     "f1_ev12": a["f1_ev12"], "f1_ev12_dedup": b["f1_ev12"]})
    df = pd.DataFrame(recs)
    fold = df.groupby(["run", "strategy", "fold"])[["n_leaked", "n_test", "top1", "top1_dedup", "f1_ev12",
                                                    "f1_ev12_dedup"]].mean().reset_index()
    summ = fold.groupby(["run", "strategy"]).agg(
        n_leaked=("n_leaked", "sum"), n_test=("n_test", "sum"), top1=("top1", "mean"), top1_dedup=("top1_dedup", "mean"),
        f1_ev12=("f1_ev12", "mean"), f1_ev12_dedup=("f1_ev12_dedup", "mean")).reset_index()
    summ["d_top1"] = summ.top1_dedup - summ.top1
    summ["d_f1_ev12"] = summ.f1_ev12_dedup - summ.f1_ev12
    leak_by_fold = {s: {k: sorted(leaked_files(fx["strategies"][s]["file_fold"], k)) for k in range(5)} for s in "ab"}
    out = {"pairs": PAIRS, "leaked_files_by_test_fold": leak_by_fold, "runs": summ.round(6).to_dict(orient="records")}
    (ROOT / "results" / "diagnostics" / "duplicate_impact.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    pd.set_option("display.width", 200)
    print(json.dumps(leak_by_fold, indent=1))
    print(summ.round(3).to_string(index=False))


if __name__ == "__main__":
    main()

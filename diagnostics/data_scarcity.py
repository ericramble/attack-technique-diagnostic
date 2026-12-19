"""Analysis A of docs/diagnostic_study_plan.md section 7, item 20: observational look at
technique identification against the number of same-technique training files and
same-tool availability. Uses saved predictions only.

    <python with sklearn 1.6> -m diagnostics.data_scarcity

Unit: test file x model x label condition (template features, 12 classes, deduplicated
data). Outcome: Top-1 on the file's attack sequences (mean over seeds).
Output: results/diagnostics/data_scarcity.json
"""
from __future__ import annotations

import glob
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from experiments import config as C
from experiments.evaluate import attack_ids

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results" / "experiments_dedup"
CELLS = ("template-orig-12", "template-refined_drop-12")


def tool(f: str) -> str:
    return f.split("_")[0]


def file_table() -> pd.DataFrame:
    fx = json.loads((ROOT / "tests" / "fixtures" / "stage2_file_folds.json").read_text())
    ev = set(fx["evaluable_techniques"])
    rows = []
    for s in "ab":
        ff, fl = fx["strategies"][s]["file_fold"], fx["strategies"][s]["file_label"]
        files = [f for f in ff if f not in C.DUPLICATE_COPIES]
        for f in files:
            if fl[f] not in ev:
                continue
            train = [g for g in files if fl[g] == fl[f] and ff[g] != ff[f]]
            rows.append({"strategy": s, "file": f, "technique": fl[f], "fold": ff[f], "tool": tool(f),
                         "n_train_files": len(train), "same_tool": any(tool(g) == tool(f) for g in train)})
    return pd.DataFrame(rows)


def permutation_p(x, y, n=10000, seed=20261208):
    rng = np.random.default_rng(seed)
    obs = np.mean(x) - np.mean(y)
    pool = np.concatenate([x, y])
    hits = 0
    for _ in range(n):
        rng.shuffle(pool)
        hits += abs(pool[:len(x)].mean() - pool[len(x):].mean()) >= abs(obs) - 1e-12
    return float(obs), float((hits + 1) / (n + 1))


def main() -> None:
    files = file_table()
    att = {s: attack_ids(s) for s in "ab"}
    recs = []
    for cell in CELLS:
        for s in "ab":
            for model in ("logreg", "rf"):
                hit = defaultdict(list)
                for p in glob.glob(str(RES / cell / f"strategy_{s}" / model / "seed*" / "fold_*.parquet")):
                    d = pd.read_parquet(p)
                    d = d[d.seq_id.isin(att[s])]
                    for f, g in d.groupby("source_file"):
                        hit[f].append(float((g.true == g.pred).mean()))
                for f, v in hit.items():
                    recs.append({"cell": cell, "strategy": s, "model": model, "file": f, "top1_att": float(np.mean(v))})
    df = pd.DataFrame(recs).merge(files, on=["strategy", "file"])
    out = {"n_rows": len(df), "files": files.to_dict(orient="records"), "groups": {}}
    for (cell, s, model), g in df.groupby(["cell", "strategy", "model"]):
        key = f"{cell}|{s}|{model}"
        by_n = g.groupby("n_train_files").top1_att.agg(["count", "mean"]).round(4)
        g1 = g[g.n_train_files > 0]
        same, cross = g1[g1.same_tool].top1_att.to_numpy(), g1[~g1.same_tool].top1_att.to_numpy()
        diff, p = permutation_p(same, cross) if len(same) and len(cross) else (float("nan"), float("nan"))
        out["groups"][key] = {"by_n_train_files": {int(k): v for k, v in by_n.to_dict(orient="index").items()},
                              "same_tool": {"n": len(same), "mean": float(same.mean()) if len(same) else None},
                              "cross_tool": {"n": len(cross), "mean": float(cross.mean()) if len(cross) else None},
                              "same_minus_cross": diff, "permutation_p": p}
        print(key, "| by n_train_files", {int(k): (int(v["count"]), round(v["mean"], 3)) for k, v in
                                          by_n.to_dict(orient="index").items()},
              f"| same {len(same)} {np.mean(same) if len(same) else float('nan'):.3f} cross {len(cross)} "
              f"{np.mean(cross) if len(cross) else float('nan'):.3f} diff {diff:+.3f} p {p:.3f}")
    df.to_csv(ROOT / "results" / "diagnostics" / "data_scarcity_files.csv", index=False)
    (ROOT / "results" / "diagnostics" / "data_scarcity.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

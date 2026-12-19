"""Judgments from the repeated file-grouped cross-validation (docs/diagnostic_study_plan.md
section 7, items 41 and 44).

    python -m diagnostics.repeated_cv_analysis      (after python -m experiments.repeated_cv)

Interval for r repetitions x k folds (values x_1..x_kr, a model's metric or a paired
difference): mean +- t(0.975, kr-1) * sqrt((1/(kr) + n_test/n_train) * s^2)
(Bouckaert & Frank's corrected repeated cross-validation test). Holm within each family.
  gates (item 44)  per setting and model: Macro-F1 minus max(random, majority) of the same
                   fold; gate passed if some model's interval lies above 0. Parent level is
                   checked for direct training and for collapsed 38-class predictions.
  parent           direct p27 minus collapsed 38-class, per label condition; family = gated
                   p27 settings x {logreg, rf} x {macro_f1_ev12, top1}
  label factor     refined_drop minus orig on the common attack test set; 38 and 12 classes;
                   top1_att and macro_f1_ev12_att; one family of 32
  features         template minus eid, orig labels, 38 and 12 classes; macro_f1_ev12, top1;
                   one family of 16
Output: results/diagnostics/repeated_cv.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from experiments.stats import holm

ROOT = Path(__file__).resolve().parents[1]
FL = ROOT / "results" / "experiments_repeated" / "fold_level.csv"


def corrected(x, ratio) -> dict:
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 2:
        return {"n": n, "mean": float(np.mean(x)) if n else float("nan"), "ci95": [float("nan")] * 2, "p": float("nan")}
    m, s2 = float(x.mean()), float(x.var(ddof=1))
    se = np.sqrt((1 / n + ratio) * s2)
    t = stats.t.ppf(0.975, n - 1)
    p = float(2 * stats.t.sf(abs(m / se), n - 1)) if se > 0 else (0.0 if m != 0 else 1.0)
    return {"n": n, "mean": m, "ci95": [m - t * se, m + t * se], "p": p}


def series(df, cell, s, model, metric):
    g = df[(df.cell == cell) & (df.strategy == s) & (df.model == model)].set_index(["rep", "fold"]).sort_index()
    return g[metric], float((g.n_test / g.n_train).mean())


def paired(df, a, b, metric):
    xa, ra = series(df, *a, metric)
    xb, _ = series(df, *b, metric)
    j = pd.concat([xa, xb], axis=1, keys=["a", "b"]).dropna()
    r = corrected(j.a - j.b, ra)
    r["n_pairs_dropped"] = int(len(xa) - len(j))
    return r


def family(items):
    ps = [i["p"] for i in items]
    for i, ph in zip(items, holm(ps)):
        i["p_holm"] = ph
        i["significant_holm"] = bool(ph < 0.05)
    return items


def main() -> None:
    df = pd.read_csv(FL)
    out = {"n_repeats": int(df.rep.nunique()), "gates": [], "parent": {}, "label_factor": [], "features": []}
    # gates
    for feature in ("template", "eid"):
        for level, classes, models in (("subtechnique", "38", ("logreg", "rf")), ("subtechnique", "12", ("logreg", "rf")),
                                       ("parent", "p27", ("logreg", "rf", "logreg_collapsed", "rf_collapsed"))):
            for labels in (("orig", "refined_drop") if level == "parent" else ("orig",)):
                cell = f"{feature}-{labels}-{classes}"
                for s in "ab":
                    maj_model = "majority" if not (level == "parent") else "majority"
                    maj, ratio = series(df, cell, s, maj_model, "macro_f1_ev12")
                    rnd, _ = series(df, cell, s, maj_model, "random_macro_f1_ev12")
                    bar = pd.concat([maj, rnd], axis=1).max(axis=1)
                    res = {"level": level, "cell": cell, "strategy": s, "random_mean": float(rnd.mean()),
                           "majority_mean": float(maj.mean()), "models": {}}
                    for m in models:
                        x, _ = series(df, cell, s, m, "macro_f1_ev12")
                        eff = corrected((x - bar).dropna(), ratio)
                        res["models"][m] = {"macro_f1_ev12": corrected(x, ratio), "effect_vs_bar": eff,
                                            "times_random": float(x.mean() / rnd.mean()) if rnd.mean() > 0 else float("nan")}
                    direct = [m for m in models if not m.endswith("_collapsed")]
                    res["gate_passed"] = any(res["models"][m]["effect_vs_bar"]["ci95"][0] > 0 for m in direct)
                    if level == "parent":
                        res["gate_passed_collapsed"] = any(res["models"][m]["effect_vs_bar"]["ci95"][0] > 0
                                                           for m in models if m.endswith("_collapsed"))
                    out["gates"].append(res)
    gated = {(g["cell"], g["strategy"]) for g in out["gates"] if g["gate_passed"]}
    # parent: direct minus collapsed
    for labels in ("orig", "refined_drop"):
        items = []
        for feature in ("template", "eid"):
            for s in "ab":
                cell = f"{feature}-{labels}-p27"
                if (cell, s) not in gated:
                    continue
                for m in ("logreg", "rf"):
                    for metric in ("macro_f1_ev12", "top1"):
                        items.append({"cell": cell, "strategy": s, "model": m, "metric": metric,
                                      **paired(df, (cell, s, m), (cell, s, f"{m}_collapsed"), metric)})
        out["parent"][labels] = family(items)
    # label factor
    items = []
    for feature in ("template", "eid"):
        for classes in ("38", "12"):
            for s in "ab":
                for m in ("logreg", "rf"):
                    for metric in ("top1_att", "macro_f1_ev12_att"):
                        items.append({"feature": feature, "classes": classes, "strategy": s, "model": m, "metric": metric,
                                      **paired(df, (f"{feature}-refined_drop-{classes}", s, m),
                                               (f"{feature}-orig-{classes}", s, m), metric)})
    out["label_factor"] = family(items)
    # features
    items = []
    for classes in ("38", "12"):
        for s in "ab":
            for m in ("logreg", "rf"):
                for metric in ("macro_f1_ev12", "top1"):
                    items.append({"classes": classes, "strategy": s, "model": m, "metric": metric,
                                  **paired(df, (f"template-orig-{classes}", s, m), (f"eid-orig-{classes}", s, m), metric)})
    out["features"] = family(items)
    (ROOT / "results" / "diagnostics" / "repeated_cv.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    for g in out["gates"]:
        print(f"{g['cell']:26s} {g['strategy']} gate {g['gate_passed']}" + (f" collapsed {g['gate_passed_collapsed']}" if "gate_passed_collapsed" in g else "")
              + " | " + " ".join(f"{m} {v['effect_vs_bar']['mean']:+.3f} [{v['effect_vs_bar']['ci95'][0]:+.3f},{v['effect_vs_bar']['ci95'][1]:+.3f}]"
                                for m, v in g["models"].items()))
    for name, items in (("parent orig", out["parent"]["orig"]), ("parent L1", out["parent"]["refined_drop"]),
                        ("label factor", out["label_factor"]), ("features", out["features"])):
        print(name, "n", len(items), "sig+", sum(i["significant_holm"] and i["mean"] > 0 for i in items),
              "sig-", sum(i["significant_holm"] and i["mean"] < 0 for i in items),
              "max upper", round(max(i["ci95"][1] for i in items), 4) if items else None)


if __name__ == "__main__":
    main()

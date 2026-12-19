"""Earlier fold-level judgments recomputed with the Nadeau-Bengio correction and Holm's
method (docs/diagnostic_study_plan.md section 7, item 25). The original judgments stay
as recorded; this file reports the corrected ones next to them.

    <python with sklearn 1.6> -m diagnostics.reanalysis_nb_holm
    (after python -m experiments.evaluate for results/experiments (also --exclude-leaked)
     and results/experiments_dedup, so that fold_level files carry n_train and n_test)

1. Phase 7 architecture comparison (item 23): gate with corrected intervals; deep minus RF
   on Evaluable-12 Macro-F1 and Top-1; Holm family = gated settings x 3 deep x 2 metrics.
2. L factor (item 16, deduplicated runs): refined minus orig on the common attack test set;
   logreg and rf (majority left out); Holm over all 64 comparisons (no gate was defined).
3. Shortcut check (item 18): criteria (i) and (ii) per strategy and model; Holm over the 8.
Output: results/diagnostics/reanalysis_nb_holm.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.stats import holm, nb

ROOT = Path(__file__).resolve().parents[1]
DEEP = ("BiLSTM", "Transformer", "Mamba")


def ratio(g: pd.DataFrame) -> float:
    f = g.groupby("fold")[["n_test", "n_train"]].first()
    return float((f.n_test / f.n_train).mean())


def paired(folds, a, b, metric):
    ga = folds[(folds.cell == a[0]) & (folds.strategy == a[1]) & (folds.model == a[2])].set_index("fold")
    gb = folds[(folds.cell == b[0]) & (folds.strategy == b[1]) & (folds.model == b[2])].set_index("fold")
    d = (ga[metric] - gb[metric]).dropna()
    return nb(d.to_numpy(), ratio(ga.reset_index()))


def apply_holm(items, key="p"):
    for it, p in zip(items, holm([it[key] for it in items])):
        it["p_holm"] = p
        it["significant_holm"] = bool(p < 0.05)
    return items


def phase7() -> dict:
    folds = pd.read_csv(ROOT / "results" / "experiments" / "fold_level_leak_excluded.csv")
    orig = {(r["cell"], r["strategy"]): r for r in json.load(open(ROOT / "results" / "diagnostics" /
                                                                   "phase7_architecture.json"))}
    settings, comps = [], []
    for (cell, s), o in orig.items():
        g = folds[(folds.cell == cell) & (folds.strategy == s)]
        bar = max(o["random_macro_f1_ev12"], o["majority_macro_f1_ev12"])
        mod = {m: nb(g[g.model == m].sort_values("fold").macro_f1_ev12.to_numpy(), ratio(g[g.model == m]))
               for m in sorted(set(g.model) - {"majority"})}
        above = sorted(m for m, v in mod.items() if v["ci95"][0] > bar)
        settings.append({"cell": cell, "strategy": s, "bar": bar, "models": mod, "gate_nb": above,
                         "gate_original": o["gate_models_above_baselines"]})
        for d in DEEP:
            for metric in ("macro_f1_ev12", "top1"):
                r = paired(folds, (cell, s, d), (cell, s, "rf"), metric)
                comps.append({"cell": cell, "strategy": s, "deep": d, "metric": metric, "gated_nb": bool(above), **r})
    fam = apply_holm([c for c in comps if c["gated_nb"]])
    return {"settings": settings, "comparisons": comps, "family_size": len(fam),
            "n_higher_holm": sum(c["significant_holm"] and c["mean"] > 0 for c in fam),
            "n_lower_holm": sum(c["significant_holm"] and c["mean"] < 0 for c in fam)}


def label_factor() -> dict:
    folds = pd.read_csv(ROOT / "results" / "experiments_dedup" / "fold_level.csv")
    comps = []
    for feature in ("eid", "template"):
        for classes in ("38", "12"):
            for s in "ab":
                for m in ("logreg", "rf"):
                    for lab in ("refined_drop", "refined_bg"):
                        for metric in ("top1_att", "macro_f1_ev12_att"):
                            r = paired(folds, (f"{feature}-{lab}-{classes}", s, m), (f"{feature}-orig-{classes}", s, m),
                                       metric)
                            comps.append({"feature": feature, "classes": classes, "strategy": s, "model": m,
                                          "labels": lab, "metric": metric, **r})
    apply_holm(comps)
    return {"comparisons": comps, "family_size": len(comps),
            "n_higher_holm": sum(c["significant_holm"] and c["mean"] > 0 for c in comps),
            "n_lower_holm": sum(c["significant_holm"] and c["mean"] < 0 for c in comps),
            "n_ci_excludes_zero_nb": sum(c["ci95"][0] > 0 or c["ci95"][1] < 0 for c in comps)}


def shortcut() -> dict:
    sc = json.load(open(ROOT / "results" / "diagnostics" / "shortcut_check.json"))
    items = []
    for s in "ab":
        st = sc[f"strategy_{s}"]
        f = [st["folds"][k] for k in sorted(st["folds"])]
        r = float(np.mean([x["n_test"] / (st["n"] - x["n_test"]) for x in f]))
        for m in ("logreg", "rf"):
            diff = [x[f"template_exe_masked|{m}"] - x[f"image_only|{m}"] for x in f]
            lift = [x[f"template_exe_masked|{m}|same"] - x["base_rate_same"] for x in f]
            items.append({"strategy": s, "model": m, "criterion": "i", **nb(diff, r),
                          "original": st["summary"][m]["criterion_i"]})
            items.append({"strategy": s, "model": m, "criterion": "ii", **nb(lift, r),
                          "original": st["summary"][m]["criterion_ii"]})
    apply_holm(items)
    passes = {}
    for s in "ab":
        for m in ("logreg", "rf"):
            two = [i for i in items if i["strategy"] == s and i["model"] == m]
            passes[f"{s}|{m}"] = all(i["significant_holm"] and i["mean"] > 0 for i in two)
    return {"items": items, "passes_holm": passes}


def main() -> None:
    out = {"phase7": phase7(), "label_factor": label_factor(), "shortcut": shortcut()}
    (ROOT / "results" / "diagnostics" / "reanalysis_nb_holm.json").write_text(json.dumps(out, indent=1),
                                                                              encoding="utf-8")
    p7 = out["phase7"]
    for st in p7["settings"]:
        print(f"{st['cell']:18s} {st['strategy']} gate original {st['gate_original']} -> NB {st['gate_nb']}")
    print("phase7 family", p7["family_size"], "higher", p7["n_higher_holm"], "lower", p7["n_lower_holm"])
    for c in p7["comparisons"]:
        if c["gated_nb"]:
            print(f"   {c['cell']} {c['strategy']} {c['deep']:11s} {c['metric']:13s} {c['mean']:+.3f} "
                  f"[{c['ci95'][0]:+.3f}, {c['ci95'][1]:+.3f}] p {c['p']:.3f} holm {c['p_holm']:.3f}")
    lf = out["label_factor"]
    print("L factor family", lf["family_size"], "higher", lf["n_higher_holm"], "lower", lf["n_lower_holm"],
          "NB CI excludes 0:", lf["n_ci_excludes_zero_nb"])
    for i in out["shortcut"]["items"]:
        print(f"shortcut {i['strategy']} {i['model']:6s} ({i['criterion']}) {i['mean']:+.3f} "
              f"[{i['ci95'][0]:+.3f}, {i['ci95'][1]:+.3f}] holm p {i['p_holm']:.4f} original {i['original']}")
    print("shortcut passes (Holm):", out["shortcut"]["passes_holm"])


if __name__ == "__main__":
    main()

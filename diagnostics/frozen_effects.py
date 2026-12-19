"""Effect sizes on the frozen five folds (docs/diagnostic_study_plan.md section 7, items 44, 45).

    <python with sklearn 1.6> -m diagnostics.frozen_effects

Item 44, frozen folds (Nadeau-Bengio): per setting and model, Evaluable Macro-F1 minus
max(random, majority), with 95% interval, and the multiple of the random expectation.
  sub-technique level: the eight phase-7 settings, all five models, leak-excluded
                       evaluation (results/experiments, the main table)
  parent level:        the eight p27 settings (orig and L1), LR and RF trained on parents
                       and the 38-class predictions collapsed to parents (deduplicated runs)
Item 45: template minus eid, original labels, deduplicated runs, 38 and 12 classes x two
strategies x LR and RF x {Evaluable-12 Macro-F1, Top-1}; Holm over the 16.
Output: results/diagnostics/frozen_effects.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

import diagnostics.parent_technique as pt
from experiments.stats import holm, nb

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"


def effect(x, bar, ratio, rnd):
    r = nb(np.asarray(x, float) - bar, ratio)
    return {"mean_f1": float(np.mean(x)), "effect_vs_bar": r, "times_random": float(np.mean(x) / rnd) if rnd > 0 else float("nan")}


def main() -> None:
    out = {"subtechnique": [], "parent": [], "features": []}
    le = pd.read_csv(RES / "experiments" / "fold_level_leak_excluded.csv")
    for st in json.loads((RES / "diagnostics" / "phase7_architecture.json").read_text(encoding="utf-8")):
        g = le[(le.cell == st["cell"]) & (le.strategy == st["strategy"])]
        ratio = float((g.n_test / g.n_train).groupby(g.fold).first().mean())
        bar = max(st["random_macro_f1_ev12"], st["majority_macro_f1_ev12"])
        models = {m: effect(g[g.model == m].sort_values("fold").macro_f1_ev12, bar, ratio, st["random_macro_f1_ev12"])
                  for m in ("logreg", "rf", "BiLSTM", "Transformer", "Mamba")}
        out["subtechnique"].append({"cell": st["cell"], "strategy": st["strategy"], "random": st["random_macro_f1_ev12"],
                                    "majority": st["majority_macro_f1_ev12"], "models": models,
                                    "gate_nb": any(v["effect_vs_bar"]["ci95"][0] > 0 for v in models.values())})
    ded = pd.read_csv(RES / "experiments_dedup" / "fold_level.csv")
    for labels, name in (("orig", "parent_technique.json"), ("refined_drop", "parent_technique_refined_drop.json")):
        d = json.loads((RES / "diagnostics" / name).read_text(encoding="utf-8"))
        for st in d["settings"]:
            if not st["cell"].endswith("p27"):
                continue
            feature = st["cell"].split("-")[0]
            s = st["strategy"]
            g = ded[(ded.cell == st["cell"]) & (ded.strategy == s)]
            ratio = st["nb_ratio"]
            bar = max(st["random_macro_f1_ev"], st["majority_macro_f1_ev"])
            models = {}
            for m in ("logreg", "rf"):
                models[m] = effect(g[g.model == m].sort_values("fold").macro_f1_ev12, bar, ratio, st["random_macro_f1_ev"])
                space = json.load(open(next(iter(sorted((pt.DEDUP / st["cell"] / f"strategy_{s}" / m).glob("seed*/fold_0.json"))))))["label_space"]
                coll, _ = pt.collapsed_fold_level(feature, labels, s, m, space)
                models[f"{m}_collapsed"] = effect(coll.sort_index().macro_f1_ev12, bar, ratio, st["random_macro_f1_ev"])
            out["parent"].append({"labels": labels, "cell": st["cell"], "strategy": s, "random": st["random_macro_f1_ev"],
                                  "majority": st["majority_macro_f1_ev"], "models": models,
                                  "gate_direct": any(models[m]["effect_vs_bar"]["ci95"][0] > 0 for m in ("logreg", "rf")),
                                  "gate_collapsed": any(models[m]["effect_vs_bar"]["ci95"][0] > 0 for m in ("logreg_collapsed", "rf_collapsed"))})
    items = []
    for classes in ("38", "12"):
        for s in "ab":
            for m in ("logreg", "rf"):
                t = ded[(ded.cell == f"template-orig-{classes}") & (ded.strategy == s) & (ded.model == m)].set_index("fold").sort_index()
                e = ded[(ded.cell == f"eid-orig-{classes}") & (ded.strategy == s) & (ded.model == m)].set_index("fold").sort_index()
                ratio = float((t.n_test / t.n_train).mean())
                for metric in ("macro_f1_ev12", "top1"):
                    items.append({"classes": classes, "strategy": s, "model": m, "metric": metric,
                                  "template_mean": float(t[metric].mean()), "eid_mean": float(e[metric].mean()),
                                  **nb((t[metric] - e[metric]).to_numpy(), ratio)})
    for i, ph in zip(items, holm([i["p"] for i in items])):
        i["p_holm"] = ph
        i["significant_holm"] = bool(ph < 0.05)
    out["features"] = items
    (RES / "diagnostics" / "frozen_effects.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    for st in out["subtechnique"]:
        print("SUB", st["cell"], st["strategy"], "gate", st["gate_nb"], " ".join(
            f"{m} {v['effect_vs_bar']['mean']:+.3f}[{v['effect_vs_bar']['ci95'][0]:+.3f},{v['effect_vs_bar']['ci95'][1]:+.3f}] x{v['times_random']:.1f}"
            for m, v in st["models"].items()))
    for st in out["parent"]:
        print("PAR", st["labels"], st["cell"], st["strategy"], "gate", st["gate_direct"], "coll", st["gate_collapsed"], " ".join(
            f"{m} {v['effect_vs_bar']['mean']:+.3f}[{v['effect_vs_bar']['ci95'][0]:+.3f},{v['effect_vs_bar']['ci95'][1]:+.3f}] x{v['times_random']:.1f}"
            for m, v in st["models"].items()))
    for i in items:
        print("FEAT", i["classes"], i["strategy"], i["model"], i["metric"], f"{i['mean']:+.3f}", [round(v, 3) for v in i["ci95"]],
              round(i["p_holm"], 3), i["significant_holm"])


if __name__ == "__main__":
    main()

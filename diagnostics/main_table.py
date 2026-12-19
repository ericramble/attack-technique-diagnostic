"""Unified result tables (docs/diagnostic_study_plan.md section 7, item 36).

    python -m diagnostics.main_table

One evaluation for the main table: every model of results/experiments with the leaked test
sequences excluded (item 21; the deep models were not retrained after deduplication).
Retraining on deduplicated data (results/experiments_dedup, logistic regression and random
forest) is a robustness check. The published second-stage models are a third, separate
source and only appear in the correction table. All values are read from the source
files; nothing is typed in.

Sources
  results/experiments/summary_leak_excluded.json   main table (mean and SD over 5 folds)
  results/diagnostics/phase7_architecture.json      random and majority baselines (same folds)
  results/experiments_dedup/summary.json             robustness check
  results/diagnostics/duplicate_impact.json          published models, as published and leak-excluded
Output: results/diagnostics/main_table.json and results/diagnostics/main_table.md
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
SETTINGS = [(f, c, s) for f in ("eid", "template") for c in ("38", "12") for s in ("a", "b")]
MODELS = ["logreg", "rf", "BiLSTM", "Transformer", "Mamba"]
NAMES = {"logreg": "LR", "rf": "RF", "BiLSTM": "BiLSTM", "Transformer": "Transformer", "Mamba": "Mamba"}
FEAT = {"eid": "現行", "template": "樣板"}
METRICS = {"macro_f1_ev12": "Evaluable-12 Macro-F1", "top1": "Top-1"}


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def main() -> None:
    le = load(RES / "experiments" / "summary_leak_excluded.json")["cells"]
    dd = load(RES / "experiments_dedup" / "summary.json")["cells"]
    base = {(x["cell"], x["strategy"]): x for x in load(RES / "diagnostics" / "phase7_architecture.json")}
    pub = {r["run"]: r for r in load(RES / "diagnostics" / "duplicate_impact.json")["runs"] if r["run"].startswith("published")}

    out = {"main_leak_excluded": [], "robustness_dedup": [], "published_correction": [], "notes": {}}
    for f, c, s in SETTINGS:
        cell, key = f"{f}-orig-{c}", f"strategy_{s}"
        b = base[(cell, s)]
        row = {"feature": f, "classes": c, "strategy": s,
               "random": {"macro_f1_ev12": b["random_macro_f1_ev12"], "top1": b["random_top1"]},
               "majority": {"macro_f1_ev12": b["majority_macro_f1_ev12"], "top1": b["majority_top1"]}}
        for m in MODELS:
            v = le[cell][key][m]
            row[m] = {k: {"mean": v[k][0], "sd": v[k][1], "n_folds": v[k][2]} for k in METRICS}
        out["main_leak_excluded"].append(row)
        for m in ("logreg", "rf"):
            for k in METRICS:
                a, d = le[cell][key][m][k][0], dd[cell][key][m][k][0]
                out["robustness_dedup"].append({"feature": f, "classes": c, "strategy": s, "model": m, "metric": k,
                                                "leak_excluded": a, "dedup_retrained": d, "diff": d - a})
    for s in ("A", "B"):
        for m in ("BiLSTM", "Transformer", "Mamba"):
            r = pub[f"published_{s}_{m}"]
            out["published_correction"].append({"strategy": s, "model": m, "n_leaked_test_sequences": r["n_leaked"],
                                                "macro_f1_ev12_published": r["f1_ev12"], "macro_f1_ev12_leak_excluded": r["f1_ev12_dedup"],
                                                "top1_published": r["top1"], "top1_leak_excluded": r["top1_dedup"]})

    best = max(((row[m]["macro_f1_ev12"]["mean"], m, row) for row in out["main_leak_excluded"] for m in MODELS), key=lambda t: t[0])
    best_dd = max(out["robustness_dedup"], key=lambda r: r["dedup_retrained"] if r["metric"] == "macro_f1_ev12" else -1)
    diffs = [r["diff"] for r in out["robustness_dedup"] if r["metric"] == "macro_f1_ev12"]
    mamba_main = next(r for r in out["main_leak_excluded"] if (r["feature"], r["classes"], r["strategy"]) == ("eid", "38", "a"))["Mamba"]
    mamba_pub = next(r for r in out["published_correction"] if (r["strategy"], r["model"]) == ("A", "Mamba"))
    out["notes"] = {
        "best_main": {"value": best[0], "model": best[1], "feature": best[2]["feature"], "classes": best[2]["classes"], "strategy": best[2]["strategy"]},
        "best_dedup": {"value": best_dd["dedup_retrained"], "model": best_dd["model"], "feature": best_dd["feature"],
                       "classes": best_dd["classes"], "strategy": best_dd["strategy"], "same_cell_leak_excluded": best_dd["leak_excluded"]},
        "dedup_minus_leak_excluded_f1_range": [min(diffs), max(diffs)],
        "mamba_a_eid_38": {"diagnostic_runs_leak_excluded": mamba_main["macro_f1_ev12"]["mean"],
                           "published_model_leak_excluded": mamba_pub["macro_f1_ev12_leak_excluded"],
                           "why_different": "diagnostic runs: 3 seeds x 5 folds retrained in this study; published: the single published model per fold (epoch 80)"}}
    (RES / "diagnostics" / "main_table.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")

    L = ["# 結果主表 (由 `diagnostics/main_table.py` 從來源檔產生，請勿手改)", ""]
    for k, title in METRICS.items():
        L += [f"## 主表：{title} (排除洩漏，五折平均 (標準差))", "",
              "| 特徵 | 類別 | 策略 | 隨機 | 多數 | " + " | ".join(NAMES[m] for m in MODELS) + " |",
              "|---|---|---|---|---|" + "---|" * len(MODELS)]
        for row in out["main_leak_excluded"]:
            cells = [f"{row[m][k]['mean']:.3f} ({row[m][k]['sd']:.3f})" for m in MODELS]
            L.append(f"| {FEAT[row['feature']]} | {row['classes']} | {row['strategy'].upper()} | {row['random'][k]:.3f} | "
                     f"{row['majority'][k]:.3f} | " + " | ".join(cells) + " |")
        L.append("")
    L += ["註：深度模型 (BiLSTM、Transformer、Mamba) 的樣板特徵格子在技術編號遮罩 (分析計畫第 47、53 點) 之前訓練，未重跑；"
          "受影響的序列占 A 0.34%、B 0.37%。簡單模型為遮罩後的結果。", ""]
    L += ["## 穩健性檢查：去重後重訓 (LR、RF) 與排除洩漏的差異 (Evaluable-12 Macro-F1)", "",
          "| 特徵 | 類別 | 策略 | 模型 | 排除洩漏 | 去重重訓 | 差 |", "|---|---|---|---|---|---|---|"]
    for r in out["robustness_dedup"]:
        if r["metric"] == "macro_f1_ev12":
            L.append(f"| {FEAT[r['feature']]} | {r['classes']} | {r['strategy'].upper()} | {NAMES[r['model']]} | "
                     f"{r['leak_excluded']:.3f} | {r['dedup_retrained']:.3f} | {(round(r['diff'], 3) + 0.0):+.3f} |")
    L += ["", "## 已發表模型的更正 (現行特徵、38 類；與主表是不同的模型)", "",
          "| 策略 | 模型 | 排除的洩漏測試序列 | Macro-F1 已發表 | Macro-F1 排除洩漏 | Top-1 已發表 | Top-1 排除洩漏 |",
          "|---|---|---|---|---|---|---|"]
    for r in out["published_correction"]:
        L.append(f"| {r['strategy']} | {r['model']} | {int(r['n_leaked_test_sequences'])} | {r['macro_f1_ev12_published']:.3f} | "
                 f"{r['macro_f1_ev12_leak_excluded']:.3f} | {r['top1_published']:.3f} | {r['top1_leak_excluded']:.3f} |")
    n = out["notes"]
    L += ["", "## 數字對照", "",
          f"- 主表最佳值：{n['best_main']['value']:.3f} ({FEAT[n['best_main']['feature']]}特徵、{n['best_main']['classes']} 類、"
          f"{n['best_main']['strategy'].upper()} 策略、{NAMES[n['best_main']['model']]})。",
          f"- 去重重訓的最佳值 {n['best_dedup']['value']:.3f} ({FEAT[n['best_dedup']['feature']]}特徵、{n['best_dedup']['classes']} 類、"
          f"{n['best_dedup']['strategy'].upper()} 策略、{NAMES[n['best_dedup']['model']]}) 屬穩健性檢查，同一格在主表為 {n['best_dedup']['same_cell_leak_excluded']:.3f}。"
          f"兩種做法的 Macro-F1 差在 {n['dedup_minus_leak_excluded_f1_range'][0]:+.3f} 到 {n['dedup_minus_leak_excluded_f1_range'][1]:+.3f} 之間。",
          f"- Mamba，A 策略，現行特徵 38 類：主表 {n['mamba_a_eid_38']['diagnostic_runs_leak_excluded']:.3f} 是本研究重訓的模型 "
          f"(3 個種子 × 5 折)；{n['mamba_a_eid_38']['published_model_leak_excluded']:.3f} 是已發表的模型排除洩漏後的值，只用於更正表。"]
    (RES / "diagnostics" / "main_table.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()

"""Data figures of the diagnostic-study manuscript, drawn from result files (no generative AI).

Run from the repository root:  python paper/diagnostic/make_figures.py
Writes paper/diagnostic/generated/fig_random_split.pdf and fig_gate_effects.pdf.
Colors: categorical slots 1 (blue) and 2 (orange) of the validated default palette of the
dataviz guide; every color distinction is doubled by marker shape and the legend.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "results" / "diagnostics"
OUT = Path(__file__).resolve().parent / "generated"
BLUE, ORANGE, GRID, INK, INK2 = "#257de0", "#f47230", "#d9d9d9", "#1f1f1f", "#5c5c5c"
FEAT = {"eid": "EID", "template": "Template"}
MODEL = {"logreg": "LR", "rf": "RF"}

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.edgecolor": INK2,
                     "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK, "pdf.fonttype": 42})


def J(name):
    return json.loads((RES / name).read_text(encoding="utf-8"))


def style(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)


def fig_random_split():
    rows = []
    for f, lab in (("random_split.json", "Original"), ("random_split_refined_drop.json", "Refined (L1)")):
        for x in J(f)["summary"]:
            feature, _, classes = x["cell"].split("-")
            lvl = "27 parents" if classes.startswith("p") else "38 sub-tech."
            rows.append((f"{lab}, {lvl}, {FEAT[feature]}, {x['strategy'].upper()}, {MODEL[x['model']]}",
                         x["file_macro_f1_ev"], x["random_macro_f1_ev"]))
    rows.sort(key=lambda r: r[2] / r[1])
    fig, ax = plt.subplots(figsize=(6.3, 6.2))
    for i, (name, f, r) in enumerate(rows):
        ax.plot([f, r], [i, i], color=GRID, linewidth=2, zorder=1, solid_capstyle="round")
        ax.scatter(f, i, s=30, color=BLUE, marker="o", edgecolor="white", linewidth=1, zorder=3)
        ax.scatter(r, i, s=34, color=ORANGE, marker="D", edgecolor="white", linewidth=1, zorder=3)
        ax.text(0.372, i, f"{r / f:.1f}×", va="center", ha="left", color=INK, fontsize=7.5)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows], fontsize=7)
    ax.set_xlim(0, 0.40)
    ax.set_ylim(-0.8, len(rows) - 0.2)
    ax.set_xlabel("Macro-F1 over evaluable classes (mean of five folds)")
    ax.text(0.372, len(rows) - 0.3, "ratio", ha="left", va="bottom", color=INK2, fontsize=7.5)
    ax.scatter([], [], s=30, color=BLUE, marker="o", label="Grouped by recording (file)")
    ax.scatter([], [], s=34, color=ORANGE, marker="D", label="Random sequence split")
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, frameon=False, fontsize=7.5)
    style(ax)
    fig.tight_layout()
    fig.savefig(OUT / "fig_random_split.pdf")
    fig.savefig(OUT / "fig_random_split.png", dpi=200)
    plt.close(fig)


def fig_gate_effects():
    rc = J("repeated_cv.json")
    rows = []
    for g in rc["gates"]:
        feature, labels, classes = g["cell"].split("-")
        models = {k: v for k, v in g["models"].items() if not k.endswith("_collapsed")}
        k, m = max(models.items(), key=lambda kv: kv[1]["effect_vs_bar"]["mean"])
        lab = "L1" if labels == "refined_drop" else "orig."
        lvl = "parent" if g["level"] == "parent" else "sub"
        name = f"{lvl}, {classes.replace('p', '')} cl., {lab}, {FEAT[feature]}, {g['strategy'].upper()} ({MODEL[k]})"
        rows.append((g["level"], name, m["effect_vs_bar"]["mean"], *m["effect_vs_bar"]["ci95"], g["gate_passed"]))
    rows.sort(key=lambda r: (r[0] != "subtechnique", r[2]))
    fig, ax = plt.subplots(figsize=(6.3, 4.6))
    for i, (level, name, mean, lo, hi, passed) in enumerate(rows):
        c, mk = (BLUE, "o") if level == "subtechnique" else (ORANGE, "D")
        ax.plot([lo, hi], [i, i], color=c, linewidth=2, solid_capstyle="round", zorder=2)
        ax.scatter(mean, i, s=34, color=c if passed else "white", edgecolor=c, linewidth=1.5, marker=mk, zorder=3)
    ax.axvline(0, color=INK2, linewidth=0.8)
    ax.set_yticks(range(len(rows)), [r[1] for r in rows], fontsize=7)
    ax.set_xlabel("Macro-F1 minus best baseline (95% CI)")
    ax.scatter([], [], s=34, color=BLUE, marker="o", label="Sub-technique level")
    ax.scatter([], [], s=34, color=ORANGE, marker="D", label="Parent level (direct training)")
    ax.scatter([], [], s=34, color="white", edgecolor=INK2, linewidth=1.5, marker="o", label="Open: gate not passed")
    ax.legend(loc="lower left", bbox_to_anchor=(-0.5, 1.0), ncol=3, frameon=False, fontsize=7.5)
    style(ax)
    fig.tight_layout()
    fig.savefig(OUT / "fig_gate_effects.pdf")
    fig.savefig(OUT / "fig_gate_effects.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    fig_random_split()
    fig_gate_effects()
    print("figures written to", OUT.relative_to(ROOT))

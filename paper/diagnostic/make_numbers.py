"""Generate every number and data table of the diagnostic-study manuscript from result files.

Output (all under paper/diagnostic/generated/, do not edit by hand):
  numbers.tex      one \newcommand per number used in the prose, each with its source
  tab_*.tex        tables
  numbers.json     the same values, for the audit script (check_numbers.py)

Run from the repository root:  python paper/diagnostic/make_numbers.py
Sources: results/diagnostics/*.json (analysis plan items 19-63, docs/diagnostic_study_plan.md),
the frozen data cells (experiments.data) and build/template_v1_unmasked (item 53).
"""
from __future__ import annotations

import csv
import json
import pickle
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiments import config as C          # noqa: E402
from experiments import data as D            # noqa: E402

RES = ROOT / "results" / "diagnostics"
OUT = Path(__file__).resolve().parent / "generated"
DATA_ROOT = ROOT / "data" / "processed"


def J(rel: str):
    return json.loads((RES / rel).read_text(encoding="utf-8"))


# ------------------------------------------------------------------ formatting
def num(x: float, d: int = 3) -> str:
    s = f"{abs(x):.{d}f}"
    return f"$-${s}" if x < 0 else s          # keep the sign of a negative bound that rounds to zero


def sgn(x: float, d: int = 3) -> str:
    return ("+" if x >= 0 else "") + num(x, d)


def pct(x: float, d: int = 1) -> str:
    return f"{100 * x:.{d}f}"


def intc(n) -> str:
    return f"{int(round(n)):,}"


def rng(lo: str, hi: str) -> str:
    return f"{lo}--{hi}"


MACROS: list[tuple[str, str, str]] = []
VALUES: dict[str, str] = {}


def put(name: str, value: str, source: str) -> None:
    if not name.isalpha():
        raise ValueError(f"macro name must be letters only: {name}")
    if name in VALUES:
        raise ValueError(f"duplicate macro {name}")
    MACROS.append((name, value, source))
    VALUES[name] = value


FEAT = {"eid": "EID", "template": "Template"}
LAB = {"orig": "Original", "refined_drop": "Refined (L1)"}


def cell_parts(cell: str):
    feature, labels, classes = cell.split("-")
    return feature, labels, classes


# ================================================================== data
def data_numbers():
    src = "experiments.data.load_cell"
    counts = {}
    for s in "ab":
        for lab in ("orig", "refined_drop"):
            for dd in (False, True):
                c = D.load_cell("template", lab, "38", s, DATA_ROOT, dedup=dd)
                counts[(s, lab, dd)] = c
    a = counts[("a", "orig", False)]
    a_dd = counts[("a", "orig", True)]
    put("nFiles", intc(len(set(a.files))), src)
    put("nFilesDedup", intc(len(set(a_dd.files))), src + " (dedup)")
    put("nTechniques", intc(len(set(a.labels))), src)
    put("nEvaluable", intc(len(a.evaluable)), "tests/fixtures/stage2_file_folds.json evaluable_techniques")
    files_per_tech = Counter()
    seen = set()
    for f, lab in zip(a_dd.files, a_dd.labels):
        if f not in seen:
            seen.add(f)
            files_per_tech[lab] += 1
    dist = Counter(files_per_tech.values())
    put("nSingleSource", intc(dist[1]), src + " (dedup; techniques with one source file)")
    put("nEvalTwoFiles", intc(dist[2]), src + " (dedup; evaluable techniques with exactly two files)")
    put("maxFilesPerTech", intc(max(files_per_tech.values())), src + " (dedup)")
    for s, S in (("a", "A"), ("b", "B")):
        put(f"nSeq{S}", intc(len(counts[(s, 'orig', False)].seq_ids)), src)
        put(f"nSeq{S}Dedup", intc(len(counts[(s, 'orig', True)].seq_ids)), src + " (dedup)")
        put(f"nAttack{S}", intc(len(counts[(s, 'refined_drop', False)].seq_ids)), src + " (refined_drop)")
        put(f"nAttack{S}Dedup", intc(len(counts[(s, 'refined_drop', True)].seq_ids)), src + " (refined_drop, dedup)")
    put("nParents", intc(len({C.parent(t) for t in a.labels})), "experiments.config.parent")
    put("nParentsEval", intc(len(C.EVALUABLE_PARENTS)), "experiments.config.EVALUABLE_PARENTS")
    put("nTools", intc(len({Path(f).name.split('_')[0] for f in a_dd.files})), "first token of the file name (item 20)")

    # technique table (appendix)
    av = J("attack_version.json")
    status = {t["id"]: t for t in av["technique_status"]}
    seqs = {}
    for s in "ab":
        for lab in ("orig", "refined_drop"):
            seqs[(s, lab)] = Counter(counts[(s, lab, True)].labels)
    rows = []
    for t in sorted(files_per_tech, key=lambda x: (-files_per_tech[x], x)):
        st = status[t]
        name = st["name"].replace("&", r"\&")
        if st["state"] != "current":
            name += rf" (revoked; now {st['revoked_by']})"
        rows.append(f"{t} & {name} & {files_per_tech[t]} & {'yes' if t in a.evaluable else ''} & "
                    f"{seqs[('a','orig')][t]} & {seqs[('b','orig')][t]} & "
                    f"{seqs[('a','refined_drop')][t]} & {seqs[('b','refined_drop')][t]} \\\\")
    write_table("tab_techniques.tex", [
        r"\begin{tabular}{llrcrrrr}", r"\toprule",
        r" & & & & \multicolumn{2}{c}{Original} & \multicolumn{2}{c}{Refined (L1)} \\",
        r"\cmidrule(lr){5-6}\cmidrule(lr){7-8}",
        r"ID & Name (ATT\&CK v19) & Files & Evaluable & A & B & A & B \\", r"\midrule",
        *rows, r"\bottomrule", r"\end{tabular}"])

    # duplicates and leakage
    di = J("duplicate_impact.json")
    put("nDuplicatePairs", intc(len(di["pairs"])), "duplicate_impact.json pairs")
    leaked = {r["strategy"]: r["n_leaked"] for r in di["runs"] if r["run"] == "eid-orig-38|BiLSTM"}
    tests = {r["strategy"]: r["n_test"] for r in di["runs"] if r["run"] == "eid-orig-38|BiLSTM"}
    put("nLeakedA", intc(leaked["a"]), "duplicate_impact.json runs eid-orig-38|BiLSTM n_leaked")
    put("nLeakedB", intc(leaked["b"]), "duplicate_impact.json runs eid-orig-38|BiLSTM n_leaked")
    put("pctLeakedA", pct(leaked["a"] / len(counts[("a", "orig", False)].seq_ids)),
        "n_leaked / all Strategy A sequences")
    mt = J("main_table.json")
    pub_lines = [r"\begin{tabular}{llrrrrr}", r"\toprule",
                 r" & & & \multicolumn{2}{c}{Macro-F1} & \multicolumn{2}{c}{Top-1} \\",
                 r"\cmidrule(lr){4-5}\cmidrule(lr){6-7}",
                 r"Strat. & Model & Leaked test seq. & Released & Leak-excluded & Released & Leak-excluded \\", r"\midrule"]
    for r in mt["published_correction"]:
        pub_lines.append(f"{r['strategy']} & {r['model']} & {intc(r['n_leaked_test_sequences'])} & "
                         f"{num(r['macro_f1_ev12_published'])} & {num(r['macro_f1_ev12_leak_excluded'])} & "
                         f"{num(r['top1_published'])} & {num(r['top1_leak_excluded'])} \\\\")
    write_table("tab_published.tex", pub_lines + [r"\bottomrule", r"\end{tabular}"])
    for r in mt["published_correction"]:
        key = f"pub{r['strategy']}{r['model']}"
        put(key + "Before", num(r["macro_f1_ev12_published"]), "main_table.json published_correction")
        put(key + "After", num(r["macro_f1_ev12_leak_excluded"]), "main_table.json published_correction")

    # discriminability
    d5 = J("phase5_discriminability.json")
    put("collideEidA", pct(d5["strategy_a/eid/38"]["share_sequences_shared_with_another_technique"]),
        "phase5_discriminability.json strategy_a/eid/38")
    put("collideTplA", pct(d5["strategy_a/template/38"]["share_sequences_shared_with_another_technique"]),
        "phase5_discriminability.json strategy_a/template/38")
    put("collideEidB", pct(d5["strategy_b/eid/38"]["share_sequences_shared_with_another_technique"]),
        "phase5_discriminability.json strategy_b/eid/38")
    put("collideTplB", pct(d5["strategy_b/template/38"]["share_sequences_shared_with_another_technique"]),
        "phase5_discriminability.json strategy_b/template/38")
    put("vocabEidA", intc(d5["strategy_a/eid/38"]["distinct_tokens"]), "phase5_discriminability.json")
    put("vocabTplA", intc(d5["strategy_a/template/38"]["distinct_tokens"]), "phase5_discriminability.json")
    put("vocabEidB", intc(d5["strategy_b/eid/38"]["distinct_tokens"]), "phase5_discriminability.json")
    put("vocabTplB", intc(d5["strategy_b/template/38"]["distinct_tokens"]), "phase5_discriminability.json")
    ut = J("unseen_templates.json")["strategies"]
    put("unseenShareA", pct(ut["a"]["unseen_share"]), "unseen_templates.json strategies.a.unseen_share")
    put("unseenShareB", pct(ut["b"]["unseen_share"]), "unseen_templates.json strategies.b.unseen_share")
    single = {s: sum(x["count"] for x in ut[s]["top50"] if x["n_files"] == 1) / sum(x["count"] for x in ut[s]["top50"])
              for s in "ab"}
    put("unseenSingleFileA", pct(single["a"], 0), "unseen_templates.json top50 (count share with n_files == 1)")
    put("unseenSingleFileB", pct(single["b"], 0), "unseen_templates.json top50 (count share with n_files == 1)")

    # technique-ID residue (item 53): masked vs unmasked template sequences
    changed = {}
    for s in "ab":
        old = pickle.load(open(ROOT / "build" / "template_v1_unmasked" / f"strategy_{s}.pkl", "rb"))
        new = pickle.load(open(ROOT / "data" / "variants" / "template" / f"strategy_{s}.pkl", "rb"))
        assert [o["seq_id"] for o in old] == [n["seq_id"] for n in new]
        changed[s] = (sum(o["tokens"] != n["tokens"] for o, n in zip(old, new)), len(new))
    put("tidChangedA", intc(changed["a"][0]), "build/template_v1_unmasked vs data/variants/template")
    put("tidChangedB", intc(changed["b"][0]), "build/template_v1_unmasked vs data/variants/template")
    put("tidChangedPctA", pct(changed["a"][0] / changed["a"][1], 2), "same")
    put("tidChangedPctB", pct(changed["b"][0] / changed["b"][1], 2), "same")
    tr = J("tid_residue.json")
    put("tidAfterMask", intc(sum(x["n_with_tid"] for x in tr["results"])), "tid_residue.json (after masking)")

    # ATT&CK v19
    cur = sum(t["state"] == "current" for t in av["technique_status"])
    put("nCurrentVNineteen", intc(cur), "attack_version.json technique_status")
    put("nTacticsVNineteen", intc(len(av["tactics_v19"])), "attack_version.json tactics_v19")
    v20 = J("attack_version_v20_1.json")
    put("nCurrentVTwenty", intc(sum(t["state"] == "current" for t in v20["technique_status"])), "attack_version_v20_1.json")
    put("vTwentyModified", v20["stix"]["modified"][:10], "attack_version_v20_1.json stix.modified")
    put("vNineteenModified", av["stix"]["modified"][:10], "attack_version.json stix.modified")
    old = {t["id"]: t for t in av["technique_status"]}
    put("nDiffVNineteenVTwenty", intc(sum(old[t["id"]] != t for t in v20["technique_status"])),
        "attack_version.json vs attack_version_v20_1.json technique_status")
    hits = [x["tactic_hit"] for x in av["tactic_collapse"]]
    rnd = [x["tactic_random"] for x in av["tactic_collapse"]]
    put("tacticHitRange", rng(num(min(hits), 2), num(max(hits), 2)), "attack_version.json tactic_collapse")
    put("tacticRandomRange", rng(num(min(rnd), 2), num(max(rnd), 2)), "attack_version.json tactic_collapse")


# ================================================================== labels
def label_numbers():
    au = J("label_audit/audit_summary.json")
    put("nAuditSample", intc(au["n_judged"]), "audit_summary.json n_judged")
    put("aiUnrelatedUnweighted", pct(au["overall_unweighted"]["無關"]["share"]), "audit_summary.json")
    put("aiUnrelatedWeighted", pct(au["overall_weighted_to_strategy_A"]["無關"]), "audit_summary.json")
    ag = au["agreement"]
    put("nDoubleRated", intc(ag["n"]), "audit_summary.json agreement.n")
    put("kappaAiMemberOne", num(ag["kappa_binary_unrelated"]), "audit_summary.json agreement")
    put("kappaAiMemberOneLo", num(ag["kappa_binary_unrelated_bootstrap95"][0]), "audit_summary.json agreement")
    put("kappaAiMemberOneHi", num(ag["kappa_binary_unrelated_bootstrap95"][1]), "audit_summary.json agreement")
    put("kappaAiMemberOneRelated", num(ag["exploratory_not_preregistered"]["kappa_binary_related"]),
        "audit_summary.json agreement.exploratory_not_preregistered")
    tr = J("label_audit/third_rater_summary.json")
    hh = tr["human1_vs_human2"]
    put("kappaMembers", num(hh["kappa_binary_unrelated"]), "third_rater_summary.json human1_vs_human2")
    put("kappaMembersLo", num(hh["kappa_binary_unrelated_bootstrap95"][0]), "third_rater_summary.json")
    put("kappaMembersHi", num(hh["kappa_binary_unrelated_bootstrap95"][1]), "third_rater_summary.json")
    put("kappaMembersRelated", num(hh["kappa_binary_related"]), "third_rater_summary.json")
    put("kappaMembersFour", num(hh["kappa_4cat"]), "third_rater_summary.json")
    put("nMemberDisagree", intc(round(hh["n"] * (1 - hh["agreement_binary_unrelated"]))),
        "third_rater_summary.json (binary disagreements)")
    put("kappaAiMemberTwo", num(tr["ai_assisted_first_vs_human2_descriptive"]["kappa_binary_unrelated"]),
        "third_rater_summary.json ai_assisted_first_vs_human2_descriptive")
    cs = J("label_audit/consensus_summary.json")
    put("nDisagreeFour", intc(cs["n_disagreements"]), "consensus_summary.json n_disagreements")
    put("nAuthorDecided", intc(cs["n_author_decided"]), "consensus_summary.json n_author_decided")
    un = cs["consensus"]["unweighted"]["無關"]
    put("consUnrelatedN", intc(un["n"]), "consensus_summary.json consensus.unweighted.無關")
    put("consUnrelated", pct(un["share"]), "consensus_summary.json")
    put("consUnrelatedLo", pct(un["wilson95"][0]), "consensus_summary.json")
    put("consUnrelatedHi", pct(un["wilson95"][1]), "consensus_summary.json")
    put("consUnrelatedWeighted", pct(cs["consensus"]["weighted_to_strategy_A"]["無關"]), "consensus_summary.json")
    rel = cs["consensus"]["unweighted"]["相關"]
    put("consRelatedN", intc(rel["n"]), "consensus_summary.json consensus.unweighted.相關")
    put("consRelated", pct(rel["share"]), "consensus_summary.json")
    put("consRelatedLo", pct(rel["wilson95"][0]), "consensus_summary.json")
    put("consRelatedHi", pct(rel["wilson95"][1]), "consensus_summary.json")
    put("consPossiblyN", intc(cs["consensus"]["unweighted"]["可能相關"]["n"]), "consensus_summary.json")
    put("consCannotN", intc(cs["consensus"]["unweighted"]["無法判斷"]["n"]), "consensus_summary.json")
    m1 = cs["member1"]["unweighted"]["無關"]
    put("memOneUnrelatedN", intc(m1["n"]), "consensus_summary.json member1")
    put("memOneUnrelated", pct(m1["share"]), "consensus_summary.json member1")
    put("memOneUnrelatedLo", pct(m1["wilson95"][0]), "consensus_summary.json member1")
    put("memOneUnrelatedHi", pct(m1["wilson95"][1]), "consensus_summary.json member1")
    put("memOneUnrelatedWeighted", pct(cs["member1"]["weighted_to_strategy_A"]["無關"]), "consensus_summary.json")
    tw = cs["consensus_changes"].get("可能相關|無關->無關", 0)
    put("consTimeOnlyToUnrelated", intc(tw), "consensus_summary.json consensus_changes")

    # label audit table
    def row(name, d, w):
        u = d["無關"]
        return (f"{name} & {intc(u['n'])}/40 & {pct(u['share'])} & [{pct(u['wilson95'][0])}, {pct(u['wilson95'][1])}] & "
                f"{pct(w)} \\\\")
    write_table("tab_audit.tex", [
        r"\begin{tabular}{lrrcr}", r"\toprule",
        r"Rater & Unrelated & \% & Wilson 95\% CI & Weighted \% \\", r"\midrule",
        row("Lab member 1", cs["member1"]["unweighted"], cs["member1"]["weighted_to_strategy_A"]["無關"]),
        row("Lab member 2", cs["member2"]["unweighted"], cs["member2"]["weighted_to_strategy_A"]["無關"]),
        row("Consensus (primary)", cs["consensus"]["unweighted"], cs["consensus"]["weighted_to_strategy_A"]["無關"]),
        r"\bottomrule", r"\end{tabular}"])

    # sensitivity to the 3 author-decided rows (plan item 66)
    se = J("label_audit/consensus_sensitivity.json")
    lo, hi = se["range_all_combinations"]["min"], se["range_all_combinations"]["max"]
    put("sensUnrelLoN", intc(lo["n_unrelated"]), "consensus_sensitivity.json range min")
    put("sensUnrelHiN", intc(hi["n_unrelated"]), "consensus_sensitivity.json range max")
    put("sensUnrelLo", pct(lo["share"]), "consensus_sensitivity.json range min")
    put("sensUnrelHi", pct(hi["share"]), "consensus_sensitivity.json range max")
    put("sensUnrelWLo", pct(lo["weighted_to_strategy_A"]), "consensus_sensitivity.json range min weighted")
    put("sensUnrelWHi", pct(hi["weighted_to_strategy_A"]), "consensus_sensitivity.json range max weighted")
    put("sensUnrelWilsonLo", pct(lo["wilson95"][0]), "consensus_sensitivity.json range min Wilson lower")
    put("sensUnrelWilsonHi", pct(hi["wilson95"][1]), "consensus_sensitivity.json range max Wilson upper")
    put("sensMemberOneN", intc(se["decided_rows_from_member1"]["n_unrelated"]), "consensus_sensitivity.json member1 rows")
    assert se["consensus_equals_member2_on_all_disagreements"]
    dec = se["author_decided_labels"]
    put("nDecidedUnrelated", intc(sum(v["consensus"] == "無關" for v in dec.values())), "consensus_sensitivity.json")

    # refinement
    lr = J("label_refine_report.json")
    put("keptPctA", pct(lr["strategy_a"]["kept_share"]), "label_refine_report.json strategy_a.kept_share")
    put("keptPctB", pct(lr["strategy_b"]["kept_share"]), "label_refine_report.json strategy_b.kept_share")
    put("nTimeWindowB", intc(lr["strategy_b"]["n_time_window_sequences"]), "label_refine_report.json")
    put("pidAttribB", pct(lr["strategy_b"]["time_window_event_attribution_rate"]), "label_refine_report.json")
    noanchor = sum(1 for f in lr["files"].values() if not f["anchors"])
    put("nNoAnchor", intc(noanchor), "label_refine_report.json files with no anchor")
    lv = J("label_refine_validation.json")["human_second_rater"]
    p = lv["primary_related_or_possibly"]
    put("refPrecisionTP", intc(p["tp"]), "label_refine_validation.json human_second_rater")
    put("refPrecisionDen", intc(p["tp"] + p["fp"]), "label_refine_validation.json")
    put("refRecallDen", intc(p["tp"] + p["fn"]), "label_refine_validation.json")
    put("refRecall", num(p["recall"], 2), "label_refine_validation.json")
    put("refPrecisionLo", num(p["precision_wilson95"][0], 2), "label_refine_validation.json")
    put("refValidN", intc(lv["n"]), "label_refine_validation.json")
    s2 = lv["secondary_related_only"]
    put("refRecallRelatedOnly", f"{s2['tp']}/{s2['tp'] + s2['fn']}", "label_refine_validation.json secondary")
    rv = list(csv.DictReader(open(RES / "label_audit" / "anchor_review.csv", encoding="utf-8-sig")))
    put("nAnchorRows", intc(len(rv)), "label_audit/anchor_review.csv")
    put("nAnchorChanged", intc(sum(1 for r in rv if r["change"].strip())), "label_audit/anchor_review.csv change")


# ================================================================== results
def gate_numbers():
    fe = J("frozen_effects.json")
    put("subGateFixedPass", intc(sum(x["gate_nb"] for x in fe["subtechnique"])), "frozen_effects.json subtechnique gate_nb")
    put("nSubSettings", intc(len(fe["subtechnique"])), "frozen_effects.json subtechnique")
    best = max((m["effect_vs_bar"]["mean"], m["effect_vs_bar"]["ci95"], m["times_random"])
               for x in fe["subtechnique"] for m in x["models"].values())
    put("subFixedBestEffect", sgn(best[0]), "frozen_effects.json subtechnique (max effect_vs_bar)")
    put("subFixedBestLo", num(best[1][0]), "frozen_effects.json")
    put("subFixedBestHi", num(best[1][1]), "frozen_effects.json")
    put("subFixedBestTimes", num(best[2], 1), "frozen_effects.json times_random")
    for lab, L in (("orig", "Orig"), ("refined_drop", "Lone")):
        rows = [x for x in fe["parent"] if x["labels"] == lab]
        put(f"parGateFixedDirect{L}", intc(sum(x["gate_direct"] for x in rows)), "frozen_effects.json parent gate_direct")
        put(f"parGateFixedCollapsed{L}", intc(sum(x["gate_collapsed"] for x in rows)), "frozen_effects.json parent gate_collapsed")
        put(f"nParSettings{L}", intc(len(rows)), "frozen_effects.json parent")

    rc = J("repeated_cv.json")
    put("nRepeats", intc(rc["n_repeats"]), "repeated_cv.json n_repeats")
    put("nRepeatedValues", intc(rc["n_repeats"] * C.N_SPLITS), "repeated_cv.json n_repeats x 5")
    sub = [g for g in rc["gates"] if g["level"] == "subtechnique"]
    par = [g for g in rc["gates"] if g["level"] == "parent"]
    put("subGateRepPass", intc(sum(g["gate_passed"] for g in sub)), "repeated_cv.json gates (subtechnique)")
    # effect of the passing model(s) in passing settings
    eff, times = [], []
    for g in sub:
        if g["gate_passed"]:
            for m in g["models"].values():
                if m["effect_vs_bar"]["ci95"][0] > 0:
                    eff.append(m["effect_vs_bar"]["mean"])
                    times.append(m["times_random"])
    put("subRepEffectRange", rng(sgn(min(eff), 2), sgn(max(eff), 2)), "repeated_cv.json (passing models)")
    put("subRepTimesRange", rng(num(min(times), 1), num(max(times), 1)), "repeated_cv.json (passing models)")
    lows = [m["effect_vs_bar"]["ci95"][0] for g in sub if g["gate_passed"] for m in g["models"].values()
            if m["effect_vs_bar"]["ci95"][0] > 0]
    put("subRepLowerMax", num(max(lows)), "repeated_cv.json (largest lower bound among passing models)")
    best_rep = [max(m["times_random"] for m in g["models"].values()) for g in sub]
    put("subRepTimesAll", rng(num(min(best_rep), 1), num(max(best_rep), 1)),
        "repeated_cv.json (better simple model per sub-technique setting, all 8 settings)")
    best_fix = [max(m["times_random"] for m in x["models"].values()) for x in fe["subtechnique"]]
    put("subFixTimesAll", rng(num(min(best_fix), 1), num(max(best_fix), 1)),
        "frozen_effects.json (best of five models per sub-technique setting, all 8 settings)")
    eff_fix = [max(m["effect_vs_bar"]["mean"] for m in x["models"].values()) for x in fe["subtechnique"]]
    put("subFixEffectAll", rng(sgn(min(eff_fix)), sgn(max(eff_fix))), "frozen_effects.json (best model per setting)")
    put("parGateRepPass", intc(sum(g["gate_passed"] for g in par)), "repeated_cv.json gates (parent)")
    put("nParRepSettings", intc(len(par)), "repeated_cv.json gates (parent)")
    coll = sum(any(k.endswith("_collapsed") and v["effect_vs_bar"]["ci95"][0] > 0 for k, v in g["models"].items())
               for g in par)
    put("parGateRepCollapsedPass", intc(coll), "repeated_cv.json gates (parent, *_collapsed)")
    for lab, L in (("orig", "Orig"), ("refined_drop", "Lone")):
        t = [v["times_random"] for g in par if f"-{lab}-" in g["cell"] for k, v in g["models"].items()
             if not k.endswith("_collapsed") and v["effect_vs_bar"]["ci95"][0] > 0]
        put(f"parRepTimes{L}", rng(num(min(t), 1), num(max(t), 1)), "repeated_cv.json (parent, passing direct models)")

    # gate table
    lines = [r"\begin{tabular}{llllcccrr}", r"\toprule",
             r"Level & Labels & Feature & Classes & Strat. & Fixed & Repeated & Effect [95\% CI] & $\times$ random \\",
             r"\midrule"]
    fixed_sub = {(x["cell"], x["strategy"]): x["gate_nb"] for x in fe["subtechnique"]}
    fixed_par = {(x["cell"], x["strategy"]): x["gate_direct"] for x in fe["parent"]}
    for level, gates, fixed in (("Sub-technique", sub, fixed_sub), ("Parent (direct)", par, fixed_par)):
        for g in sorted(gates, key=lambda g: (g["cell"].split("-")[1], g["cell"].split("-")[0] != "template",
                                              g["cell"].split("-")[2], g["strategy"])):
            feature, labels, classes = cell_parts(g["cell"])
            models = {k: v for k, v in g["models"].items() if not k.endswith("_collapsed")}
            k, m = max(models.items(), key=lambda kv: kv[1]["effect_vs_bar"]["mean"])
            e = m["effect_vs_bar"]
            lines.append(f"{level} & {LAB[labels]} & {FEAT[feature]} & {classes.replace('p', '')} & "
                         f"{g['strategy'].upper()} & {'pass' if fixed[(g['cell'], g['strategy'])] else '--'} & "
                         f"{'pass' if g['gate_passed'] else '--'} & {sgn(e['mean'])} [{num(e['ci95'][0])}, {num(e['ci95'][1])}] "
                         f"({'LR' if k == 'logreg' else 'RF'}) & {num(m['times_random'], 1)} \\\\")
        lines.append(r"\midrule" if level.startswith("Sub") else r"\bottomrule")
    lines.append(r"\end{tabular}")
    write_table("tab_gates.tex", lines)


def comparison_numbers():
    """Families of paired comparisons: count significant after Holm, mean range, largest upper bound."""
    rc = J("repeated_cv.json")
    fe = J("frozen_effects.json")
    eq = J("equal_size.json")
    pt = J("parent_technique.json")
    ptl = J("parent_technique_refined_drop.json")
    rn = J("reanalysis_nb_holm.json")

    def fam(rows, mean="mean", ci="ci95", sig="significant_holm", ph="p_holm"):
        means = [r[mean] for r in rows]
        f1 = [r[ci][1] for r in rows if "macro" in r["metric"]]
        t1 = [r[ci][1] for r in rows if "top1" in r["metric"]]
        assert len(f1) + len(t1) == len(rows)
        return {"n": len(rows), "pos": sum(m > 0 for m in means), "sig": sum(bool(r[sig]) for r in rows),
                "lo": min(means), "hi": max(means), "upper": max(f1 + t1), "upperFOne": max(f1),
                "upperTop": max(t1), "pmin": min(r[ph] for r in rows)}

    fams = {
        "ParRepOrig": fam(rc["parent"]["orig"]),
        "ParRepLone": fam(rc["parent"]["refined_drop"]),
        "ParFixOrig": fam(pt["comparisons"], "diff_mean", "diff_ci95", "improvement", "p_holm"),
        "ParFixLone": fam(ptl["comparisons"], "diff_mean", "diff_ci95", "improvement", "p_holm"),
        "FeatRep": fam(rc["features"]),
        "FeatFix": fam(fe["features"]),
        "LfacRep": fam(rc["label_factor"]),
        "EqualLone": fam(eq["l1_minus_equal"]),
        "EqualFull": fam(eq["equal_minus_full"]),
        "LoneFull": fam(eq["l1_minus_full"]),
    }
    for k, f in fams.items():
        put(f"n{k}", intc(f["n"]), "family size")
        put(f"sig{k}", intc(f["sig"]), "significant after Holm")
        put(f"pos{k}", intc(f["pos"]), "positive mean differences")
        put(f"lo{k}", sgn(f["lo"]), "smallest mean difference")
        put(f"hi{k}", sgn(f["hi"]), "largest mean difference")
        put(f"upper{k}", num(f["upper"]), "largest upper 95% bound (either metric)")
        put(f"upperFOne{k}", num(f["upperFOne"]), "largest upper 95% bound, Macro-F1")
        put(f"upperTop{k}", num(f["upperTop"]), "largest upper 95% bound, Top-1")
        put(f"pmin{k}", num(f["pmin"]), "smallest Holm-adjusted p")
    # Fixed-fold label factor (item 25 re-analysis, 64 comparisons)
    lfx = rn["label_factor"]
    put("nLfacFix", intc(lfx["family_size"]), "reanalysis_nb_holm.json label_factor.family_size")
    put("sigLfacFix", intc(lfx["n_higher_holm"]), "reanalysis_nb_holm.json label_factor.n_higher_holm")
    # equal-size: training-set sizes
    put("equalDraws", intc(eq["draws"]), "equal_size.json draws")
    best = max(eq["l1_minus_equal"], key=lambda r: r["mean"])
    put("equalBestMetric", "Top-1" if best["metric"] == "top1_att" else "Macro-F1", "equal_size.json")
    # scoring leniency: collapsed parent minus sub-technique score
    for lab, src in (("Orig", pt), ("Lone", ptl)):
        d = [c["collapsed_mean"] - c["subtechnique_38_mean"] for c in src["comparisons"] if c["metric"] == "macro_f1_ev12"]
        put(f"lenient{lab}", rng(sgn(min(d)), sgn(max(d))), "parent_technique*.json collapsed_mean - subtechnique_38_mean")
    # within-parent errors and collisions
    obs = [x["observed_within_parent"] for x in pt["check1_errors_within_parent"]]
    put("withinParentErr", rng(pct(min(obs)), pct(max(obs))), "parent_technique.json check1")
    col = [x["colliding_pairs_same_parent"] for x in pt["check2_collisions"]]
    put("collideSameParent", rng(pct(min(col)), pct(max(col))), "parent_technique.json check2")

    # table of comparison families
    def tr(label, design, key, note=""):
        f = fams[key]
        return (f"{label} & {design} & {f['n']} & {f['pos']} & {f['sig']} & {sgn(f['lo'])} to {sgn(f['hi'])} & "
                f"{num(f['upperFOne'])} & {num(f['upperTop'])}{note} \\\\")
    write_table("tab_comparisons.tex", [
        r"\begin{tabular}{llrrrcrr}", r"\toprule",
        r" & & & & & & \multicolumn{2}{c}{Upper 95\% bound} \\", r"\cmidrule(lr){7-8}",
        r"Comparison & Folds & $n$ & $>0$ & Sig. & Mean difference & Macro-F1 & Top-1 \\", r"\midrule",
        tr("Parent: direct $-$ collapsed (original)", "repeated", "ParRepOrig"),
        tr("Parent: direct $-$ collapsed (original)", "fixed", "ParFixOrig"),
        tr("Parent: direct $-$ collapsed (L1)", "repeated", "ParRepLone"),
        tr("Parent: direct $-$ collapsed (L1)", "fixed", "ParFixLone"),
        tr("Template $-$ EID", "repeated", "FeatRep"),
        tr("Template $-$ EID", "fixed", "FeatFix"),
        tr("L1 $-$ original (attack test set)", "repeated", "LfacRep"),
        tr("L1 $-$ original, equal size", "fixed", "EqualLone"),
        tr("Original equal size $-$ full", "fixed", "EqualFull"),
        r"\bottomrule", r"\end{tabular}"])


def architecture_numbers():
    ph = J("phase7_architecture.json")
    rf = [x for s in ph for x in s["comparisons"] if x["reference"] == "rf"]
    put("nArchComparisons", intc(len(rf)), "phase7_architecture.json comparisons (reference rf)")
    put("nArchHigher", intc(sum(x["significantly_higher"] for x in rf)), "phase7_architecture.json")
    put("nArchLower", intc(sum(x["significantly_lower"] for x in rf)), "phase7_architecture.json")
    put("archGateOriginal", intc(sum(s["gate_passed"] for s in ph)), "phase7_architecture.json gate_passed (uncorrected)")
    deep = [m["macro_f1_ev12"] for s in ph for k, m in s["models"].items() if k in C.DEEP_MODELS]
    put("deepFOneRange", rng(num(min(deep)), num(max(deep))), "phase7_architecture.json deep models")
    rn = J("reanalysis_nb_holm.json")["phase7"]
    put("archGateNB", intc(sum(bool(s["gate_nb"]) for s in rn["settings"])), "reanalysis_nb_holm.json phase7.settings gate_nb")
    p1 = J("phase1_summary.json")
    for s, S in (("A", "A"), ("B", "B")):
        v = p1[f"verdict_strategy_{s}"]
        put(f"fitTrainTop{S}", num(v["train_top1"]), "phase1_summary.json verdict")
        put(f"fitTestTop{S}", num(v["test_top1"]), "phase1_summary.json verdict")
    ad = J("advisor_20261205.json")
    put("memCeilA", num(ad["strategy_A"]["A_discriminability"]["top1_ceiling_memorize_exact_sequence_pooled"]),
        "advisor_20261205.json strategy_A")
    put("memCeilB", num(ad["strategy_B"]["A_discriminability"]["top1_ceiling_memorize_exact_sequence_pooled"]),
        "advisor_20261205.json strategy_B")

    mt = J("main_table.json")
    b = mt["notes"]["best_main"]
    put("bestMain", num(b["value"]), "main_table.json notes.best_main")
    put("bestDedup", num(mt["notes"]["best_dedup"]["value"]), "main_table.json notes.best_dedup")
    lo, hi = mt["notes"]["dedup_minus_leak_excluded_f1_range"]
    put("dedupDiffRange", rng(sgn(lo), sgn(hi)), "main_table.json notes.dedup_minus_leak_excluded_f1_range")

    # main tables
    models = ("logreg", "rf", "BiLSTM", "Transformer", "Mamba")
    for metric, fname in (("macro_f1_ev12", "tab_main_f1.tex"), ("top1", "tab_main_top1.tex")):
        lines = [r"\begin{tabular}{lllrrrrrrr}", r"\toprule",
                 r"Feature & Classes & Strat. & Random & Majority & LR & RF & BiLSTM & Transformer & Mamba \\",
                 r"\midrule"]
        rows = sorted(mt["main_leak_excluded"], key=lambda r: (r["feature"] != "template", r["classes"] != "38", r["strategy"]))
        for r in rows:
            cells = []
            for m in models:
                v = r[m][metric]
                mean, sd = (v["mean"], v["sd"]) if isinstance(v, dict) else (v, None)
                dag = r"$^\dagger$" if (r["feature"] == "template" and m in C.DEEP_MODELS) else ""
                cells.append(f"{num(mean)}{dag}" + (f" ({num(sd)})" if sd is not None else ""))
            rnd = r["random"][metric]
            maj = r["majority"][metric]
            rnd = rnd["mean"] if isinstance(rnd, dict) else rnd
            maj = maj["mean"] if isinstance(maj, dict) else maj
            lines.append(f"{FEAT[r['feature']]} & {r['classes']} & {r['strategy'].upper()} & {num(rnd)} & {num(maj)} & "
                         + " & ".join(cells) + r" \\")
        lines += [r"\bottomrule", r"\end{tabular}"]
        write_table(fname, lines)


def leakage_numbers():
    ratios = {}
    for name, f in (("Orig", "random_split.json"), ("Lone", "random_split_refined_drop.json")):
        rs = J(f)
        r = [x["random_macro_f1_ev"] / x["file_macro_f1_ev"] for x in rs["summary"]]
        ratios[name] = rs["summary"]
        put(f"inflate{name}", rng(num(min(r), 1), num(max(r), 1)), f"{f} summary random/file Macro-F1")
        put(f"inflate{name}N", intc(len(r)), f"{f} summary")
    rs = J("random_split.json")["summary"]
    top = max(rs, key=lambda x: x["random_macro_f1_ev"])
    put("inflateExFile", num(top["file_macro_f1_ev"]), "random_split.json (largest random-split score)")
    put("inflateExRandom", num(top["random_macro_f1_ev"]), "random_split.json (largest random-split score)")
    sub38 = [x for x in rs if x["cell"].endswith("-38")]
    put("randomSubRange", rng(num(min(x["random_macro_f1_ev"] for x in sub38)), num(max(x["random_macro_f1_ev"] for x in sub38))),
        "random_split.json (38 classes)")
    put("fileSubRange", rng(num(min(x["file_macro_f1_ev"] for x in sub38)), num(max(x["file_macro_f1_ev"] for x in sub38))),
        "random_split.json (38 classes)")
    rl = J("random_split_refined_drop.json")
    shares = [v["share_test_sequences_with_file_in_training"] for v in rl["cells"].values()]
    put("loneSameFileRange", rng(pct(min(shares), 0), pct(max(shares), 0)), "random_split_refined_drop.json cells")

    ids = J("identical_sequences.json")

    def share(strategy, labels, split, part):
        x = next(i for i in ids if i["strategy"] == strategy and i["feature"] == "template"
                 and i["labels"] == labels and i["split"] == split)
        return x[part]["identical_same_label"]
    for s, S in (("a", "A"), ("b", "B")):
        put(f"identBg{S}", pct(share(s, "orig", "random", "background")), "identical_sequences.json")
        put(f"identAtt{S}", pct(share(s, "orig", "random", "attack")), "identical_sequences.json")
        put(f"identLone{S}", pct(share(s, "refined_drop", "random", "attack")), "identical_sequences.json")
        put(f"identBgFile{S}", pct(share(s, "orig", "file", "background")), "identical_sequences.json")

    # random-split table (appendix)
    lines = [r"\begin{tabular}{lllcrrr}", r"\toprule",
             r"Labels & Feature & Classes & Strat. / model & File-grouped & Random & Ratio \\", r"\midrule"]
    for name, f in (("orig", "random_split.json"), ("refined_drop", "random_split_refined_drop.json")):
        for x in sorted(J(f)["summary"], key=lambda x: (x["cell"].split("-")[2], x["cell"].split("-")[0], x["strategy"], x["model"])):
            feature, labels, classes = cell_parts(x["cell"])
            lines.append(f"{LAB[labels]} & {FEAT[feature]} & {classes.replace('p', '')} & {x['strategy'].upper()} / "
                         f"{'LR' if x['model'] == 'logreg' else 'RF'} & {num(x['file_macro_f1_ev'])} & "
                         f"{num(x['random_macro_f1_ev'])} & {num(x['random_macro_f1_ev'] / x['file_macro_f1_ev'], 1)} \\\\")
        lines.append(r"\midrule" if name == "orig" else r"\bottomrule")
    lines.append(r"\end{tabular}")
    write_table("tab_random_split.tex", lines)

    # data scarcity and tool
    dr = J("data_reduction.json")["summary"]
    for k, K in (("orig|logreg", "LR"), ("orig|rf", "RF"), ("refined_drop|rf", "LoneRF"), ("refined_drop|logreg", "LoneLR")):
        v = dr[k]
        put(f"reduce{K}", sgn(v["mean_diff"]), f"data_reduction.json summary {k}")
        put(f"reduce{K}Lo", num(v["ci95"][0]), f"data_reduction.json summary {k}")
        put(f"reduce{K}Hi", num(v["ci95"][1]), f"data_reduction.json summary {k}")
        put(f"reduce{K}Pairs", intc(v["n_pairs"]), f"data_reduction.json summary {k}")
    pairs = J("data_reduction.json")["pairs"]
    put("reduceNTech", intc(len({x["technique"] for x in pairs if x["labels"] == "orig"})),
        "data_reduction.json pairs (original labels, distinct techniques)")
    ds = J("data_scarcity.json")["groups"]
    for s, S in (("a", "A"), ("b", "B")):
        g = ds[f"template-orig-12|{s}|rf"]
        put(f"toolSame{S}", num(g["same_tool"]["mean"]), "data_scarcity.json template-orig-12 rf")
        put(f"toolCross{S}", num(g["cross_tool"]["mean"]), "data_scarcity.json template-orig-12 rf")
        put(f"toolP{S}", num(g["permutation_p"]), "data_scarcity.json template-orig-12 rf")
    rp = [v["permutation_p"] for k, v in ds.items() if "refined_drop" in k]
    put("toolPRefined", rng(num(min(rp), 2), num(max(rp), 2)), "data_scarcity.json refined_drop groups")
    put("nToolTests", intc(len(ds)), "data_scarcity.json groups")

    sc = J("reanalysis_nb_holm.json")["shortcut"]["passes_holm"]
    put("shortcutA", "fails" if not (sc["a|logreg"] or sc["a|rf"]) else "passes", "reanalysis_nb_holm.json shortcut")
    put("shortcutB", "passes" if (sc["b|logreg"] or sc["b|rf"]) else "fails", "reanalysis_nb_holm.json shortcut")


# ================================================================== output
def write_table(name: str, lines) -> None:
    head = f"% generated by paper/diagnostic/make_numbers.py; do not edit\n"
    (OUT / name).write_text(head + "\n".join(lines) + "\n", encoding="utf-8")


def protocol_numbers():
    from retrain import protocol as P
    put("nEpochs", intc(P.EPOCHS), "retrain/protocol.py EPOCHS")
    put("batchSize", intc(P.BATCH_SIZE), "retrain/protocol.py BATCH_SIZE")
    put("maxSeqLen", intc(P.MAX_SEQ_LENGTH), "retrain/protocol.py MAX_SEQ_LENGTH")
    put("maxGradNorm", f"{P.MAX_GRAD_NORM:g}", "retrain/protocol.py MAX_GRAD_NORM")
    put("weightDecay", r"$10^{-5}$" if P.WEIGHT_DECAY == 1e-5 else f"{P.WEIGHT_DECAY:g}", "retrain/protocol.py WEIGHT_DECAY")
    put("nSeeds", intc(len(P.SEEDS)), "retrain/protocol.py SEEDS")
    put("sklearnVersion", P.SKLEARN_VERSION, "retrain/protocol.py SKLEARN_VERSION")
    put("rfTrees", intc(C.RF_TREES), "experiments/config.py RF_TREES")
    put("lrMaxIter", intc(C.LR_MAX_ITER), "experiments/config.py LR_MAX_ITER")
    put("minTokenCount", intc(C.MIN_TOKEN_COUNT), "experiments/config.py MIN_TOKEN_COUNT")
    from src.preprocessing import sequence_builder_b as SB
    put("timeWindowSec", intc(SB.DEFAULT_TIME_WINDOW_SECONDS), "src/preprocessing/sequence_builder_b.py")


def main():
    OUT.mkdir(exist_ok=True)
    protocol_numbers()
    data_numbers()
    label_numbers()
    gate_numbers()
    comparison_numbers()
    architecture_numbers()
    leakage_numbers()
    lines = ["% generated by paper/diagnostic/make_numbers.py from result files; do not edit"]
    for name, value, source in MACROS:
        lines.append(f"\\newcommand{{\\{name}}}{{{value}}} % {source}")
    (OUT / "numbers.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "numbers.json").write_text(json.dumps(VALUES, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(MACROS)} numbers, tables in {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

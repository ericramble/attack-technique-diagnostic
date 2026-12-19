"""ATT&CK version check and tactic-level post-hoc collapse (docs/diagnostic_study_plan.md
section 7, item 52; supplementary, descriptive only).

    <python with sklearn 1.6> -m diagnostics.attack_version --stix build/attack_stix/enterprise-attack-19.0.json

1. Status of the 38 technique IDs (labels as annotated in the Mordor corpus) in ATT&CK
   Enterprise v19: present, revoked (and by what), deprecated, name, tactics.
2. Tactic level, no retraining: the saved 38-class predictions (deduplicated runs, frozen
   folds; orig and L1, both features and strategies, LR and RF) are mapped to v19 tactic
   sets. A prediction is a hit when the tactic sets of the predicted and the true technique
   intersect. Uniform-random expectation with the same rule: mean over test sequences of the
   share of the 38 labels whose tactic set intersects the true one. Also the sub-technique
   Top-1 for reference.
Output: results/diagnostics/attack_version.json

Item 67 (v20.1 re-check, status only; the v19 output is not touched):
    python -m diagnostics.attack_version --stix build/attack_stix/enterprise-attack-20.1.json \
        --status-only --out results/diagnostics/attack_version_v20_1.json
"""
from __future__ import annotations

import argparse
import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEDUP = ROOT / "results" / "experiments_dedup"


def load_stix(path: Path):
    objs = json.loads(path.read_text(encoding="utf-8"))["objects"]
    coll = next(o for o in objs if o["type"] == "x-mitre-collection")
    by_id, by_stix = {}, {o["id"]: o for o in objs}
    for o in objs:
        if o["type"] == "attack-pattern":
            ext = next((r["external_id"] for r in o.get("external_references", []) if r.get("source_name") == "mitre-attack"), None)
            if ext:
                by_id.setdefault(ext, []).append(o)
    revoked_by = {r["source_ref"]: r["target_ref"] for r in objs if r["type"] == "relationship" and r.get("relationship_type") == "revoked-by"}
    tactic_name = {o["x_mitre_shortname"]: o["name"] for o in objs if o["type"] == "x-mitre-tactic"
                   and not o.get("revoked") and not o.get("x_mitre_deprecated")}
    return coll, by_id, by_stix, revoked_by, tactic_name


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stix", required=True, type=Path)
    ap.add_argument("--status-only", action="store_true", help="item 67: technique status only, no tactic collapse")
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "diagnostics" / "attack_version.json")
    a = ap.parse_args()
    coll, by_id, by_stix, revoked_by, tactic_name = load_stix(a.stix)
    labels = json.load(open(next(iter(sorted((DEDUP / "eid-orig-38" / "strategy_a" / "rf").glob("seed*/fold_0.json"))))))["label_space"]
    status, tactics = [], {}
    for t in labels:
        objs = by_id.get(t, [])
        cur = [o for o in objs if not o.get("revoked") and not o.get("x_mitre_deprecated")]
        rec = {"id": t, "found": bool(objs)}
        if cur:
            o = cur[0]
            rec.update(state="current", name=o["name"])
        elif objs:
            o = objs[0]
            if o.get("revoked"):
                tgt = by_stix.get(revoked_by.get(o["id"], ""), {})
                tid = next((r["external_id"] for r in tgt.get("external_references", []) if r.get("source_name") == "mitre-attack"), None)
                rec.update(state="revoked", name=o.get("name"), revoked_by=tid, revoked_by_name=tgt.get("name"))
                o = tgt or o
            else:
                rec.update(state="deprecated", name=o.get("name"))
        else:
            o = {}
            rec.update(state="not found")
        tac = sorted({p["phase_name"] for p in o.get("kill_chain_phases", []) if p.get("kill_chain_name") == "mitre-attack"})
        rec["tactics"] = [tactic_name.get(x, x) for x in tac]
        tactics[t] = set(tac)
        status.append(rec)
    # tactic-level collapse
    rows = []
    for cell in ([] if a.status_only else sorted(glob.glob(str(DEDUP / "*-38")))):
        name = Path(cell).name
        if "refined_bg" in name:
            continue
        for s in "ab":
            for m in ("logreg", "rf"):
                per_fold = []
                for j in sorted(glob.glob(str(Path(cell) / f"strategy_{s}" / m / "seed*" / "fold_*.json"))):
                    d = pd.read_parquet(Path(j).with_suffix(".parquet"))
                    hit = [bool(tactics[p] & tactics[t]) for p, t in zip(d.pred, d.true)]
                    rnd = [np.mean([bool(tactics[x] & tactics[t]) for x in labels]) for t in d.true]
                    per_fold.append({"fold": json.load(open(j))["fold"], "tactic_hit": float(np.mean(hit)),
                                     "tactic_random": float(np.mean(rnd)), "top1": float(np.mean(d.pred == d.true))})
                f = pd.DataFrame(per_fold).groupby("fold").mean()
                rows.append({"cell": name, "strategy": s, "model": m, "tactic_hit": float(f.tactic_hit.mean()),
                             "tactic_random": float(f.tactic_random.mean()), "subtechnique_top1": float(f.top1.mean())})
    out = {"stix": {"file": a.stix.name, "name": coll.get("name"), "version": coll.get("x_mitre_version"),
                    "modified": coll.get("modified")},
           "tactics": sorted(tactic_name.values()), "technique_status": status}
    if not a.status_only:
        out["tactics_v19"] = out.pop("tactics")   # key name kept for the item-60 output
        out["tactic_collapse"] = rows
    a.out.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    for r in status:
        if r["state"] != "current":
            print("NOT CURRENT", r)
    print("current:", sum(r["state"] == "current" for r in status), "/", len(status))
    for r in rows:
        print(f"{r['cell']:24s} {r['strategy']} {r['model']:6s} tactic hit {r['tactic_hit']:.3f} random {r['tactic_random']:.3f} top1 {r['subtechnique_top1']:.3f}")


if __name__ == "__main__":
    main()

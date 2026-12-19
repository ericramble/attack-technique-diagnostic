"""Rebuild the second-stage sequences with event-template tokens (phase 5).

    .venv/Scripts/python.exe -m experiments.build_template_variant \
        --raw-dir "D:/Research Project/paper1-bilstm-transformer-attack-prediction/data/raw" \
        --data-root <extracted retrain_data.zip>

The original builders (src/preprocessing/sequence_builder_{a,b}.py) are run unchanged
on the same 61 raw files with the same loader. The only change to their input: each
event's row number is appended to its Channel value (after a 0x1f separator). The
builders never group, sort or filter on Channel, so grouping and order are untouched;
afterwards the row number is split off again, which maps every token back to its raw
event. Each rebuilt sequence must equal the published one (same source file, same
ProcessGuid, same (EventID, channel) tokens, same order); any difference stops the run.
The result keeps the published sequence index as seq_id ("a:17") and the published label,
so the two feature sets describe exactly the same sequences.

Output: data/variants/template/strategy_{a,b}.pkl and a JSON report beside them.
Needs pandas 2.2.x (the bucket boundaries of Strategy B depend on it, CAV-011/012).
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from experiments.templates import event_template, identifier_pattern, mask_identifiers, _flat  # noqa: E402
from src.preprocessing import sequence_builder_a as A  # noqa: E402
from src.preprocessing import sequence_builder_b as B  # noqa: E402
from src.preprocessing.event_iterator import iter_events  # noqa: E402
from src.preprocessing.same_granularity_event_adapter import adapt_for_same_granularity_builder  # noqa: E402

SEP = "\x1f"
OUT = ROOT / "data" / "variants" / "template"
ACCOUNT_FIELDS = ("user", "subjectusername", "targetusername", "accountname", "samaccountname")
HOST_FIELDS = ("hostname", "computer", "computername", "workstationname", "sourcehostname")
GENERIC = {"system", "local service", "network service", "administrator", "administrators", "anonymous logon",
           "nt authority", "-", "n/a", "localhost", "users", "guest"}


def load(raw_dir: Path):
    """Same rows as A/B.load_events_dataframe, plus the row number in Channel and the raw event."""
    rows, raws = [], []
    for path in sorted(raw_dir.glob("*.json")):
        prefix = A.get_tool_prefix(path.name)
        for ev in iter_events(path):
            raws.append(ev)
            ev = adapt_for_same_granularity_builder(ev)
            ch = ev.get("Channel")
            rows.append({
                "EventID": ev.get("EventID"),
                "Channel": ("" if ch is None or (isinstance(ch, float) and ch != ch) else str(ch)) + SEP + str(len(raws) - 1),
                "ProcessGuid": ev.get("ProcessGuid"), "@timestamp": ev.get("@timestamp"),
                "UtcTime": ev.get("UtcTime"), "TimeCreated": ev.get("TimeCreated"),
                "Hostname": ev.get("Hostname"), "Image": ev.get("Image"),
                "tool_prefix": prefix, "source_file": path.name})
    return pd.DataFrame(rows), raws


def identifiers(raws):
    names = set()
    for ev in raws:
        r = _flat(ev)
        for f in ACCOUNT_FIELDS + HOST_FIELDS:
            v = r.get(f)
            if isinstance(v, str) and v.strip():
                for part in v.replace("\\", " ").replace("@", " ").split():
                    p = part.lower().strip("$")
                    if p not in GENERIC:
                        names.add(p)
                        names.add(p.split(".")[0])
    return identifier_pattern(names), len(names)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", required=True, type=Path)
    ap.add_argument("--data-root", required=True, type=Path)
    a = ap.parse_args()
    if not pd.__version__.startswith("2.2."):
        raise SystemExit(f"pandas 2.2.x required (CAV-011/012), found {pd.__version__}")
    df, raws = load(a.raw_dir)
    ident, n_ident = identifiers(raws)
    templates = [mask_identifiers(event_template(ev), ident) for ev in raws]
    print(f"{len(raws)} events, {len(set(df.source_file))} files, {n_ident} host/account names masked", flush=True)

    built = {"a": A.build_sequences_processguid(df.copy()), "b": B.build_sequences_hybrid(df.copy())}
    OUT.mkdir(parents=True, exist_ok=True)
    report = {"n_events": len(raws), "n_identifiers_masked": n_ident, "pandas": pd.__version__, "strategies": {}}
    for s, seqs in built.items():
        published = pickle.load(open(a.data_root / f"strategy_{s}" / "sequences.pkl", "rb"))
        if len(seqs) != len(published):
            raise SystemExit(f"strategy {s}: {len(seqs)} rebuilt vs {len(published)} published sequences")
        out, mismatch = [], 0
        for i, (new, old) in enumerate(zip(seqs, published)):
            ids = [int(ch.rsplit(SEP, 1)[1]) for _, ch in new["tokens"]]
            eid_tokens = [(e, ch.rsplit(SEP, 1)[0]) for e, ch in new["tokens"]]
            same = (eid_tokens == [tuple(t) for t in old["tokens"]] and new["source_file"] == old["source_file"]
                    and new.get("process_guid") == old.get("process_guid"))
            if not same:
                mismatch += 1
                if mismatch <= 3:
                    print(f"strategy {s} sequence {i} differs: {old['source_file']} {old.get('process_guid')}")
                continue
            out.append({"seq_id": f"{s}:{i}", "source_file": old["source_file"], "label": old["label_technique_id"],
                        "tokens": [templates[j] for j in ids], "raw_rows": ids})
        if mismatch:
            raise SystemExit(f"strategy {s}: {mismatch} sequences differ from the published ones; nothing written")
        with open(OUT / f"strategy_{s}.pkl", "wb") as fh:
            pickle.dump(out, fh, protocol=pickle.HIGHEST_PROTOCOL)
        vocab = Counter(t for x in out for t in x["tokens"])
        report["strategies"][s] = {"n_sequences": len(out), "all_aligned": True, "distinct_tokens": len(vocab),
                                   "tokens_seen_once": sum(1 for v in vocab.values() if v == 1),
                                   "top_tokens": vocab.most_common(15)}
        print(f"strategy {s}: {len(out)} sequences aligned exactly; {len(vocab)} distinct template tokens", flush=True)
    (OUT / "build_report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

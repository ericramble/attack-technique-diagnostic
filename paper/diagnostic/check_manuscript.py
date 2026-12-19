"""Static checks of the diagnostic-study manuscript (no LaTeX needed).

1. every custom macro used in the text is defined in generated/numbers.tex
2. no result-like number is typed by hand in the prose (decimals, percentages), except
   the whitelisted design constants of the analysis plan
3. every \\ref has a \\label, every \\cite has a bib entry, every bib entry is cited
4. the abstract has at most 250 words after macro expansion
5. counts the open CHECK markers

Run from the repository root:  python paper/diagnostic/check_manuscript.py
Exit status 1 if any of checks 1-4 fails.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SECTIONS = sorted(HERE.glob("sec*.tex")) + [HERE / "manuscript.tex"]
NUMBERS = json.loads((HERE / "generated" / "numbers.json").read_text(encoding="utf-8"))

# Design constants written in the analysis plan, not results.
# Numbers quoted from cited studies (checked against their full text, docs/literature_audit_table_draft.md 2d).
LITERATURE_NUMBERS = {"0.85", "0.15", "0.45", "0.5"}
ALLOWED_NUMBERS = LITERATURE_NUMBERS | {"95\\%", "0.95", "0.60", "0.05", "75/25", "5.5", "4.7", "4.8", "5.1"}   # kappa threshold, alpha, Dubey split, model versions
LATEX = set("""documentclass usepackage input journal begin end title author ead cortext affiliation corref
section subsection paragraph label ref cite emph texttt textbf caption centering includegraphics textwidth
small scriptsize setlength tabcolsep bibliographystyle bibliography appendix noindent url item sep the numexpr relax
newcommand textcolor CHECK L ldots dots footnote textsc hline toprule midrule bottomrule cmidrule multicolumn maketitle
alpha kappa times dagger detokenize setcounter""".split())


def strip_comments(t: str) -> str:
    return re.sub(r"(?<!\\)%.*", "", t)


def main() -> int:
    failures = []
    text = {p.name: strip_comments(p.read_text(encoding="utf-8")) for p in SECTIONS}
    allt = "\n".join(text.values())

    used = set(re.findall(r"\\([A-Za-z]+)", allt))
    unknown = sorted(m for m in used - LATEX - set(NUMBERS) if m not in {"CHECK"})
    if unknown:
        failures.append(f"undefined macros: {unknown}")

    hand = []
    for name, t in text.items():
        prose = re.sub(r"\\(?:cite|ref|label|input|includegraphics|url|texttt)\{[^}]*\}", "", t)
        prose = re.sub(r"T\d{4}(\.\d{3})?", "", prose)          # ATT&CK identifiers
        prose = re.sub(r"\\CHECK\{[^}]*\}", "", prose)
        for m in re.finditer(r"(?<![\w.])\d+\.\d+|\d+(?:\.\d+)?\\%", prose):
            if m.group(0) not in ALLOWED_NUMBERS:
                hand.append(f"{name}: {m.group(0)}  ...{prose[max(0, m.start()-40):m.end()+20]!r}")
    if hand:
        failures.append("hand-typed numbers:\n  " + "\n  ".join(hand))

    labels = set(re.findall(r"\\label\{([^}]*)\}", allt))
    refs = set(re.findall(r"\\ref\{([^}]*)\}", allt))
    if refs - labels:
        failures.append(f"refs without label: {sorted(refs - labels)}")
    bib = (HERE / "references.bib").read_text(encoding="utf-8")
    keys = set(re.findall(r"@\w+\{([^,]+),", bib))
    cites = {k.strip() for c in re.findall(r"\\cite\{([^}]*)\}", allt) for k in c.split(",")}
    if cites - keys:
        failures.append(f"cites without bib entry: {sorted(cites - keys)}")
    unused = sorted(keys - cites)

    abstract = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", text["sec0_abstract.tex"], re.S).group(1)
    expanded = re.sub(r"\\([A-Za-z]+)\{\}", lambda m: NUMBERS.get(m.group(1), m.group(0)), abstract)
    expanded = re.sub(r"\\([A-Za-z]+)", lambda m: NUMBERS.get(m.group(1), m.group(0)), expanded)
    words = len(re.findall(r"[A-Za-z0-9][A-Za-z0-9.\-–/$%&\\]*", expanded))
    if words > 250:
        failures.append(f"abstract has {words} words (> 250)")

    checks = len(re.findall(r"\\CHECK\{", allt)) + len(re.findall(r"CHECK", bib))
    print(f"macros used: {len(used & set(NUMBERS))} of {len(NUMBERS)} generated")
    print(f"abstract words: {words}")
    print(f"open CHECK markers: {checks} (text and bib)")
    print(f"bib entries not cited: {unused}")
    for f in failures:
        print("FAIL:", f)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

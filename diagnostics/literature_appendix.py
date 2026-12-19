"""Build docs/appendix_literature_audit.md from docs/literature_audit_table_draft.md (run from the repo root)."""
import re
s=open("docs/literature_audit_table_draft.md",encoding="utf-8").read()
rows={}
for l in s.splitlines():
    m=re.match(r"^\| ([ABC]\d+) \|",l)
    if m:
        c=[x.strip() for x in l.strip().strip("|").split(" | ")]
        rows[c[0]]=c
NAME={"A1":"Hemmati et al. (2026)","A2":"Sherif (2026a)","C1":"Dubey et al. (2026)","C2":"Tastemirov et al. (2026)","A14":"Niloy et al. (2026)","A15":"Chona et al. (2026)",
"A13":"Lupinacci et al. (2026)","C3":"Chang & Chen (2027)","C4":"Lee et al. (2026)","A11":"Okuma et al. (2023)","A12":"Smiliotopoulos et al. (2023)","C5":"Smiliotopoulos & Kambourakis (2026)",
"B2":"Nikitchuk (2025)","B3":"Huang et al. (2024)","B4":"Lv et al. (2024)","B5":"Akbar et al. (2021)","C6":"Imanimehr & Ebrahimi (2025)","C7":"Talpur et al. (2025)","C8":"Sherif (2026b)",
"A3":"Arp et al. (2022)","A4":"Le & Zhang (2022)","A5":"Landauer et al. (2024)","B7":"Liu et al. (2024)","B8":"Pendlebury et al. (2019)","B9":"Flood et al. (2024)",
"A6":"Mabrouk et al. (2025)","A7":"He et al. (2017)","A8":"Du et al. (2017)","A9":"Zhang et al. (2019)","A10":"Khan et al. (2024)","B13":"Lu & Wu (2024)","B1":"Liu & Wang (2026), HESP","B6":"Landauer et al. (2026)","B11":"Mozaffari et al. (2026)","B12":"Anand et al. (2026)","B10":"Smiliotopoulos et al. (2022)","C9":"Kondeti et al. (2026)"}
A=["A1","A2","C1","C2","A14","A15","A13","C3","C4","A11","A12","C5","B2","B3","B4","B5","C6","C7","C8"]
P=["A3","A4","A5","B7","B8","B9","C9"]
R=["B10","A6","A7","A8","A9","A10","B13","B1","B6","B11","B12"]
def link(c):
    """DOI or stable URL taken from the reference column; arXiv ids become abs URLs."""
    ref=c[1]
    m=re.search(r"https://doi\.org/[^\s;)]+",ref)
    if m: return m.group(0).rstrip(".")
    m=re.search(r"arXiv:\s?(\d{4}\.\d{4,5})",ref)
    if m: return "https://arxiv.org/abs/"+m.group(1)
    urls=[u.rstrip(".,") for u in re.findall(r"https?://[^\s;)]+",ref)]
    pdf=[u for u in urls if u.endswith(".pdf")]
    if pdf or urls: return (pdf or urls)[0]
    return "not recorded (author to add)"
def basis(c):
    v=c[10].lower()
    if v.startswith("ft") or v.startswith("full text"): return "Full text"
    if v.startswith("abs"): return "Abstract only"
    if v.startswith("sec"): return "Secondary source only"
    raise SystemExit(f"unknown verification basis: {c[0]} {c[10][:40]}")
out=["# Appendix: Literature audit table","",
"Search: Google Scholar (8 queries) and Scopus (4 queries) on 2026-12-17, plus a web search on 2026-12-13 (`docs/literature_search_log.md`, `docs/literature_audit_table_draft.md`). Inclusion: machine-learning, deep-learning or LLM mapping of host logs, Windows event logs, Sysmon, EDR telemetry, audit logs or SIEM alerts to ATT&CK techniques or tactics; studies that use Mordor/OTRF, Splunk Attack Data or Atomic Red Team telemetry; evaluation-leakage studies in security ML. Fields are reported as stated in each paper; \"not reported\" means the paper does not say. The columns DOI / URL and Basis give where each study can be found and whether the row was filled from the full text or from the abstract only; the last column gives details of the verification.","",
"## Table A1. ATT&CK mapping and classification from host telemetry or alerts","",
"| Study | DOI / URL | Basis | Data | Task | Split | Dedup. | Random BL | Non-neural BL | Reported score | Verified from |","|------|--------|----|--------------|------------|----------|-------|----|------|------------|----------|"]
for k in A:
    c=rows[k]; out.append("| "+" | ".join([NAME[k],link(c),basis(c),c[2],c[3],c[4],c[5],c[6],c[7],c[8],c[10]])+" |")
out+=["","## Table A2. Evaluation-pitfall precedents in security and log machine learning","","| Study | DOI / URL | Basis | Data | Split / evaluation | Reported finding | Verified from |","|------|--------|----|--------------|------------|--------------|----------|"]
for k in P:
    c=rows[k]; out.append("| "+" | ".join([NAME[k],link(c),basis(c),c[2],c[4],c[8],c[10]])+" |")
out+=["","## Table A3. Log representation, dataset and labelling precedents","","| Study | DOI / URL | Basis | Data | Task | Relation to this study | Verified from |","|------|--------|----|--------------|------------|--------------|----------|"]
for k in R:
    c=rows[k]; out.append("| "+" | ".join([NAME[k],link(c),basis(c),c[2],c[3],c[9],c[10]])+" |")
out+=["","Full references are listed in `docs/literature_audit_table_draft.md` (rows A1–C9; section 2d records the 2026-12-19 verification of the key studies)."]
open("docs/appendix_literature_audit.md","w",encoding="utf-8").write("\n".join(out)+"\n")
print(len(A)+len(P)+len(R))

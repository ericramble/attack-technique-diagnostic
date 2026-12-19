# What limits ATT&CK technique identification from Windows event logs?

Code, labels, folds, analysis plan and results of the diagnostic study

> Pan, C. C., & Lin, R. *What Limits ATT&CK Technique Identification from Windows Event Logs? A Diagnostic Study of Labels, Data Sources, and Models on a Public Corpus.* Manuscript in preparation for the Journal of Information Security and Applications.

The study asks what limits ATT&CK technique identification on the atomic Windows recordings of the OTRF Security-Datasets (formerly Mordor). It audits the data and the file-level labels, and then varies label granularity, label quality, features and models. All analyses use cross-validation grouped by recording, corrected intervals and Holm adjustment, and follow a pre-specified analysis plan with dated amendments.

This repository contains the current state of the study's files. The development history (with the commit times of every plan amendment) is kept in the authors' private research repository; Supplementary Table S2 lists the commit in which each amendment first appeared.

## Contents

| Path | Content |
|---|---|
| `docs/diagnostic_study_plan.md` | The analysis plan and all 69 amendments, with dates and their relation to the results (in Chinese; authoritative) |
| `docs/supplement_s2_amendments.md` | English summary of the amendments (Supplementary Table S2) |
| `docs/appendix_literature_audit.md`, `docs/literature_audit_table_draft.md`, `docs/literature_search_log.md` | Literature audit (Supplementary Table S1), full audit table and search log |
| `docs/amendments_appendix.md` | Amendments 1–36 with before/after values (in Chinese) |
| `src/preprocessing/` | Parsing of the four log schemas and the two sequence-construction strategies |
| `experiments/` | Experiment framework: features (`templates.py`, `build_template_variant.py`), label refinement (`refine_labels.py`, `label_anchors.json`), models, evaluation, repeated cross-validation |
| `diagnostics/` | Every diagnostic analysis of the plan (audit, gates, parent techniques, random split, equal-size comparison, sensitivity analyses, ATT&CK version check) |
| `retrain/` | Fixed training protocol of the deep models |
| `tests/` | Tests, including the frozen fold assignments in `tests/fixtures/` |
| `data/variants/labels/` | Refined (process-tree) labels for both features and strategies |
| `data/processed/labels/` | Label mapping tables |
| `results/` | All result files (fold-level results, predictions, diagnostics, label audit samples and ratings) |
| `paper/diagnostic/` | Manuscript source, `manuscript.pdf`, `supplementary.pdf`, and the scripts that generate every number, table and data figure from `results/` |

## Reproducing the paper's numbers

```bash
pip install -r requirements.txt
python paper/diagnostic/make_numbers.py     # numbers.tex and all tables, from results/
python paper/diagnostic/make_figures.py     # the two data figures
python paper/diagnostic/check_manuscript.py # no hand-typed numbers, references resolve
```

`make_numbers.py` also reads the frozen data cells; rebuilding them requires the raw OTRF recordings (see below). Each generated macro in `paper/diagnostic/generated/numbers.tex` names its source file.

## Raw data

The raw event logs are not redistributed. They are available from the OTRF Security-Datasets repository (https://github.com/OTRF/Security-Datasets). Data locations are set in `src/paths.py`: place (or link) the 61 atomic recordings of the study pool in `data/raw/mordor_atomic/` and the full OTRF/Mordor JSON exports in `data/raw/mordor/`, or set the environment variables `ATOMIC_RAW_DIR` and `MORDOR_RAW_DIR`. Scripts that take `--raw-dir` or `--raw` accept the same folders. Tests that need raw data are skipped when it is absent.

## License

Code: MIT (see `LICENSE`). Labels, audit ratings, analysis plan and results: CC BY 4.0. The OTRF recordings are subject to their own license.

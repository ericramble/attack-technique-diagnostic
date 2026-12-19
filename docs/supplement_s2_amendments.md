---
title: "Supplementary Table S2. Amendments to the pre-specified analysis plan"
---

The analysis plan (`docs/diagnostic_study_plan.md` in the study repository) was first committed on 2026-12-05 before any new experiment. Every later change is a numbered item that keeps the original rule and states its date, its reason and whether it preceded or followed the results it governs. "First commit" is the commit in which the item first appears (`git log -S`); dates are commit dates (UTC+8). Translated from the Chinese plan; the plan itself is authoritative.

**Limits of the time evidence.** Items 1, 2, 11–14, 16 and 17 (eight items) appear in the same commit as the results they govern, so the repository shows only that rule and result were committed together. Items 65–69 were pushed to GitHub in a single push on 2026-12-19, so for them the order of rule (items 65–67) and results (items 68–69) rests on the local commit times. Items 39–52 were pushed on 2026-12-13, before any of their results; GitHub records that push time, but the development repository is private, so readers cannot inspect it. The public release contains the current files only.

Types: **supplement** (an implementation detail the plan had left open), **deviation** (a procedure that differs from the plan), **post hoc** (defined after seeing results; descriptive or exploratory only), **correction** (a data or label error), **record** (results only; no change of rules).

## S2.1 All amendments

| Item | First commit | Relation to results | Type | Content |
|---|-------|----------|-------|------------------------------|
| 1 | `abd5250` 12-05 | before (same commit) | supplement | Fold-local vocabulary rule applied to every cell, including the event-identifier features |
| 2 | `abd5250` 12-05 | before (same commit) | supplement | Simple-model features built on the training folds, no minimum count |
| 3 | `abd5250` 12-05 | — (observation when freezing folds) | record | Strategies A and B have different file folds; no pairing across strategies |
| 4 | `673e973` 12-05 | before (second rating) | deviation | First audit rating AI-assisted; second rater must be human; acceptance rule (binary kappa ≥ 0.60) fixed in advance |
| 5–7 | `776413e` 12-05 | before (template build) | supplement | Template features: same sequences, token rules, vocabulary |
| 8 | `342202d` 12-05 | before (any measurement) | correction | Base64 masking rule hid pure-letter words; fixed with a regression test |
| 9 | `130d0bf` 12-05 | after | record (incl. post hoc) | Agreement results; noise estimated from human ratings as pre-specified; related/other kappa is post hoc |
| 10 | `130d0bf` 12-05 | before (refinement) | deviation | Refinement validated on the 40 human-rated rows only; secondary metric with "related" as positive |
| 11–14 | `39d2d2b` 12-05 | before (same commit) | supplement | Anchor table, propagation, sequence-level labels and output format |
| 15 | `39d2d2b` 12-05 | after | record | Anchor table drafted with generative AI; refinement results and validation |
| 16 | `dc1cd7b` 12-05 | before (same commit) | supplement | Label comparisons on the common attack test sequences |
| 17 | `be13e12` 12-05 | before (same commit) | supplement | Shortcut check for attack versus background and its decision rule |
| 18 | `be13e12` 12-05 | after | record (incl. post hoc) | Shortcut check results; weakness of criterion (ii); within-image analysis post hoc |
| 19 | `ce2a903` 12-05 | after (found while designing learning curves) | correction | Two pairs of byte-identical raw files; all later analyses deduplicated |
| 20 | `ad563ec` 12-05 | before | deviation | Learning curve replaced by an observational analysis and a controlled reduction experiment |
| 21 | `ad563ec` 12-05 | before (deep results returned) | deviation | Deep models not retrained; leaked test sequences excluded at evaluation |
| 22 | `1caada9` 12-05 | after | record (incl. post hoc) | Data-quantity and cross-tool results; same-tool interpretation post hoc |
| 23 | `5d09b66` 12-06 | after | record | First-round deep-model results and architecture comparison |
| 24 | `0161137` 12-10 | before (new results) | deviation | Supervisor's decisions: L1 primary, deep models paused, author review of all anchors, second human rater, main-table evaluation, wording |
| 25 | `0161137` 12-10 | before (new analyses); after (re-analysis of earlier results) | deviation | Nadeau–Bengio and Holm corrections; earlier results re-analyzed and reported alongside the original decisions |
| 26 | `0161137` 12-10 | before | supplement | Near-duplicate scan and handling rules |
| 27 | `0161137` 12-10 | before | deviation (new experiment) | Parent-technique experiment and pre-specified fair comparison |
| 28 | `0161137` 12-10 | before results, conceived post hoc | post hoc | Random-split comparison to quantify the inflation from ungrouped splits |
| 29 | `734d845` 12-10 | after | record | Near-duplicate scan: only the two pairs of item 19 |
| 30 | `e996291` 12-10 | after | record | Parent-technique experiment (original labels) and re-analysis of item 25 |
| 31 | `27ba369` 12-10 | after | record (post hoc) | Random-split results |
| 32 | `6efbd05` 12-10 | after | correction | Record of generative-AI tools; anchor-table description corrected |
| 33 | `9c36966` 12-11 | after | record | Agreement between the two lab members |
| 34 | `d457e17` 12-11 | before (new L1 training) | correction | Author reviewed all 61 anchors, removed 2 speculative anchors; all refined-label results invalidated and recomputed |
| 35 | `f120675` 12-11 | after | record | Recomputed refined-label results and L1 parent experiment |
| 36 | `92db55f` 12-11 | after (existing results only) | deviation (reporting) | Main table uses leak-excluded evaluation; deduplicated retraining as robustness check; separate correction table for released models |
| 37 | `0775ba3` 12-11 | after (documentation) | record | Amendments appendix compiled; eight items found committed together with their results |
| 38 | `8263fd0` 12-11 | after (documentation) | record | Generative-AI declaration drafted |
| 39 | `b97165a` 12-13 | before (items 41–52) | deviation | Supervisor's decisions: title, main line, writing constraints, analyses to add or drop, submission plan |
| 40 | `b97165a` 12-13 | before | supplement | Common settings of items 41–52 (deduplicated data, template features primary, corrections, upper-bound reporting) |
| 41 | `b97165a` 12-13 | before | supplement | Repeated grouped cross-validation (10 × 5) for the simple models, to gain power |
| 42 | `b97165a` 12-13 | before | supplement | Equal-size comparison of refined and original labels |
| 43 | `b97165a` 12-13 | before results, conceived post hoc | post hoc | Random split with L1 labels and identical-sequence shares |
| 44 | `b97165a` 12-13 | before | supplement | Gates at both label levels reported with effect sizes |
| 45 | `b97165a` 12-13 | before | supplement | Template versus event-identifier comparison with NB and Holm |
| 46 | `b97165a` 12-13 | before | supplement | Unseen-template check and handling rule |
| 47 | `b97165a` 12-13 | before | supplement | Technique-identifier residue check and handling rule |
| 48 | `b97165a` 12-13 | before | supplement | Consensus rating of disagreements; author decides unresolved items |
| 49 | `b97165a` 12-13 | before | supplement | Data audit of the two Covenant recordings |
| 50 | `b97165a` 12-13 | before | supplement | T1546 sensitivity analysis |
| 51 | `b97165a` 12-13 | before | supplement | Impact assessment of the items without independent time evidence |
| 52 | `b97165a` 12-13 | before | supplement | ATT&CK v19 check and tactic-level collapse (supplementary) |
| 53 | `7dd0daa` 12-13 | after | correction | Technique identifiers found in templates; masked, templates rebuilt, all template-based simple models re-run |
| 54 | `18d4e8f` 12-13 | after | record | Covenant audit: attacks recorded but executed in memory; one known miss of the refinement rule |
| 55 | `7a815eb` 12-13 | after | record | T1546 sensitivity: decisions unchanged |
| 56 | `b7a058b` 12-13 | after | record | Unseen templates: background behavior of single recordings, not incomplete masking |
| 57 | `8796180` 12-13 | after | record (post hoc) | L1 random split and identical-sequence shares |
| 58 | `7485dc4` 12-13 | after | record | Fixed-fold gate effects; template versus event identifiers not significant after correction |
| 59 | `d58f96c` 12-13 | after | record | Impact assessment: no main conclusion changes under reasonable alternative rules |
| 60 | `ad02fe1` 12-13 | after | record | ATT&CK v19: 37 of 38 current, T1562.004 revoked by T1686; tactic collapse |
| 61 | `bd54a15` 12-14 | after | record | Repeated cross-validation results |
| 62 | `bd54a15` 12-14 | after | record | Equal-size comparison results |
| 63 | `7b5cf70` 12-14 | after | record | Consensus results |
| 64 | `966b962` 12-14 | after | correction | Generative-AI declaration: drawing tool and authorship of the English text corrected |
| 65 | `1b388d9` 12-19 | before (items 66–67) | record | Supervisor's decisions of 2026-12-19; disagreement counts (12 four-category, 9 binary); "seven" corrected to eight items |
| 66 | `1b388d9` 12-19 | before | supplement | Sensitivity of the consensus estimate to the three author-decided items |
| 67 | `1b388d9` 12-19 | before | supplement | Re-check of the 38 identifiers against ATT&CK v20.1 |
| 68 | `c068c46` 12-19 | after | record | Sensitivity: 29–32 of 40 unrelated; main estimate unchanged |
| 69 | `b0af944` 12-19 | after | record | ATT&CK v20.1: identical to v19 for all 38 identifiers |

## S2.2 Amendments that changed a result or a decision

Values are Macro-F1 over the evaluable techniques unless stated otherwise.

| Item | Change | Before | After | Decision changed? |
|---|--------------|----------|----------|------------|
| 19 | Leakage from duplicate files excluded (released models, Strategy A) | BiLSTM 0.058, Mamba 0.060, Transformer 0.029 | 0.031, 0.032, 0.022 | Released Strategy A values roughly halve; corrected |
| 19 | Same (released models, Strategy B) | — | changes ≤ 0.005 | No |
| 19 | Same (random forest, event identifiers, 38 classes, A) | 0.070 | 0.041 | — |
| 21 | Leak-excluded evaluation instead of retraining (checked on simple models) | retrained | leak-excluded | Difference −0.001 to +0.007 |
| 4, 9 | Binary kappa 0.383 < 0.60: noise estimated from human ratings | AI-assisted, 172 rows: 69.8% unrelated (weighted 81.1%) | human, 40 rows: 52.5% (weighted 62.2%) | Primary estimate from human ratings |
| 33 | Second human rater | — | 75.0% unrelated (weighted 80.3%); human–human binary kappa 0.538 | Noise reported as the range of the two raters |
| 63 | Consensus of the two raters | range 52.5%–75.0% | 75.0% (Wilson 59.8%–85.8%; weighted 80.3%) | Consensus is the primary estimate |
| 25 | Architecture gate with NB-corrected intervals | 3 of 8 settings passed | 0 of 8 | **Yes**: architecture comparison descriptive only |
| 25 | Deep models versus random forest (48 comparisons) | 0 significantly higher, 6 lower (uncorrected) | gate failed; no test | **Yes**: "significantly lower" no longer a decision |
| 25 | Label factor (64 comparisons) | see item 34 | NB + Holm: 0 significant | No |
| 34 | Refined (L1) attack sequences after anchor review | A 182, B 443 | A 180, B 441 | — |
| 34 | Shortcut check A, RF criterion (i), original t interval | [−0.019, 0.236], fail | [0.017, 0.233], pass | Changed under the original rule; under NB + Holm still fails, which is used |
| 34 | Data-reduction experiment, original labels, RF (recall difference) | 0.041 [0.006, 0.075] | 0.027 [0.003, 0.051] | No (effect still detected) |
| 36 | Best value cited in the text | 0.085 (deduplicated retraining) | 0.078 (main table, same cell) | 0.085 only in the robustness check |
| 53 | Technique identifiers masked in templates | — | simple-model Macro-F1 changes ≤ 0.007, Top-1 ≤ 0.009 | No decision changed |
| 58 | Template minus event identifiers, LR, 38 classes, A | +0.039, significant with uncorrected t interval | not significant after NB + Holm (adjusted p 0.399) | **Yes**: no improvement claimed |
| 61 | Sub-technique gate for simple models | 0 of 8 (fixed folds) | 3 of 8 (repeated cross-validation) | Reported side by side; fixed folds remain the main analysis |

## S2.3 Post hoc analyses (labelled as such in the paper)

Items 9 (related/other kappa), 18 (within-image shortcut analysis), 22 (same-tool interpretation), 28, 31, 43 and 57 (random split, with original and L1 labels, and identical-sequence shares).

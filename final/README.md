# CAP-SIS final work

**Submission entry: [Start here](START_HERE.md), from `main` or the exact submitted commit.**
`codex/final-release` preserves an older snapshot of the same deployed model.
Current evidence release: `capsis-requested-only-reference-2026-12-04` (original release tag preserved). This directory identifies the final
selected system and its results. Earlier studies are [experiments](../experiments/README.md).

## Selected system

The website uses the frozen **10-input decision tree + downstream allocator**.
The tree supplies the classification; section assignment preserves that category.
Requested-section decisions stay within requested CRNs; another-section decisions
receive feasible alternatives. Explicit any-section permission is respected.
Missing evidence, new-section/rejection predictions and standing concerns go to
staff. No official registrations are written automatically.

**Website model vs. recommendation.** The website runs the frozen 10-input tree so
the Fall results stay reproducible; the recommendation for the next release is the
3-input tree (PR #90, [input-set decision](INPUT_SET_DECISION.md)). The standalone
capacity policy runs in the same prospective trial and is considered before either
tree if it leads on access and balance and passes the safety checks
([prospective protocol](PROSPECTIVE_COMPARISON.md)).

- Model: [`pr70_tree.json`](../web/workflow/model_artifacts/pr70_tree.json)
- Adapter: [`pr70.py`](../web/workflow/pr70.py)
- Allocation policy: **`tree-classification-preserved-v1`**
- Shared capacity policy: **`shared-physical-vacancies-v2`**
- Fitted tree SHA-256: `6145dfbcc06f988e9af6a37c3e5d97b539b4f4381aeba0973667b032d031b462`
- [Release manifest and fingerprints](manifest.json)
- [Policy details](../docs/allocation-priority-policy.txt)

Source code stays in its working locations so deployment, imports and migrations
continue to work. Historical models and earlier policies are not final alternatives.

## Final Fall evaluation

The retrospective Fall evaluation covers **188 requests from 145 students**. The fitting audit found zero Fall requests in training. Earlier Fall results were already available while the system evolved, and the replay reconstructs starting occupancy. [Dated evaluation record](../docs/data-validity-check.txt)

| Outcome | Department | Final CAP-SIS |
|---|---:|---:|
| Course supported | 181 | **158** |
| Requested/preferred section | 122 | 114 |
| Other section | 59 | 44 |
| Rejected | 7 | 0 automatic |
| Unresolved staff reviews | 0 | **30** |
| Mean physical occupancy imbalance | 27.29 pp | 28.68 pp |

Our 158 comprises **150 new suggestions + 8 existing-registration confirmations**.
Exact department CRN agreement is **101/188 (53.7%)**. Frozen tree category
agreement is separately **127/188 (67.55%)** against interpreted labels.
These different metrics must not be substituted for one another.

- [Complete Fall results](results/fall/results.json)
- [Per-course section distributions](results/fall/section-distribution.txt)
- [Balance comparison with department](results/fall/department-balance.json)

## Main baseline comparison

The predictor/reference suite contains **eight method families including ours**: four fitted ML families and
four simple/statistical references. Seven deterministic methods plus 20 random
seed runs give 27 base configurations; four neighboring settings give 31 in total.
The table also includes the separately run standalone capacity policy. Its paired result
is outside the 31 suite configurations.

The new naive rule is: **give a requested section if it fits and has verified space;
otherwise staff review**. No unrequested alternatives, learned model, scoring,
balance search or allocator. It processes oldest known submissions first while
checking shared resources and conflicts; missing/equal timestamps do not establish
a verified admission order. Explicit any-section consent is honored.

| Method | Course supported | Reviews | Exact department CRNs | Imbalance ↓ |
|---|---:|---:|---:|---:|
| Decision tree + allocator (deployed) | 158 | 30 | 101 | 28.68 pp |
| **Standalone capacity policy (no allocator)** | **160** | **28** | 90 | **24.73 pp** |
| Previous base-input tree + allocator | 142 | 46 | 73 | 28.05 pp |
| Random forest + allocator | 137 | 51 | 97 | 27.76 pp |
| Gradient boosting + allocator | 135 | 53 | 92 | 28.72 pp |
| Requested-section-only rules (no allocator) | 133 | 55 | 104 | 29.19 pp |
| Always requested + allocator | 133 | 55 | 105 | 29.08 pp |
| Per-course majority + allocator | 120 | 68 | 78 | 27.90 pp |
| Training-frequency random + allocator, 20-seed mean | 107.85 | 80.15 | 67.90 | 27.97 pp |

The complete selected pipeline supports 25 more requests than this naive rule,
with 25 fewer reviews. Access difference +13.30 pp, paired student-cluster 95%
interval [8.29,18.91]. The naive rule matches three more exact department CRNs;
the selected pipeline has a 0.51 pp smaller occupancy gap. These are complete-
system outcomes, not evidence that learning alone caused the gain.

The standalone policy leads on the stated priorities in this retrospective replay.
CAP-SIS retains **26 more preferred-section outcomes** (114 vs. 88) and **11 more
exact department CRNs** (101 vs. 90). The access difference for CAP-SIS minus the
standalone policy is **−1.06 pp** (paired student-cluster 95% interval **−3.65 to
+1.49 pp**). The interval leaves the access advantage uncertain beyond these cases.
Keep the frozen release as supervised decision support and evaluate the standalone
policy first as the simpler replacement candidate. [Paired standalone run](../experiments/model-studies/Retrospective%20capacity%20diagnostics/stronger-standalone-rule.json)

[Comparison](results/baselines/Comparison.txt),
[actual requested-only run](results/baselines/requested-only.json),
[base results](results/baselines/results.json),
[settings/uncertainty](results/baselines/sensitivity.json),
[protocol](../docs/requested-only-baseline-protocol.txt).
Fall was inspected before this reference was designed. Its code/specification
were frozen before its first run; that does not establish pre-Fall design or a
new untouched evaluation. Earlier outcomes and chronology are retained.

## Application, demo and review

- [Grader's first-ten-minutes guide](GRADER_GUIDE.md)
- [Verified and open evidence checks](GRADING_REVIEW.md)
- [Run the website](../README.md#run-it-locally)
- [Current workflow](../docs/current-workflow.txt)
- [Student form, package and model inputs](../docs/ml-inputs.md)
- [Demo walkthrough](../DEMO_FALL%202026-2027_Walkthrough/README.md)
- [RESIS extension](../integrations/resis-connector/README.md)
- [Application criterion evidence](../docs/final-review.json)
- [Review PDF](../output/pdf/CAP-SIS-grading-readiness.pdf)
- [Clean-environment reproduction receipt](../docs/reviewer-clean-reproduction.json)

The cohort is retrospective and its initial occupancy is reconstructed. Department
decisions may use additional information. Thirty unresolved reviews are not
automatic rejections. No prospective accuracy, numeric labor saving or academic
eligibility guarantee is claimed. Private student data and reviewer packets stay
outside Git.

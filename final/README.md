# CAP-SIS final work

**Authoritative release: `codex/final-release`, consolidated into `main`.**
Release identity: `capsis-final-2026-12-03`. This directory identifies the final
selected system and its results. Earlier studies are [experiments](../experiments/README.md).

## Selected system

The website uses the frozen **10-input decision tree + downstream allocator**.
The tree supplies the classification; section assignment preserves that category.
Requested-section decisions stay within requested CRNs; another-section decisions
receive feasible alternatives. Explicit any-section permission is respected.
Missing evidence, new-section/rejection predictions and standing concerns go to
staff. No official registrations are written automatically.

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

Same archived cohort: **188 requests / 145 students**.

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

## Final baseline comparison

Every tested upstream predictor feeds the same downstream assignment and safety
checks. The allocator is never evaluated as a standalone predictor.

| Predictor + same allocator | Course supported | Staff reviews | Exact department CRNs | Imbalance ↓ |
|---|---:|---:|---:|---:|
| **Our frozen tree** | **158** | **30** | 101 | 28.68 pp |
| Previous base-input tree | 142 | 46 | 73 | 28.05 pp |
| Random forest | 137 | 51 | 97 | 27.76 pp |
| Gradient boosting | 135 | 53 | 92 | 28.72 pp |
| Always requested | 133 | 55 | 105 | 29.08 pp |
| Per-course majority | 120 | 68 | 78 | 27.90 pp |
| Training-frequency random, 20-seed mean | 107.85 | 80.15 | 67.9 | 27.97 pp |

Our pipeline supports the most courses and leaves the fewest unresolved reviews
among these configurations. It does not lead every metric. Given course access
first, then balance and exact matching, this observed trade-off favors our system.
All 26 runs passed supplied physical-capacity and timetable checks; all solves
completed their objectives. The frozen deployed model was not refitted or replaced.

- [Comparison and exact reproduction instructions](results/baselines/Comparison.txt)
- [Aggregate baseline results and recipes](results/baselines/results.json)

## Application, demo and review

- [Grader's first-ten-minutes guide](GRADER_GUIDE.md)
- [Strict provisional grading self-audit](GRADING_REVIEW.md)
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
outside Git. Spring investigations remain separate from this final Fall result.

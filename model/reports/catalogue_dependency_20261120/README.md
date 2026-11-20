# Catalogue dependency: completed 34-versus-35 input comparison

The new catalogue relationship did **not show a reliable improvement**. Retain the
34-input model as the reference; this experiment does not promote the augmented model.
Both the code and bounded protocol were committed at
`18aca81dc6837b2d841a043c3bcc8e849ae0649b` before fitting.

## Exact scope and inputs

All profiles use the same original 930 development requests, 470 students and historical
targets. The 34 baseline input values were reused unchanged from the frozen checklist
study. All control predictions and outer fold memberships reproduced that study exactly.
The original 68.3% historical run lacks a feature manifest; it is not the controlled
comparison here.

| Profile | Inputs |
|---|---|
| full34 | The original 34 named predictors |
| catalogue35 | Those 34 plus `catalogue_listed_prerequisite_for_required_course` |
| availability35 | Those 34 plus `catalogue_dependency_recorded`, a coverage-only diagnostic |

The four sparse student-claim fields from the earlier 38-input experiment are excluded
from all three profiles here to isolate the new addition. The 22 explicit checklist
evidence columns are not 22 populated new predictors and are not included automatically.

The relationship means the requested course appears in the available parsed prerequisite
expression of a later required course of the student's major. It does not establish that
the student needs that later course, has not completed it, or cannot use an OR alternative.
Zero means no relationship was found in the available parsed source, not proof of no
dependency anywhere. The 2025-26 catalogue/cohort applicability and original publication
timing remain uncertified.

| Term | Recorded relationship | No reference in parsed source | Unknown |
|---|---:|---:|---:|
| 202520 | 0 | 0 | 182 |
| 202610 | 65 | 363 | 35 |
| 202620 | 35 | 184 | 66 |
| Total | 100 | 547 | 283 |

The 202520 term uses an earlier catalogue edition, so its new relationship values are
unknown. The full 930-row new feature matched the independent department source audit
exactly before fitting. Availability is 1 for the 647 recorded values and 0 for the 283
unknowns; it is a diagnostic of coverage, not an academic priority.

## Student-grouped development results

The fixed protocol uses seed 0, five outer student folds, five inner student folds choosing
depth 2/3/4/5 by accuracy with smaller-depth ties, leaf 5, no class weighting and a .70
new-section threshold. Extra-column availability selection and category encoding fit inside
each inner/outer training partition. Forest and boosting settings were fixed references.

| Model | 34-input accuracy | Catalogue 35 accuracy | Availability 35 accuracy |
|---|---:|---:|---:|
| Majority | 57.63% | 57.63% | 57.63% |
| Decision tree | 67.74% | 67.96% | 67.85% |
| Random forest | 73.23% | 72.58% | 72.80% |
| Gradient boosting | 74.41% | 74.09% | 74.09% |

| Model | 34-input balanced accuracy / macro F1 | Catalogue 35 balanced accuracy / macro F1 | Availability 35 balanced accuracy / macro F1 |
|---|---:|---:|---:|
| Decision tree | 55.69% / 59.71% | 55.86% / 59.91% | 55.74% / 59.77% |
| Random forest | 63.15% / 64.76% | 62.42% / 64.16% | 62.78% / 64.44% |
| Gradient boosting | 68.49% / 70.82% | 68.35% / 70.66% | 68.88% / 70.59% |

Catalogue-minus-control paired student bootstrap differences in accuracy:

| Model | Difference in percentage points | 95% interval |
|---|---:|---:|
| Decision tree | +0.22 | -0.34 to +0.84 |
| Random forest | -0.65 | -1.67 to +0.32 |
| Gradient boosting | -0.32 | -1.66 to +0.99 |

The tree difference is two additional correct requests. Against availability-only, its
difference is just +0.11 points (-0.54 to +0.76). The other models also show no clear
advantage over that diagnostic. The intervals resample students from fixed out-of-fold
predictions; they do not cover all training or future-semester uncertainty.

None of the five augmented outer trees or the final augmented development tree split on
the catalogue field. None of the corresponding availability trees split on its indicator.
The final selected depths were 4 / 5 / 4 for full34 / catalogue35 / availability35. Changes
in existing-feature tie-breaking and inner depth selection are compatible with the small
tree score changes; these results do not show that the tree learned the new relationship.
The raw text export's leaf labels must be interpreted with the .70 recommendation threshold.

## Later-semester checks

For each evaluation term, training uses earlier terms only and removes all evaluation
students before inner selection/fitting. These are separate development diagnostics,
not untouched holdouts. Training has 121 requests for 202610 (61 removed) and 441 for
202620 (204 removed); evaluation has 463 and 285 requests respectively.

For 202610 all profiles reproduce identical predictions: the training term has no catalogue
coverage, so both extra inputs are excluded. Tree accuracy is 63.07%, forest 62.85%, boosting
56.59%, against majority 62.85%.

| 202620 model | Full34 accuracy / balanced accuracy / macro F1 | Catalogue35 accuracy / balanced accuracy / macro F1 | Availability35 accuracy / balanced accuracy / macro F1 |
|---|---:|---:|---:|
| Decision tree | 55.44% / 50.71% / 44.22% | 54.74% / 49.92% / 43.23% | 51.93% / 43.34% / 39.34% |
| Random forest | 64.56% / 48.38% / 45.67% | 64.91% / 46.15% / 41.61% | 63.16% / 45.60% / 41.43% |
| Gradient boosting | 56.14% / 33.23% / 33.37% | 57.89% / 35.95% / 37.06% | 56.49% / 34.37% / 34.84% |

Majority accuracy is 55.44%. Catalogue forest gets one additional request correct, while
balanced accuracy and macro F1 worsen. Boosting has a small forward gain, while grouped
accuracy declines. These mixed results do not establish a consistent benefit.

## Validation, limitations and next step

65 targeted tests and Ruff passed. All 45 saved outer model/profile/fold prediction checks
reproduced; student/time separation held; original control predictions and exact folds
matched the prior frozen run. Source hashes matched before and after fitting. Fitted models,
probabilities, fold membership and research-only development trees are retained privately.

No final-term scoring, seed/depth-grid/threshold search after results, source-label changes,
live-data updates, deployment or allocation-policy changes occurred. Term 202710 was already
inspected and remains excluded; no live 202720 responses were read. These are historical
department-decision agreement results. Request-time schedule/capacity provenance remains
uncertified, and uncertain targets remain: tree unflagged accuracy is 61.69% vs 61.99%.
No claim of leakage-free deployment or real-world allocation superiority follows.

The next useful milestone is the existing primary main-tree staff audit: adjudicate sampled
agreements/disagreements and obtain dated graduation/degree, prerequisite, original-holding
and authorized-budget evidence. The source audit found sparse self-reports and candidate
override/enrollment records, not a completed 22-field historical checklist. Repeated
parameter tuning cannot supply those missing facts.

## Reproduction

Private output: `model/outputs/catalogue_dependency/20261120_frozen_34_vs_35`.
From the repository root with the model environment active:

```powershell
$env:PYTHONPATH = 'model;web;pipeline'
python -m capsis_model.catalogue_study --historical-research --source-run COMPLETED_FROZEN_CHECKLIST_RUN --root PRIVATE_MODEL --original ORIGINAL_POST_REVIEW_RUN --raw-root PRIVATE_FORM_FOLDER --out model/outputs/catalogue_dependency/NEW_RUN
python -m capsis_model.checklist_retraining --historical-research --run-prepared --out model/outputs/catalogue_dependency/NEW_RUN
```

The first step freezes source/code/catalogue hashes and the prepared table without fitting;
the second fits it once and rejects changed sources/code. A fresh run is for reproduction
or a separately justified study, not repeated selection of a favorable score. Full aggregate
class metrics, confusion matrices and fold settings are in `results.json`; identity-free
attestation is in `attestation.json`. Student rows, source paths and raw notes are not committed.

# Checklist retraining: available data and actual results

The bounded paired run completed on the original **930 development requests / 470 students**.
The original request IDs and historical targets were preserved exactly. The control uses the
original 34 input names reconstructed by current code. The old 68.3% run lacks an input manifest,
so the new 67.74% control is the comparison for this experiment, not an exact old-run reproduction.
The protocol and implementation were committed at `2c278fa5f2d34d8f8d1c24d90e5de8c7a24221b3`
before any fitting. No final-term evaluation or new tuning followed these results.

## What was added, and what could actually be learned

The importer now supports 22 explicit verified request-level facts. They cover graduation
status/need/delay, verified major requirements and progression effects, repeat need,
prerequisite/major/class eligibility, approved exceptions, verification, current course holdings,
section changes, equivalents, authorized course budgets, addition permission and schedule
verification/changes. They are described exactly by `CHECKLIST_FIELDS` in
`capsis_model/checklist_inputs.py`. These fields extend the data contract; they have **zero
populated verified historical records** and were therefore excluded from model fitting.

Four separately named student-reported fields could be recovered from the original student
master sheet, linked by term/course/form and both submission timestamps. Only **11 of 930
requests (1.18%)** had any such usable claim. Staff tabs and merged student/staff note flags
were excluded. No raw identifiers were rehashed and source data were not edited.

| Recovered self-report | Recorded yes | Recorded no | Unknown |
|---|---:|---:|---:|
| Graduating this term | 0 | 1 | 929 |
| Course needed for graduation | 2 | 0 | 928 |
| Course required for major | 6 | 0 | 924 |
| Repeat request | 3 | 0 | 927 |

All recoverable claims were in 202610. The available 202620 forms did not ask the free-text
Notes question; the configured 202520 master exports were unavailable. An unmentioned fact
remains unknown. A repeat request does not verify repeat necessity; a graduation claim does
not verify graduation eligibility. Vague “graduate on time,” “undergraduate” and graduate-course
restriction text do not establish current graduation status. Export editing history remains
uncertified. Claim missingness can also encode which form was used.

Candidate-section facts (specific section feasibility, alternative schedule fit, shared rooms,
occupancy and concrete authorized allocation proposals) belong in the option evidence and
canonical allocation workflow. They have not been certified by adding request columns.

## Paired student-grouped development results

Both profiles use the same five outer student folds. Tree depth is selected inside each outer
training partition using five inner student folds, the fixed 2/3/4/5 grid, leaf 5, no weighting
and a 0.70 new-section recommendation threshold. Extra-column selection and categorical
encoding use each training partition only. Forest and boosting settings were fixed references.

| Model | Full34 accuracy | With available claims | Full34 balanced accuracy | With claims balanced accuracy |
|---|---:|---:|---:|---:|
| Majority | 57.63% | 57.63% | 25.00% | 25.00% |
| Decision tree | 67.74% | 67.96% | 55.69% | 56.50% |
| Random forest | 73.23% | 72.90% | 63.15% | 62.60% |
| Gradient boosting | 74.41% | 74.41% | 68.49% | 68.49% |

Tree macro F1 changed from 59.71% to 60.17%; forest from 64.76% to 64.25%; boosting stayed
70.82%. The tree difference is only two additional correct requests. Its paired student
bootstrap difference is **+0.22 percentage points, 95% interval −0.52 to +0.95**. Forest is
−0.32 points (−1.20 to +0.53). These intervals resample the fixed out-of-fold predictions,
not all uncertainty from retraining or future semesters.

**No recovered claim was used in a split in any of the five outer trees, the later forward
tree or the final development tree.** Adding columns can change feature tie-breaking and
inner depth selection. The small metric movement is not evidence that the tree learned
graduation/repeat logic. The final augmented development tree selected depth 4.

## Chronological checks with returning students removed

These are separate development diagnostics, not new holdouts. Train only on earlier terms,
and remove all students who appear in the evaluation term before inner selection or fitting.

| Evaluation term | Earlier requests after purge | Removed requests | Evaluation requests | Majority | Tree full34 / claims | Forest full34 / claims | Boosting full34 / claims |
|---|---:|---:|---:|---:|---:|---:|---:|
| 202610 | 121 | 61 | 463 | 62.85% | 63.07% / 63.07% | 62.85% / 62.85% | 56.59% / 56.59% |
| 202620 | 441 | 204 | 285 | 55.44% | 55.44% / 51.93% | 64.56% / 63.51% | 56.14% / 56.14% |

On 202620, tree balanced accuracy fell 50.71% → 43.34% with the augmented matrix; forest
48.38% → 45.76%. The 202610 training partition has no available claims, so the augmented
fit correctly excludes every extra field and reproduces the control.

Grouped crossfit boosting is the strongest reference in this run; full34 forest transfers
better to 202620. Neither is established as the best real-world allocation policy. There is
**no reliable improvement from the recovered claims**, and the augmented model is not promoted.

## Limitations and next concrete step

Historical schedule/capacity request-time provenance and master editing history remain
uncertified. The original targets include uncertain labels: tree unflagged accuracy was
61.69% / 61.99% and boosting 69.23%. These results must be described as retrospective
department-decision agreement. They do not establish correct staff reasoning, leakage-free
deployment or superiority of allocations. Term 202710 was previously inspected and excluded;
no live 202720 response data were read.

The next useful work is department verification of archived, pre-decision checklist facts
and labels, starting with the existing main-tree staff review packet. Do not invent facts
from the eventual decision or present current recollection as a historical request-time
snapshot. An empty, private 20,460-row request/field evidence template was produced for the
930 requests. Filled records require archived evidence, identity matching, availability by
an evidenced cutoff and verifier references. The validator checks those supplied records;
it does not independently authenticate them. Keep unsupported fields unknown.

## Reproduction and artifacts

From the repository root with the model environment active, prepare a fresh private output:

```powershell
$env:PYTHONPATH = 'model;web;pipeline'
python -m capsis_model.checklist_retraining --historical-research --root PRIVATE_MODEL --original ORIGINAL_POST_REVIEW_RUN --raw-root PRIVATE_FORM_FOLDER --out model/outputs/checklist_retraining/NEW_RUN
python -m capsis_model.checklist_retraining --historical-research --run-prepared --out model/outputs/checklist_retraining/NEW_RUN
```

The first command freezes features, source/code hashes, coverage and package versions without
fitting. Optionally supply `--evidence` to that preparation step for the long-form evidence
contract; blank fields stay missing. The second command fits the frozen study once and
rejects changed inputs/code. Use a fresh output directory for a separately justified study;
do not rerun repeatedly to select a lucky score.

The private run is `model/outputs/checklist_retraining/20261120_frozen_main_tree`.
It retains exact split membership, probabilities, fitted fold models and a final research-only
development tree for each profile. Apply `trees.recommend(..., bar=0.7)` when interpreting a
tree: exported text contains ordinary leaf labels and does not itself encode that threshold.
Raw notes, feature rows, private source paths and student-level predictions are not committed.
Aggregate metrics, precision/recall, confusion matrices and settings are in `results.json`.

Validation: 58 targeted checklist/cohort/training-regression/capacity/schedule tests passed;
Ruff passed. All 30 saved outer model/profile/fold prediction checks reproduced exactly.
Source hashes matched before and after training; zero original labels were changed.

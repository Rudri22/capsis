# Training improvement study

The capacity-population fix is a separate, completed accounting correction.
This study tests whether training changes improve the approved 34/11 trees.
It does not change approved input names, recorded labels, PR #53, prerequisite
policy, advisory clashes, E4 priorities, or the staff-review treatment of new
section and rejection predictions. Existing fitted baselines are preserved.
All generated models, predictions and results belong in ignored `local-output`.

## Experiments

`tune_trees.py` tests 144 parameter combinations per schema/input version:
depth 2/3/4/5/6/8, minimum leaf 3/5/10/20, no/moderate/balanced class weighting,
and new-section threshold 0.5/0.7. Thresholds are experimental decision rules,
not calibrated probabilities. The original depth-selected tree is included.

Selection maximizes macro F1 subject to no decrease in inner-validation
accuracy and no increase in erroneous rejection predictions relative to the
original training procedure. Five outer student-grouped folds evaluate the
entire selection procedure. Encoding and weights are fitted within each
training fold. An outer-fold guardrail failure is recorded, not suppressed.
The final candidate is fitted on all 930 rows after the same selection rule
is applied to the training-only folds. No Fall features or outcomes enter
parameter selection; data fingerprints may be checked.

`audit_tree_transfer.py` checks transfer to later training semesters. Students
appearing in each later term are purged from that fold's earlier training data.
These checks documented that better mixed-term validation did not reliably
transfer across terms.

`tune_temporal_trees.py` repeats the same search grid using chronological
development splits: Spring 2024–25 to Fall 2025–26, then the earlier two terms
to Spring 2025–26. After student purging these train on 121 and 441 requests
and validate on 463 and 285 requests respectively. Those validation scores
select parameters and must not be described as independent test estimates.
The second experiment and its motivation are reported alongside the first;
the first experiment is not hidden because its Fall results deteriorated.

`build_allocator_baseline.py` makes an explicitly labelled research comparator
that sends a constant requested-section category into the unchanged constrained
PR #53 allocator. It fits a DummyClassifier on the actual recorded labels;
it does not invent or overwrite labels. This comparator bypasses learned
category routing, is not an approved tree replacement, and does not establish
unknown eligibility or permission to bypass staff review in the real system.

## Running locally

With an existing verified original replay and updated preparation:

```powershell
.\.venv\Scripts\python.exe last-and-final-system/tune_trees.py --feature-version original --output local-output/new-study/original/models
.\.venv\Scripts\python.exe last-and-final-system/tune_trees.py --feature-version updated --updated-inputs <updated-preparation> --output local-output/new-study/updated/models
.\.venv\Scripts\python.exe last-and-final-system/audit_tree_transfer.py --updated-inputs <updated-preparation> --output local-output/new-study/forward-audit
.\.venv\Scripts\python.exe last-and-final-system/tune_temporal_trees.py --feature-version original --output local-output/new-study/temporal-original/models
.\.venv\Scripts\python.exe last-and-final-system/tune_temporal_trees.py --feature-version updated --updated-inputs <updated-preparation> --output local-output/new-study/temporal-updated/models
.\.venv\Scripts\python.exe last-and-final-system/build_allocator_baseline.py --output local-output/new-study/allocator-baseline/models
```

Replay any selected artifact directory using `run_prepared_fall.py --run
<original-replay> --models <model-directory> --results-output <new-directory>`.
Supply `--updated-inputs <updated-preparation>` for updated-input artifacts.
That command preserves noncohort seats and checks main and expansion-scenario
room counts. Choose new output directories; do not overwrite prior evidence.

## Interpretation

Fall 202710 was previously examined. These are retrospective development
experiments, not untouched test results. Source features still include
historical reconstruction, and archive timing remains unverified. Better
training-validation scores alone are insufficient for a model replacement.
Compare course suggestions, verifiable requested sections, staff reviews and
physical-room balance on the same corrected resource population.

The experiments did not establish a clear replacement for the approved
system. The constant-category comparator remains an experimental diagnostic;
no conclusion about the benefit of changing tree routing is included here.
Department review and independent validation are still required before a
replacement can be recommended. No inference default or staff-review policy
was changed by these studies.

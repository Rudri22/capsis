# Selected 34-input decision tree

| Development semester | Requests |
| --- | ---: |
| Spring 2024–2025 | 182 |
| Fall 2025–2026 | 463 |
| Spring 2025–2026 | 285 |
| Total | 930 |

The original student-grouped five-fold evaluation reproduced **630 of 930
exact decision matches (67.7%)**. The final development fit uses the same
34 inputs and all 930 requests above. Grouped validation selected depth 4
on development data. The fitted tree matches 648 of 930 decisions on its own
training data (69.7%). These are two measurements of development performance.
The separate [Fall 2026–2027 test](semester_test.md) scored this frozen tree.
The [results summary](results_summary.md) links the complete aggregate
breakdowns for training, prediction, section balance, and human intervention.

## Run the frozen model

The [selected tree release](../../released/selected_tree.json) contains the
34-input model's splits, missing-value directions, category encoding and leaf
recommendations. Rudy and Karen El Helayel contributed to the model work.

```bash
python model/scripts/run_released_tree.py prepared_features.csv recommendations.csv
```

Use the prepared request-level feature columns listed in the release. The
command writes recommendations in input order and sends denial predictions
to human review. The release contains no training rows, student identifiers,
historical predictions or serialized Python objects. The original fitting
artifact and holdout schedules are stored privately. CAP-SIS still uses its
separate allocator for live placement and timetable checks.

## Reproduce the run

From the repository root with `model/requirements.txt` installed, obtain the
original pseudonymized cohort from the private feature 36 review packet
(`request_worklist.csv`). The runner reads only its ordered request ID, student
pseudonym, and term columns. It checks the observed cohort counts and the
original five-fold confusion matrix.

```bash
git fetch origin refs/pull/60/head
python model/scripts/fit_selected_tree.py --clean /private/clean --resis /private/resis --schedules /private/request_time --cohort /private/request_worklist.csv --out model/outputs/selected_tree
```

The runner loads feature code and rules from the pinned source revision in
[development_results.json](development_results.json). Its output directory must
be new. Keep the fitted artifact, rules, and request-level review in private
storage. The aggregate results and file fingerprints are tracked here.

## Review the mismatches

The initial review covers all 300 held-out-fold disagreements.
See [mismatch review](mismatch_review.md) for findings and remaining evidence.
Record sources before changing any training target. Staff make final denial
decisions. Keep development evidence separate from any future final test.

See [balance guard and retraining check](balance_recheck.md) for the transfer
constraints and the controlled development comparison.

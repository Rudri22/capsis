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
Fall 2026–2027 was excluded from this run and had already been inspected in
earlier work.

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

Review the 300 held-out-fold disagreements before judging changes to the tree.
Start with the 23 disagreements about course access. Then check the 137 where
the tree preferred the requested section over the department's alternative.
Use the remaining 140 to check recorded decisions and section-opening evidence.
Record the source and outcome of each review. A documented correction, a valid
department constraint, and a feasible alternative placement are different
findings. Staff make final denial decisions. The review results are development
evidence and should be kept separate from any future final test.

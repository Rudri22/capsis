# Selected tree: baseline comparison and semester checks

This review uses the tree selected in [PR #64](https://github.com/Rudri22/capsis/pull/64) and aggregate results already recorded in [PR #58](https://github.com/Rudri22/capsis/blob/85caf4dcb17e2f10da740465b0a79949d5891ef1/model/reports/catalogue_dependency_20261120/README.md). It did not fit models or score new cases.

## Verify what is being compared

The preserved original 34-input study covers 930 requests from 470 students. Rudy's selected-tree report reproduces 630/930 exact action matches. Comparing the tracked aggregate files shows:
- the same ordered 34 feature names, tree confusion matrix, five fold sizes and selected fold depths;
- the same tree confusion matrices in the Fall 2025–26 and Spring 2025–26 student-purged chronological checks.

These matches support the link between the studies. They do not independently verify identical private request-level fold membership, input values or targets. The original private backup and the selected artifact should be checked before asserting byte-level or row-level identity.

Sources: [selected-tree development receipt](selected_tree/development_results.json), [selected-tree detailed results](selected_tree/evaluation_details.json), and [PR #58 aggregate results](https://github.com/Rudri22/capsis/blob/85caf4dcb17e2f10da740465b0a79949d5891ef1/model/reports/catalogue_dependency_20261120/results.json).

## Grouped development prediction comparison

Five student-grouped folds; 930 historical requests. Percentages measure agreement with recorded staff actions.

| Model | Accuracy | Balanced accuracy | Macro F1 |
| --- | ---: | ---: | ---: |
| Majority | 57.63% | 25.00% | 18.28% |
| Decision tree | 67.74% | 55.69% | 59.71% |
| Random forest | 73.23% | 63.15% | 64.76% |
| Gradient boosting | 74.41% | 68.49% | 70.82% |

The selected depth-4 tree was fitted on the full 930 requests after validation; 69.7% is its training fit, not another held-out score. The cross-validation results are from separate fold-fitted models. Higher historical agreement does not establish a better allocation.

## Private backup verification and paired comparison

On 28 November, Karen's preserved private-data ZIP was opened locally without publishing case records. The 61 payload files present matched the freeze-manifest SHA-256 values; the 52 absent files are the expected project code and restoration helper excluded from the data-only ZIP. The 34-input CSV has 930 rows and all 34 named columns. The saved out-of-fold predictions have 930 unique request IDs and 470 students, each confined to one outer fold. Model accuracy values below were recalculated directly from those predictions and matched the saved report.

This verifies the original comparison and its internal fold grouping; it does not verify row-by-row equivalence to the separate PR #64 full-development fitted artifact. The saved original tree and PR #64 frozen tree have different file hashes, so they must not be described as byte-identical. Different hashes alone do not establish different predictions.

| Paired comparison | Accuracy difference | 95% student-bootstrap interval |
| --- | ---: | ---: |
| Forest minus tree | +5.48 percentage points | +2.54 to +8.47 |
| Boosting minus tree | +6.67 percentage points | +3.37 to +9.97 |

Intervals resample students and all their requests together (10,000 resamples; seed 20261128), using fixed out-of-fold predictions. Models were not refitted; these intervals do not capture all training or future-semester uncertainty. They concern agreement with historical actions, not allocation superiority or staff usability.

Reproduce with the authorized, integrity-verified private data ZIP:
```text
python model/scripts/analyze_frozen_baselines.py PATH_TO_PRIVATE_BACKUP.zip
```
The script emits aggregate counts and metrics only. Do not commit the ZIP, student rows or predictions.

## Earlier-to-later development comparisons

Each run trains on earlier terms with evaluation students removed from training. These are separate development diagnostics, not a blind final test.

| Method | Fall 2025–26 (463 requests) | Spring 2025–26 (285 requests) |
| --- | ---: | ---: |
| Majority | 62.85% | 55.44% |
| Decision tree | 63.07% | 55.44% |
| Random forest | 62.85% | 64.56% |
| Gradient boosting | 56.59% | 56.14% |

Fall training included 121 requests and Spring training included 441 after student purging. These tests use models trained on earlier terms, not the exact final tree fitted on all 930 requests.

In Fall, the tree correctly predicted all 291 recorded requested-section actions, but it also predicted requested section for 171 requests whose recorded action differed. This is 100% recall for that one recorded class, not 100% accuracy across requests or proof that all those recommendations were feasible. A different recommendation can be acceptable; allocation and staff review are needed to judge it.

In Spring the tree's accuracy matched the majority, while its balanced accuracy was 50.71% versus 25% for majority. All three ML models missed the 25 recorded rejection cases in this check. Rejection predictions are routed to staff review rather than treated as automatic denials.

## Separate retrospective semester test of the selected final tree

The saved full-development tree was applied to 189 scored Fall 2026–27 requests out of 240 archived requests. It agreed on 119/189 = 63.0%; the requested-section baseline agreed on 128/189 = 67.7%. This semester had already been inspected, so the result is retrospective, not a fresh blind test. The report does not present forest or boosting results for this same test. See [semester test](selected_tree/semester_test.md).

## Next steps

1. Verify the PR #64 fitted artifact and its case-level inputs and predictions against the now-checked original backup; do not modify the preserved original.
2. Investigate disagreements with staff using [the staff review guide](STAFF_EXPLANATION_REVIEW.md). Distinguish an acceptable alternative from model error or missing facts.
3. Compare allocations under the same constraints with the optimizer alone and the tree-plus-optimizer, and report course access and requested-section matches.
4. Present the interpretability-versus-predictive-performance trade-off honestly. Staff assessment of explanations and usefulness remains pending.

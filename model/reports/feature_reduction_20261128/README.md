# 34 inputs versus reduced tree inputs

Development experiment run 28 November 2026 under the [predeclared protocol](../FEATURE_REDUCTION_PROTOCOL.md). The original selected tree, saved inputs and held-out semester were not changed or scored. The data-only ZIP was used privately; no request-level data or fitted trees are committed.

## What we tested

All approaches used 930 historical development requests from 470 students, the same five saved student-grouped outer folds, depth search 2–5, minimum leaf size 5, and the 70% new-section threshold. All score agreement with recorded staff actions.

- **All 34:** the original reference procedure.
- **Training-fold selection:** a depth-4 selector chose features separately inside each inner and outer training portion, followed by a reduced-input tree. Selected inputs varied by fold. This is an exploratory nested procedure; the selector's depth was informed by prior development.
- **Fixed 11:** the 11 features present in the original full-development fitted tree. Because those features were discovered using the entire development cohort before this test, this estimate has selection bias and is a post-hoc sensitivity check.

## Grouped development results

| Procedure | Exact matches | Accuracy | Balanced accuracy | Macro F1 | Accuracy difference vs all 34 |
| --- | ---: | ---: | ---: | ---: | ---: |
| All 34 | 630/930 | 67.74% | 55.69% | 59.71% | — |
| Training-fold selection | 625/930 | 67.20% | 55.25% | 60.02% | −0.54 points |
| Fixed 11 (post-hoc) | 648/930 | 69.68% | 59.38% | 63.68% | +1.94 points |

The fixed-11 cross-validation result is coincidentally equal in count to the separately reported 648/930 full-tree training fit; they are different evaluations and must not be conflated.

Paired student-bootstrap 95% intervals for the accuracy difference from all 34:
- Training-fold selection: **−2.01 to +0.97 percentage points**.
- Fixed 11, post-hoc: **−0.33 to +4.28 percentage points**.

Intervals resample students with all their requests together, using 10,000 samples and seed 20261128. They condition on the saved fold predictions, do not refit models, and do not measure all training or future-semester uncertainty.

## Per-class recall

| Recorded staff action | All 34 | Training-fold selection | Fixed 11 (post-hoc) |
| --- | ---: | ---: | ---: |
| Requested section | 85.63% | 84.70% | 86.19% |
| Another section | 31.10% | 33.49% | 33.49% |
| New section | 59.35% | 56.13% | 64.52% |
| Rejected | 46.67% | 46.67% | 53.33% |

The rejection class contains 30 requests, so its recall is sensitive to small changes.

## What can be concluded

The training-fold selection procedure produced five fewer matches than the 34-input reference, with an interval including zero. It used 8, 10, 11, 10, and 8 features in the five outer fits. This does not establish a meaningful improvement or prove the unused inputs are useless.

The fixed-11 result is promising for follow-up but was selected using information from the full development dataset, and its paired interval includes zero. It is not an unbiased final result and should not replace the selected tree without a new predeclared evaluation on appropriate later data.

No real allocation comparison, department review, prospective validation, or new blind test was performed. Some historical inputs were reconstructed under the approved retrospective methodology; what will be available in a live workflow is a separate question.

## Verification and reproduction

The all-34 run reproduced **all 930 individual saved tree predictions** and the original five student-grouped folds. The backup's reference inputs, fold assignment file, and the required original model source code were checked against the freeze manifest before execution. Aggregate results and selected feature lists are in [results.json](results.json). The original model and student-level records remain private.

The [implementation](../../scripts/compare_tree_features.py) and protocol were committed before fitting. The implementation file's only subsequent change removed a trailing CRLF introduced during upload to restore the locally executed script's exact bytes; logic did not change. The saved script SHA-256 is recorded in results.json.

```text
python model/scripts/compare_tree_features.py --backup PRIVATE_BACKUP.zip --code-root VERIFIED_ORIGINAL_MODEL_DIR --out NEW_RESULTS.json
```

The code-root must contain the original `capsis_model` source files whose hashes match the private backup's freeze manifest. Use an isolated copy and a new output filename.

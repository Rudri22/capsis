# Experimental analysis and code

Rudy can use this page to assess the model before Karen chooses the final configuration. This folder is kept on `last-and-final` temporarily. It contains the experiments and aggregate analysis; the [system](../last-and-final-system/README.md) and [data](../last_final_data/README.md) remain separate. The system does not import this folder, so it can be removed after model selection.

**No final replacement has been selected.** All experiments use the approved 930 training requests and the same 188 Fall requests from 145 students. Fall was previously examined, so these are retrospective development comparisons. Karen confirmed with staff that the supplied data is available at request time (30 November 2026).

## Latest allocator review rerun

**Start with the [allocator-fix report](docs/ALLOCATOR_REVIEW.md).** It addresses the three department blockers and reruns the same four frozen models on the same 188 requests. All four main plans have zero observed overlaps between new proposals, with no individual course-suggestion gains or losses. Staff review of the corrected allocator is pending; no model is selected.

| Updated inputs | Course suggestions | Room gap in points | Requested-section suggestions | Students with combined new-proposal overlaps |
| --- | ---: | ---: | ---: | ---: |
| before/updated-34 | 150 | 17.88 | 111 | 3 |
| before/updated-11 | 153 | 17.56 | 85 | 4 |
| after/updated-34 | 150 | 17.88 | 110 | 0 |
| after/updated-11 | 153 | 17.70 | 91 | 0 |

[Aggregate fix/rerun evidence](analysis/allocator-review-summary.json). Room gaps use the same 21-course inventory. The earlier allocation studies below are retained as **pre-fix research history**; their model predictions remain unchanged. New student-level review sheets remain local.

## Reading guide

- [Four configurations and reference scores](analysis/four-configurations.json)
- [Category errors, per-category scores, exact leaf evidence and matched-depth checks](analysis/category-analysis.json)
- [Both training experiments, including unsuccessful results](analysis/training-experiments.json)
- [Full-system fixed-depth comparison, gains/losses and room-balance scope](analysis/depth-comparison.json)
- [Source reconciliation and capacity correction](analysis/source-and-capacity-status.json)
- [Constant-category diagnostic and its review-policy limitations](analysis/constant-category-diagnostic.json)
- [All training searches and protocols](analysis/searches/)
- [Historical inspection, plotting and workspace utilities](archive/workspace-utilities/README.md)
- [Superseded results, clearly marked historical](analysis/superseded/)
- [Source fingerprints and publication scope](analysis/evidence-manifest.json)

## Category predictions on the same 188 requests

| Predictor | Category matches | Alternatives recognized | New-section cases recognized |
| --- | ---: | ---: | ---: |
| original-34 | 107/188 (56.9%) | 0/46 | 0/7 |
| original-11 | 100/188 (53.2%) | 24/46 | 0/7 |
| updated-34 | 111/188 (59.0%) | 0/46 | 0/7 |
| updated-11 | 100/188 (53.2%) | 24/46 | 0/7 |
| Training-majority reference | 128/188 (68.1%) | 0/46 | 0/7 |

The reference always predicts requested section, selected from training labels only. It does not allocate or approve seats. The 34-input baselines use depth four; the 11-input baselines use depth five, so their difference cannot be attributed to input count alone. The updated 34 tree groups 43 of the 46 alternative cases in one leaf dominated by requested-section training labels. All seven recorded new-section cases concern EECE 435L; its 37 training examples contain no new-section decisions. These facts explain observed behavior without proving a replacement.

## Earlier fixed-depth full-system comparison before allocator fixes

Only maximum depth changes from four to five for the 34-input candidates. Leaf size, weighting, threshold and allocator rules remain fixed. Both 11-input controls reproduced their saved categories, section suggestions and review explanations.

| Plan | Course suggestions / department placements | Requested-section matches | Students with all selected requests suggested / placed | Room gap in points | Staff reviews | New-section flags |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| department | 181 | 124 | 138 | 17.72 | — | 7 recorded placements |
| baseline/original-34 | 146 | 107 | 107 | 17.88 | 42 | 3 |
| baseline/original-11 | 150 | 82 | 111 | 17.64 | 38 | 3 |
| baseline/updated-34 | 150 | 111 | 111 | 17.88 | 38 | 3 |
| baseline/updated-11 | 153 | 85 | 114 | 17.56 | 35 | 3 |
| depth-five/original-34 | 146 | 83 | 107 | 17.80 | 42 | 8 |
| depth-five/original-11 | 150 | 82 | 111 | 17.64 | 38 | 3 |
| depth-five/updated-34 | 151 | 88 | 111 | 17.72 | 37 | 8 |
| depth-five/updated-11 | 153 | 85 | 114 | 17.56 | 35 | 3 |

Model numbers are suggestions, while department numbers are recorded placements. Preferences are verifiable for 180 requests. Room balance averages the same **21 complete multi-section courses**; lower is more even. EECE 380 and EECE 435L are excluded from that room mean because additional archived sections retain flagged negative original estimates. Their requests remain in every request/student count. These absolute room gaps must not be compared directly with the older 23-course diagnostic below.

The updated deeper tree gains course suggestions for five requests and loses them for four, which receive staff review. It gains nine requested-section matches and loses 32, a net decrease of 23. Of those 32 losses, three move to new-section review and 29 still receive another existing section. A small balance improvement does not establish that this tradeoff benefits students.

**New-section flags are requests, not sections opened.** The current updated 34 tree flags three EECE 655L requests. The deeper tree also flags five EECE 455 requests. Historically, staff placed all eight in existing sections: all five EECE 455 requests received their requested section; two EECE 655L requests received their requested section and one received another section. Staff must judge whether opening a section is justified.

## Earlier training experiments

Phase 1 used nested student-grouped selection across 144 settings per schema/input version. Phase 2 used chronological training-term development selection with overlapping students purged. All results, including failed guardrails and unsuccessful candidates, are retained. Improved development scores did not establish a clear replacement on Fall.

| Experiment / configuration | Category agreement | Course suggestions / dept. placements | Preferred sections | Room gap in points, 23-course diagnostic |
| --- | ---: | ---: | ---: | ---: |
| department | — | 181 | 124 | 20.47 |
| baseline/original-34 | 56.9% | 146 | 107 | 20.70 |
| baseline/original-11 | 53.2% | 150 | 82 | 20.48 |
| baseline/updated-34 | 59.0% | 150 | 111 | 20.70 |
| baseline/updated-11 | 53.2% | 153 | 85 | 20.41 |
| grouped-tuned/original-34 | 50.0% | 155 | 93 | 20.27 |
| grouped-tuned/original-11 | 47.3% | 150 | 86 | 20.02 |
| grouped-tuned/updated-34 | 48.9% | 147 | 89 | 20.33 |
| grouped-tuned/updated-11 | 39.4% | 152 | 80 | 20.11 |
| temporal-tuned/original-34 | 58.5% | 146 | 107 | 20.70 |
| temporal-tuned/original-11 | 53.2% | 150 | 82 | 20.41 |
| temporal-tuned/updated-34 | 54.3% | 134 | 99 | 20.66 |
| temporal-tuned/updated-11 | 55.3% | 150 | 82 | 20.48 |
| allocator-only/original-34 | 68.1% | 163 | 120 | 20.56 |

The constant-category comparator in this table is an experimental diagnostic. It bypasses learned categories, including review triggers. Its suggestions are not approved placements, and no benefit from changing the tree role has been established. The original review requirements must remain.

## What Rudy should assess

Compare course access, requested-section fulfillment, acceptable alternatives, room balance, new-section need and review workload together. A historical category mismatch does not by itself establish a better or worse recommendation. The two unresolved training identities and existing missing fields remain unknown. Every modeled main and historical-expansion plan passed the recorded remaining-room checks; no actual registration or section opening was executed.

Individual request predictions, review sheets, identity mappings and fitted experimental models are kept in ignored `local-output/` and are not committed here. Detailed case review can use those files privately. The source data already in the private repository remains in its existing folder.

## Experimental code

| Script | Purpose |
| --- | --- |
| [run_input_comparison.py](scripts/run_input_comparison.py) | Run the four approved schema/input configurations. |
| [compare_input_versions.py](scripts/compare_input_versions.py) | Compare category, allocator and reference results. |
| [tune_trees.py](scripts/tune_trees.py) | Nested student-grouped training selection. |
| [tune_temporal_trees.py](scripts/tune_temporal_trees.py) | Chronological training-term selection. |
| [audit_tree_transfer.py](scripts/audit_tree_transfer.py) | Earlier-to-later transfer checks. |
| [build_allocator_baseline.py](scripts/build_allocator_baseline.py) | Constant-category research comparator. |
| [audit_category_performance.py](scripts/audit_category_performance.py) | Frozen-tree category/leaf investigation. |
| [train_fixed_depth.py](scripts/train_fixed_depth.py) | Fit the fixed depth-five diagnostic. |
| [evaluate_depth_comparison.py](scripts/evaluate_depth_comparison.py) | Full-system depth tradeoff and individual transitions. |
| [evaluate_allocator_review.py](scripts/evaluate_allocator_review.py) | Same-model rerun after the department allocator review. |
| [run_allocator_review.py](scripts/run_allocator_review.py) | Reproduce the review rerun from preserved local evidence and frozen models. |
| [publish_aggregate_analysis.py](scripts/publish_aggregate_analysis.py) | Publish aggregate evidence without student-level rows. |
| [category_evaluation.py](scripts/category_evaluation.py) | Shared category metrics and training-majority reference. |

See [training instructions](docs/MODEL_TUNING.md), [category/depth instructions](docs/CATEGORY_EVALUATION.md) and [experiment tests](tests/). The system instructions are in [BRANCH_EXECUTION.md](../last-and-final-system/BRANCH_EXECUTION.md).

```powershell
.\.venv\Scripts\python.exe experiments/scripts/run_input_comparison.py --output local-output/input-comparison-new
.\.venv\Scripts\python.exe -m pytest last-and-final-system experiments -q
```

After model selection, retain the chosen configuration in the system and remove this optional folder. Do not delete source data or change model paths merely to clean the repository.

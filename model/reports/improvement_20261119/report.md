# CAP-SIS development results - 20 November 2026 meeting

We reproduced the guarded baseline and ran the predeclared feature and nested-selection study. Course identity helps distinguish historical action types in student-grouped crossfit. Forward-term performance does not establish a deployment improvement. Real allocation comparison remains pending verified request-time evidence.

## What changed

The original outcomes, private source files and cohort were preserved: 881 labelled requests from 453 students across 202520, 202610 and 202620. The earlier reconstructed 68.3% result used 930 requests and different inputs; it is not an apples-to-apples baseline for this study. The current three-field baseline was reproduced with identical predictions before comparison.

Four fixed profiles compare raw class wording, normalized class, course-code context, and requested-course identity. Normalization alone did not improve measured performance. Course identity supplied the main crossfit signal; it may capture semester-specific departmental patterns rather than stable policy.

## Feature comparisons: fixed original settings

All rows below use the same 881 student-grouped out-of-fold requests. Accuracy is exact historical action agreement. Balanced accuracy averages recall across the four actions; macro F1 gives the four actions equal weight when combining precision and recall.

| Profile | Tree accuracy | Tree macro F1 | Forest accuracy | Forest macro F1 |
|---|---|---|---|---|
| form-only | 57.7 | 27.0 | 59.9 | 34.7 |
| form-normalized | 56.8 | 26.3 | 58.6 | 32.2 |
| form-context | 57.7 | 26.1 | 59.0 | 33.2 |
| form-course | 61.7 | 47.0 | 68.9 | 58.7 |

## Nested selection: report the procedure, not its best fold

Within every outer training partition, 360 declared combinations were screened using inner student-grouped four-class macro F1. Encoders, category cutoffs and weights were fitted only to each inner training partition. Reference models used the profile and weighting selected inside that outer training set. Forest and boosting keep their original fixed estimator settings; the new-section action threshold applies only to the decision tree.

| Model | Baseline accuracy | Nested accuracy | Baseline balanced accuracy | Nested balanced accuracy | Nested macro F1 |
|---|---|---|---|---|---|
| majority | 57.9 | 57.9 | 25.0 | 25.0 | 18.3 |
| tree | 57.7 | 61.6 | 29.3 | 48.7 | 51.5 |
| forest | 59.9 | 67.5 | 34.0 | 63.0 | 59.9 |
| boosting | 58.7 | 63.1 | 34.1 | 60.4 | 55.3 |

The development refit selected form-course, maximum depth 6, minimum leaf 5, mild class weighting, and a 0.70 new-section bar. This refit has no independent performance score: the reported nested scores belong to the selection procedure, whose parameters can differ between folds. It is an experimental classifier configuration, not a selected allocation plan.

| Action | Support | Nested tree recall | Nested tree precision | Nested forest recall | Nested forest precision |
|---|---|---|---|---|---|
| requested section | 510 | 81.8 | 66.1 | 75.9 | 75.6 |
| another section | 208 | 26.9 | 40.0 | 38.0 | 50.6 |
| new section | 133 | 42.9 | 65.5 | 85.0 | 64.6 |
| rejected | 30 | 43.3 | 56.5 | 53.3 | 42.1 |

## Forward semesters: the important negative result

For each target semester, training includes earlier semesters only and purges all target-semester students from training. These are development diagnostics, not fresh blind tests. Do not combine them with crossfit into a larger headline sample.

| Target term | Requests | Majority accuracy | Baseline tree | Nested tree | Baseline forest | Nested forest |
|---|---|---|---|---|---|---|
| 202610 | 460 | 62.2 | 60.9 | 23.3 | 62.2 | 62.0 |
| 202620 | 253 | 56.5 | 55.7 | 49.8 | 55.7 | 49.0 |

The first forward split leaves only 111 training requests after purging 57 repeated-student requests. Of 460 validation requests, 270 requests involve unseen courses and 442 map to the encoder's rare/unseen course category. In the second forward split, 193 of 253 map to that category. These are request counts, not distinct course counts. Those counts refer to the form-course diagnostic even where nested selection chooses form-context.

In the first forward split, the seed-0 nested tree predicts 'another section' for 451 of 460 requests and rejects 9. Its inner-selected balanced weights and two-split tree are unstable outside the earlier semester. Seeds 7 and 42 do not rescue a consistent forward advantage. This is a reason to keep the classifier experimental, not to search for a more flattering seed.

The newest development term contains 25 of the 30 rejection labels. The older data therefore provide very few rejection examples for a chronological prediction task. This measured shift limits what current form-only inputs can support; it does not establish the department's underlying reasons.

## Sensitivity and uncertainty

| Check | Crossfit tree accuracy | Crossfit tree macro F1 | Forward 202610 accuracy | Forward 202620 accuracy |
|---|---|---|---|---|
| nested_seed0 | 61.6 | 51.5 | 23.3 | 49.8 |
| nested_seed7 | 64.6 | 49.6 | 60.9 | 53.4 |
| nested_seed42 | 59.6 | 52.8 | 61.1 | 53.4 |
| nested_unflagged_train | 58.3 | 44.2 | 57.4 | 43.9 |

There are 267 flagged labels and 614 unflagged labels. The flagged-training sensitivity removes flagged rows only from training; every original validation row, including all rejections, remains scored. The full aggregate JSON also gives unflagged and flagged scoring subsets. These are sensitivity analyses, not permission to erase inconvenient outcomes.

| Comparison | Accuracy change (pp) | Conditional 95% interval (pp) |
|---|---|---|
| tree: form-only to form-course | 4.1 | 1.1 to 7.1 |
| forest: form-only to form-course | 9.0 | 5.8 to 12.2 |
| tree: form-only to nested_seed0 | 4.0 | 0.3 to 7.5 |
| forest: form-only to nested_seed0 | 7.6 | 4.1 to 11.0 |

Intervals resample 453 whole students 5,000 times on matched fixed out-of-fold predictions. They do not refit models or account for course/semester clustering, exploratory comparisons or the entire training/search uncertainty. They cannot be read as a deployment guarantee.

| Unseen-course diagnostic | Requests | Accuracy | Balanced accuracy | Macro F1 |
|---|---|---|---|---|
| majority | 881 | 57.9 | 25.0 | 18.3 |
| tree | 881 | 51.0 | 28.5 | 25.6 |

Course-transfer evaluation holds out complete courses and purges validation students from training. It is deliberately harder than within-course recognition. Each request is scored once in this separate diagnostic; it is not pooled with other evaluations.

## Model reasons versus department reasons

Private review files preserve the out-of-fold tree path and training-leaf support for each case. Rules use language such as 'reported class E3 or above', not unexplained 2.5/7.5 thresholds. The tree's weighted leaf scores express a learned association with historical actions; they do not prove eligibility, capacity or a causal reason. Staff rationale requires a dated rule, case note or approved exception rather than inference from the outcome alone.

| Nested classifier | Different actions | Grant intentions against historical rejection | Denial intentions against historical positive action | Different positive actions |
|---|---|---|---|---|
| tree | 338 | 17 | 10 | 311 |
| forest | 286 | 14 | 22 | 250 |
| boosting | 325 | 16 | 37 | 272 |

These counts are action intentions. A historical section-change rejection may leave the student already holding the course. They must not be presented as additional students served or better departmental decisions. Private staff_review_template.csv prioritizes grant/reject disagreements and includes 20 sampled agreement controls, with blank fields for evidence-backed staff rationale and adjudication.

## Rudy's allocation-policy requirements

PR 55's opt-in research policy remains the synthetic objective-behavior result: 10 new course accommodations in both plans, legacy final enrollments 30/20 with a 25 pp gap versus research 25/25 with a 0 pp gap. Its zero-tolerance course balance locks and unchanged legacy website default are preserved. That example does not establish real-world superiority.

The separate request-time evidence audit found 87 public-limit conflicts, 76 timetable conflicts, 171 possible existing-course holdings and 116 petitions without approval evidence. Reconstructed final schedules do not certify original request-time availability. No real allocation was certified by that audit.

Exact CRN allocations, actual new/retained course access, section fill rates, per-course gap/dispersion, shared-resource violations and solver objectives are still pending the required evidence. Private course_action_diagnostics.csv includes every evaluated term/course group, keeps its action denominators explicit, and leaves allocation-quality fields blank. Unknown violation counts are not zero.

## Step-by-step improvement plan

1. Present this completed development study, including its forward failures and label uncertainty. Keep the three-field baseline as the reproducible reference; do not promote a classifier solely on the 68.9% ablation number.
2. Ask the department for dated registrations/moves, offered sections and all mandatory meetings, fixed usable capacities and per-course budgets, applicable restrictions/approved exceptions, recorded priorities and authorized concrete new-section proposals. Confirm the original form-export editing history.
3. Review the prioritized cases with staff. Record the actual decision reason, existing holdings and evidence references. Preserve historical outcomes; put any human-adjudicated target in a separate versioned column.
4. Add only features that would be available for the same request at prediction time. Freeze their provenance and missingness rules before the next bounded development experiment. More verified terms are preferable to repeatedly tuning the same tiny older semester.
5. Connect out-of-sample action scores to all verified feasible candidates through the canonical allocator. A low score must not prune valid course access. Keep priorities before balance, the jointly feasible per-course gap/dispersion locks at zero tolerance, then requested-section preference and score tie-breaking.
6. Compare complete department/model plans per course on identical starting enrollments, offered inventory and capacities. Report gains and losses in real course access, balance, requested/alternative assignments, feasibility unknowns and solver status. Plan-level model selection stays pending until these exist.
7. After the development design is fixed, evaluate once on a genuinely untouched future cohort. The already-inspected 202710 term cannot become a new blind test.

## What Karen can say to the professor

> We reproduced our baseline and tested a bounded set of improvements without using the excluded final semester. Course information improved historical action recognition, and the nested forest reference reached 67.5% accuracy with 63.0% balanced accuracy. The stricter chronological checks did not improve, so we identified semester shift and missing request-time evidence as the next bottlenecks. Our allocation-policy correction is tested synthetically; we still need verified departmental snapshots before claiming better real allocations.

## Reproducibility

The experiment protocol was committed before fitting at 96b9ffa9144a8bc0b50bb625e7d186852db7d035 (draft PR 57, stacked on PR 56). Exact fitted code bytes, input/output hashes, package versions, configurations and private fold membership are recorded in each run manifest. Aggregate results.json contains only public summaries and hashes; private predictions, review cases and per-course diagnostics stay in ignored outputs.

No source input bytes or historical labels were changed. The code guards known future-data, group-overlap, preprocessing and post-decision-source leakage mechanisms; the uncertified master-form history remains an explicit limitation. No live semester, website default, offer, merge or deployment was changed.

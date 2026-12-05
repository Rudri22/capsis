# Observed course demand: completed 34-versus-35 development comparison

The observed unique form requester count did not establish an incremental accuracy
benefit over the original 34 predictors. Keep the 34-input reference and treat the
35-input profile as experimental pending review. This is a results-only handoff;
it does not change the website model, allocation policy or training configuration.

This follows Rudy's recommendation in
[PR #61](https://github.com/Rudri22/capsis/pull/61#issuecomment-7065384198).
The local completed run is `13_observed_course_demand_fixed`.
Exact aggregate metrics and provenance hashes are in `aggregate_metrics.json`.
No request-level data, predictions, student identities or model binaries are included.

## Study definition

- Same frozen 930 development requests, 470 students, original 34 predictor values
  and decision targets. Development terms: 202520, 202610 and 202620.
- `full34` uses the original 34 inputs. `observed_count35` adds only
  `observed_course_unique_form_requesters`.
- The new field counts distinct student keys per term/course from the full cleaned
  observed form pool, including eligible records outside the 930 labelled requests.
  Repeat submissions do not increase a student's count for the same term/course.
- Exclude staff-added records unless a separately established original submission
  exists; none was supplied. Exclude rows without either submission timestamp.
  No decision outcomes or later enrollment supply the new predictor.
- Included student/course pairs: 259 for 202520, 539 for 202610 and 303 for 202620.
  The raw non-staff-flagged 202520 total was 264; five untimed rows were excluded.
  These are sums of distinct student/course pairs, not distinct students across
  the whole semester and not program/year cohort sizes.
- Both existing request-per-seat predictors remain, testing incremental value.
- Same five frozen student-grouped outer folds. Depth selection uses inner
  student-grouped training folds, depths 2/3/4/5, minimum leaf 5 and seed 0.
  The new-section recommendation threshold remains 0.70.
- Forest: 500 trees, minimum leaf 5, seed 0. Histogram boosting: depth 4,
  learning rate 0.05, 300 iterations, seed 0, early stopping disabled.
- Forward evaluations train only on earlier terms and remove training requests
  belonging to any evaluation student.

## Student-grouped cross-validation

Percentages below measure agreement with historical department actions, not
independent proof of allocation quality. Change is 35 minus 34 in percentage points.

| Model | Accuracy, 34 | Accuracy, 35 | Change | 95% student-bootstrap interval for change |
| --- | ---: | ---: | ---: | ---: |
| Majority | 57.63% | 57.63% | 0.00 | Not calculated |
| Decision tree | 67.74% | 66.88% | -0.86 | [-2.08, +0.34] |
| Random forest | 73.23% | 73.33% | +0.11 | [-0.96, +1.20] |
| Boosting | 74.41% | 74.19% | -0.22 | [-1.59, +1.15] |

The intervals use 1,000 paired bootstrap resamples of students, keeping each
student's requests together, with seed 0. They measure accuracy differences for
these fixed crossfit predictions; they do not resample semesters or rerun training.
All intervals include zero. The forest's net gain is one correct prediction out of
930. The tree loses eight and boosting loses two net correct predictions.

| Model | Balanced accuracy, 34 / 35 | Macro F1, 34 / 35 |
| --- | ---: | ---: |
| Decision tree | 55.69% / 52.83% | 59.71% / 57.91% |
| Random forest | 63.15% / 63.98% | 64.76% / 65.36% |
| Boosting | 68.49% / 68.23% | 70.82% / 70.63% |

Boosting with 34 inputs has the highest grouped accuracy, balanced accuracy and
macro F1 among these profiles. It is not consistently best in the forward studies.

## Forward development-term accuracy

| Model | Fall 2025-26 (202610), 34 / 35 | Spring 2025-26 (202620), 34 / 35 |
| --- | ---: | ---: |
| Majority | 62.85% / 62.85% | 55.44% / 55.44% |
| Decision tree | 63.07% / 51.19% | 55.44% / 62.46% |
| Random forest | 62.85% / 59.83% | 64.56% / 61.40% |
| Boosting | 56.59% / 50.11% | 56.14% / 56.49% |

The Fall evaluation trains on 121 earlier requests after purging 61 overlapping
student requests and evaluates 463 requests. The Spring evaluation trains on 441
earlier requests after purging 204 overlapping student requests and evaluates 285.
Both profiles use the same memberships.

Accuracy gains are not consistent between terms. In Fall, candidate tree
new-section recall rises from 0% to 90.32%, but precision is only 27.59% and overall
accuracy falls from 63.07% to 51.19%. In Spring, candidate tree accuracy improves
by 7.02 points. This mixed result does not establish a robust benefit.
Only two forward evaluations and the small Fall training set limit conclusions.

## Interpretation and limits

1. Keep the original 34-input reference. Do not promote the new count on these
   results alone. Keep the completed candidate experiment for comparison.
2. Prioritize an audit of forward-term errors, class frequencies, source coverage
   and feature availability before another predictor experiment. This is a
   proposed next step, not a diagnosed cause of the performance drop.
3. The count is an observed batch covariate, not complete demand or full
   program/year cohort size. A batch intake must be available before prediction;
   rolling decisions require verified event histories and per-prediction cutoffs.
   Historical intake freeze, export completeness and editing history are unverified.
4. The original 34 retain historical schedule/occupancy reconstruction limitations.
   Student-disjoint folds do not certify historical feature availability or remove
   these timing concerns. Do not call this a leakage-free deployment result.
5. No final holdout or live-semester scoring was run. New-section placement labels
   do not directly measure numbers of sections opened. No real allocation
   superiority or feasibility claim is established.
6. The manifest's zero accepted verified-evidence records means no additional
   individually verified checklist evidence was ingested. The 930 historical
   decision targets remain present; this count needs no new staff yes/no labels.

## Run integrity and review request

The initial output `12_observed_course_demand` stopped after the reference profile
because the candidate name was missing from the fitting allowlist. It is not a
completed paired study. The corrected local code registers the exact predictor
and validates all profiles before fitting; preparation checks the same selector.
The old run was preserved and a fresh output 13 recorded new code hashes and
refitted both profiles. No old hash or one-run guard was bypassed.

The completed receipt reports unchanged sources. The local `results.json` SHA-256
matches that receipt:
`670caf09fce8dd0d242fbb4389ab0db742547f567ad1ce97004a7c648ee5eb26`.
This handoff preserves aggregate results from that run; it does not imply the
unpublished local training implementation is the current main-branch code.
The terminal reached both profiles' five grouped folds and two forward terms and
printed the final report. The assistant verified the receipt/hash and extracted
existing results; it did not rerun fitting or independently execute the test suite.

Rudy, please review:

- Do you agree to keep the original 34-input reference and defer promotion of the
  observed requester count?
- Should the next task prioritize a blinded audit of forward-term errors and
  historical feature timing, before a separate prerequisite-dependency experiment?
- Which archived department evidence can help distinguish genuine policy changes
  between semesters from missing or reconstructed inputs?

Please reply on this PR with your interpretation and the recommended next step.

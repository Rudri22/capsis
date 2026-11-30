# Final evaluation protocol: selected decision tree and allocation

Status: draft for team and department review. This document specifies comparisons; it does not report a new model fit, allocation run, or department approval.

## Reference and research questions

Karen selected the 34-input tree fitted and documented in [PR #64](https://github.com/Rudri22/capsis/pull/64) as the intended final model. The reference is the tree recorded in [selected_tree/README.md](selected_tree/README.md), not the light-pruning candidate. This selection does not imply deployment, department approval, or a completed final evaluation. Its full-development fit has depth 4, minimum leaf size 5 and new-section recommendation threshold 0.70. Preserve the saved artifact, model and input hashes, encoder, code revision and threshold; do not infer that a newer candidate replaced it.

1. Prediction: how do tree, majority, forest and boosting compare at predicting the recorded staff action?
2. Allocation: can the tree plus the shared optimizer preserve course access and constraints, and improve requested-section placements compared with relevant baselines?
3. Usability: can department staff understand and use the system, and which recommendations do they regard as acceptable?

These are distinct outcomes. Agreement with staff decisions is not the same as receiving a requested section or establishing a better allocation.

## Existing evidence — keep contexts separate

| Evidence | Cohort | Result | Scope |
| --- | --- | --- | --- |
| Selected tree grouped development | 930 requests, five student-grouped folds | 630/930 = 67.7% exact staff-action agreement | Retrospective cross-validation; each fold is fitted separately. |
| Selected tree full-development fit | Same 930 requests used to fit the model | 648/930 = 69.7% agreement | Training fit, not held-out performance. |
| Saved tree, Fall 2026–27 | 189 scored of 240 archived requests | 119/189 = 63.0%; always-requested baseline 128/189 = 67.7% | Fall was inspected previously; retrospective test, not a fresh blind holdout. |
| Development switch replay | 59 verifiable alternative placements, as described by Rudy | All 59 retained course access; 7 could move to the requested section; no course became less balanced | Historical conditional replay. Reproduction materials and exact case selection still need confirmation. Rudy reports the same aggregate totals without the tree score. |

Sources: [selected tree](selected_tree/README.md), [semester test](selected_tree/semester_test.md), [results summary](selected_tree/results_summary.md), [Rudy's replay comment](https://github.com/Rudri22/capsis/pull/55#issuecomment-7067510384). Other reports use different feature preparation, folds or cohorts; do not combine their scores without checking equivalence.

## Prediction comparison

- Compare majority, selected tree, random forest and gradient boosting on the same eligible requests, targets, feature-availability assumptions and student-grouped splits. Train encoders and tune each model within training folds.
- Report per-class counts, precision, recall and macro F1, overall and balanced accuracy, confusion matrices, and paired student-level uncertainty. Report exclusions and label provenance.
- For chronological tests, train on earlier semesters and document whether students appearing in the evaluation term are excluded from training. Present overlapping-student and new-student results separately where feasible.
- The [34-input comparison in PR #58](https://github.com/Rudri22/capsis/blob/85caf4dcb17e2f10da740465b0a79949d5891ef1/model/reports/catalogue_dependency_20261120/README.md) reports 930 requests / 470 students: majority 57.63%, tree 67.74%, forest 73.23%, boosting 74.41%; balanced accuracies are 25.00%, 55.69%, 63.15%, 68.49% respectively.
- On 28 November, a comparison of the tracked PR #58 `results.json` and selected-tree `development_results.json` found the same tree confusion matrix, same 34 ordered feature names, and same five fold test sizes and selected depths. This supports comparability but does not prove identical request-level memberships, feature values, targets or fitted predictions. Verify those against private artifacts and hashes before claiming exact identity. These are development results, not the Fall 2026–27 test.
- Report the department-approved use of reconstructed historical information and identify the source and timing of each input. A retrospective comparison may be valid for its stated purpose; whether the same inputs are available for future operational use is a separate question.
- Fall 2026–27 has already been inspected. Additional experiments on it remain retrospective. Do not call it a new blind test or select changes on it and then claim independent final performance.

## Allocation comparison

Compare the historical department outcomes with (a) the shared optimizer without tree scores, (b) department-informed rules with the same optimizer, if staff approve the rules, and (c) the selected tree plus that optimizer, if an audited mapping from action predictions to feasible section choices is implemented.

Use the same roster, eligible candidate sections, starting registrations, rooms, capacities, course budgets, priorities and exception rules for simulated arms. Do not invent section probabilities from four-action predictions. Keep feasibility constraints independent of model scores and send unresolved cases to staff. Historical staff outcomes may reflect constraints absent from the archive; document this when comparing them.

For each arm report:
- course access, requested-section matches, review queue and change relative to staff, with counts and denominators;
- per-course section fill-rate gaps and courses that improve, stay unchanged or worsen;
- verified violations, unchecked constraints and unknown evidence separately;
- cohort definition, exclusions, input provenance, shared capacity assumptions, solver status and optimality.

Before calling the 59-case replay reproducible, identify the selection procedure, exact script or manual calculations, versions, private evidence location, denominator and source for each constraint. Reconstructed final enrollment supports a conditional retrospective replay and must be described as such.

## Department review

Prepare representative task scenarios and a case-review form. Ask staff to explain whether proposals are feasible and acceptable and which constraints or context are missing. Record the sample selection, who reviewed what, whether the reviewer saw the historical outcome, and unresolved cases. Where practical, have reviewers assess facts before seeing the model and staff decisions. Do not equate one demonstration with validated time savings. Obtain participant permission before recording and use synthetic or otherwise authorized screen data.

## Work ownership and handoffs — proposed

- Karen: prediction protocol, cohort/fold verification, per-class analysis, experimental interpretation and decision-tree contribution record.
- Rudy: 59-case replay provenance, optimizer-only arm, constraint and solver validation.
- Jad: demo workflow, prototype testing, usability-session materials and issue tracking.
- Team: agree on methodology, report final results and limitations, credit contributions, rehearse presentation and answer technical questions.

## Completion checklist

- [ ] Verify selected model artifact identity and source revision with Karen and Rudy.
- [ ] Reconcile exact prediction cohorts and folds before presenting model comparison.
- [ ] Recover private 59-case evidence and document its denominators and assumptions.
- [ ] Confirm the tree-to-allocation integration and optimizer-only comparison.
- [ ] Record available, reconstructed and missing pre-decision facts and department-approved retrospective assumptions.
- [ ] Complete a bounded staff review and record limitations.
- [ ] Provide reproducible synthetic demo and authorized access instructions for private inputs and artifacts.
- [ ] Consolidate results and team contributions into the final submission branch.

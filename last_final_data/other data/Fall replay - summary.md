# Fall replay: last and final system

## Scope

Retrospective research prototype using the reconstructed data the user and professor accepted. Training: 930 requests across 202520, 202610, and 202620. Fall comparison: 188 selected requests from 145 students in 202710; 202710-0185 was excluded by user instruction. Fall outcomes have been examined previously, so this is not an untouched test.

The Fall section starting enrollments and course expansion figures use retrospective override and archived enrollment evidence, including observations from the Fall test semester. They are reconstructed inputs, not verified historical snapshots or independently authorized capacity budgets. No actual registrations were changed.

## Tree results

| Recorded decision category | Count | 34-input tree correct | 11-input tree correct |
|---|---:|---:|---:|
| Requested section | 127 | 104 | 73 |
| Another section | 47 | 0 | 24 |
| New section | 7 | 0 | 0 |
| Rejected | 7 | 1 | 1 |
| Total | 188 | 105 (55.9%) | 98 (52.1%) |

Predicting requested section for every request would match 127/188 (67.6%). This baseline is not a complete allocation system. These results do not establish that the tree improves placement outcomes.

## Joint allocation after clash-evidence investigation

The checker now treats a section as having no observed clash when all available timed versions show no overlap. It never selects one conflicting time as authoritative; if any observed version could clash, or a required meeting is untimed, the outcome stays unknown. Evidence is tied to source hashes and stale evidence is rejected. The tree predictions did not change.

| Measure | 34 inputs | 11 inputs |
|---|---:|---:|
| Section proposals within existing reconstructed limits | 51 | 61 |
| Requests requiring staff review | 137 | 127 |
| Of the section proposals, CRN matches the recorded placement | 39 of 51 | 31 of 61 |
| Tentative proposals in historical-expansion scenario | 92 | 101 |

The prior run produced 38 and 44 section proposals and 150 and 144 reviews, respectively. After the correction, 34 requests per model remain in the incomplete-priority-evidence category. Each model also flags 31 requests for same-priority competition; these ties are included in its review count. Rejection predictions and new-section recommendations go to staff as previously approved.

The expansion scenario is a separate tentative plan; it uses course-level historical over-capacity as a scenario ceiling and checks available physical/shared-room resources. It is not authorization. All its proposals require staff review and capacity increases require explicit approval. Course totals can include zero-published-capacity sections and therefore require particular scrutiny. These are scenarios, not full-system accuracy; the recorded-section matches above apply only to proposed sections.

In the original review set of 87 cases for the 34-input model, overlapping contributors included 59 with held-section source conflicts or incomplete source information, 33 with an untimed held course, and 26 with conflicting candidate-section times. EECE 501 CRN 11456 appeared in 44 of the 59 held-section source issues: the Fall department schedule ends it at 18:30 while the archived RESIS and supplied student timetable show 18:15. PHIL 200A CRN 12828 has no usable meeting time in the supplied student records for 30 of these requests. These are overlapping request counts, not unique students or additive totals.

## Checks and remaining work

PR #53 preliminary checks covered 3,312 training options for 930 requests: 0 hard failures and 3,312 with warnings. Unknown timetables were not declared clash-free. Prerequisite checks were disabled. Feasibility rules were checked against the pinned PR #53 source; both the feasibility engine (75 tests) and the joint engine (22 tests) passed their tests, as did 21 prototype tests. Replay outputs were reproduced in a separate local workspace.

This is a research replay, not a deployed staff interface or a completed production system. Unknown clash priority currently sends requests to review even though known clashes are advisory, so the review count is a property of this implementation and its evidence. The historical candidate inventory omits later-added sections not present in the archived options. The checklist's full graduation, progression, repeat and eligibility factors are not yet implemented as verified priority rules. The seven negative reconstructed enrollment values remain flagged. A full comparison with a rule-only joint allocator is still outstanding. The original data and current local runtime are required to reproduce this run.

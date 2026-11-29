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

## Joint allocation

| Measure | 34 inputs | 11 inputs |
|---|---:|---:|
| Section proposals within existing reconstructed limits | 38 | 44 |
| Requests requiring staff review in that run | 150 | 144 |
| Of the section proposals, CRN matches the recorded placement | 28 of 38 | 27 of 44 |
| Proposed placements in a separate historical-expansion scenario | 44 | 47 |

The expansion scenario is a separate tentative plan; it uses course-level historical over-capacity as a scenario ceiling and checks available physical/shared-room resources. It is not authorization. All its proposals require staff review and capacity increases require explicit approval. Course totals can include zero-published-capacity sections and therefore require particular scrutiny.

The 28/38 and 27/44 figures concern the subset with a proposed section, not accuracy over all 188 requests. Review includes 87 and 88 requests respectively where priority evidence is incomplete, including unknown clash information; 19 and 15 rejection predictions; 3 new-section predictions each; and remaining no-proposal cases. Categories are detailed in the JSON report.

## Checks and remaining work

PR #53 preliminary checks covered 3,312 training options for 930 requests: 0 hard failures and 3,312 with warnings. Unknown timetables were not declared clash-free. Prerequisite checks were disabled. Feasibility rules were checked against the pinned PR #53 source; both the feasibility engine (75 tests) and the joint engine (22 tests) passed their tests, as did 20 prototype tests. Replay outputs were reproduced in a separate local workspace.

This is a research replay, not a deployed staff interface or a completed production system. Unknown clash priority currently sends requests to review even though known clashes are advisory, so the review count is a property of this implementation and its evidence. The historical candidate inventory omits later-added sections not present in the archived options. The checklist's full graduation, progression, repeat and eligibility factors are not yet implemented as verified priority rules. The seven negative reconstructed enrollment values remain flagged. A full comparison with a rule-only joint allocator is still outstanding. The original data and current local runtime are required to reproduce this run.

# Full-semester allocation readiness

Status: BLOCKED pending verified request-time evidence. No model fitted or scored; no solver run.
The counts below summarize saved evidence whose source hashes still match the available exports.
Recorded rows do not establish a complete intake. Missing optimizer metrics are N/A, never zero.

| Term | Recorded requests | Frozen 34-input cohort | Outside that cohort | Reconstructed schedules | No final schedule |
| --- | ---: | ---: | ---: | ---: | ---: |
| 202520 | 276 | 182 | 94 | 186 | 90 |
| 202610 | 542 | 463 | 79 | 525 | 17 |
| 202620 | 360 | 285 | 75 | 358 | 2 |

Focus term: Spring 2025-26 (202620), the latest development term; not yet an eligible verified semester.
The existing chronological full34 model bundle is pinned by hash, without fitting or scoring.
The 930-request classifier cohort must not replace a complete semester roster.

## Department evidence and implementation needed

| Requirement | Available evidence status | Needed |
| --- | --- | --- |
| Intake and decision cutoff | unverified | Complete term request roster, duplicate/withdrawal rules, intake freeze and decision cutoff, with dated source references. |
| Student schedules and existing holdings | reconstructed or missing | Complete pre-decision student/CRN snapshots and all mandatory meetings, or an opening snapshot plus dated ADD/DROP/move history; explicitly verified empty schedules. |
| Starting section and shared-room occupancy | not established | Pre-decision enrollment for every offered section and every shared resource, including background students outside the request pool. |
| Inventory and applicable limits | historical observations only | Complete offered inventory at cutoff, applicable public limits, fixed balance denominators, physical room limits and cross-list/shared-room constraints with effective dates. |
| Authorized extra seats and openings | not established | Department-approved per-course extra-seat budgets, including explicit zero, and any concrete authorized new-section proposals. Historical excess enrollment is not authorization. |
| Eligibility, priorities and exceptions | not established | Applicable restrictions, verified eligibility, dated approved exceptions, existing course holdings and recorded priorities; a petition submission does not establish approval. |
| Department comparison decisions | recorded outcomes available; reconciliation pending | Exact final department allocations/CRNs for the complete agreed cohort, separate from model inputs, with version/source and treatment of pending, duplicate, withdrawn and already-registered requests. |
| Full-roster scoring and adapter | not implemented for verified full semester | Request-time values for the unchanged 34 predictors across the entire agreed roster; audited holdings/transfers/proposal support and a documented four-action-score-to-candidate tie-break mapping that preserves every feasible section. |

## Comparison remains pending

| Arm | Course access | Per-course balance gap | Requested-section matches | Review queue | Optimality |
| --- | --- | --- | --- | --- | --- |
| Department | Pending complete agreed cohort and decision reconciliation | Pending verified denominator/occupancy | Pending | Pending | N/A |
| Canonical optimizer without tree | N/A: not run | N/A | N/A | N/A | Not run |
| Same optimizer with fixed tree tie-break | N/A: not run | N/A | N/A | N/A | Not run |

Use identical verified facts and feasible choices in both optimizer arms. Preserve every feasible section.
Prioritize course access, then per-course balance, then requested-section matches. Tree scores act only later.
Unplaced requests go to department review; the optimizer does not make final denial decisions.
Report every course losing access or balance, source/exclusion counts, solver bounds and optimality.
The current strict snapshot adapter supports new-course requests only; verified full-semester holdings/moves/proposals require audited support.
Do not reconstruct starting occupancy from later grants or treat historical excess enrollment as an extra-seat budget.
This audit cannot certify a semester, and does not use or score protected/live terms.
private_request_scope.csv and pinned_model.json remain private. Only aggregate findings may be shared.

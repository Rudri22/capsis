# Optimizer audit - 12 November 2026

## Assessment

Engineering judgment: **7/10 before this audit, 8/10 after the fixes**, for a
supervised department prototype. This is not a measured accuracy percentage,
an external certification, or a claim that unattended decisions are ready.

The shared engine has a sound resource-constrained formulation, locked objective
stages and independent result validation. The following issues warranted fixes
rather than simply assigning a higher rating because existing tests passed.

## Findings and fixes

| Finding | Previous consequence | Fix |
| --- | --- | --- |
| Invalid research section identifiers | A malformed CRN could become a chosen row without consuming any section resource | Reject missing, non-numeric, fractional and non-positive existing-section CRNs |
| Public capacity above physical room capacity | Simulated public free seats could exceed actual room places even though expansion was blocked | Bound both public free seats and expansion by the room's remaining physical capacity |
| A fixed full section masks the balance objective | Peak occupancy stayed constant, allowing a less balanced assignment among the other sections | After minimizing peak occupancy, minimize squared projected utilization with an exact integer-seat epigraph |
| Ambiguous exception flags | A direct engine caller could pass a truthy string such as `"False"` | Require actual boolean eligibility/exception flags; validate major lists and request identifiers |
| Incomplete solver progress reporting | A timeout did not identify whether placement count, priority or balancing was unfinished | Store completed/unfinished objectives, objective values, elapsed time and placement upper bound |
| Rebuilding sparse constraints in every objective stage | Repeated avoidable matrix construction | Assemble the base sparse matrix once and append objective locks |
| Same student/course with missing meeting columns in research | Duplicate course placements could escape the joint conflict check | Check duplicate-course conflicts independently of meeting-field availability |

The objective policy remains maximum placements, recorded staff priority,
placement preferences/costs, section balancing and stable input order. No new
graduation, major or repeat priority weights were silently introduced.

## Verification

- Web suite: **404 passed, 1 skipped**.
- Model suite: **125 passed**.
- Ruff, Django system checks, migration drift check and whitespace checks passed.
- Regression tests include independent exhaustive-search comparisons, including
  balancing when one section is fixed at full occupancy.
- A synthetic benchmark with **200 requests and 600 candidates** achieved the
  known maximum of **100 placements**, proved all six objective stages optimal,
  and completed in **1.421 seconds** on this local run. One synthetic benchmark
  is not a production latency guarantee or a comparison with staff decisions.
- No locked final-semester evaluation, model retraining or real student allocation
  was run for this audit. Existing test warnings concern local staticfiles and
  matplotlib dependencies, not failed allocation assertions.

## Why this is not 10/10

1. Department priority policy still needs approval and structured evidence. A
   high class/year or claimed graduation date is not automatically a verified need.
2. Major restrictions must be supplied explicitly. Prerequisites and degree
   requirements require applicable catalog-year data and official evidence;
   missing information cannot be certified by an optimizer.
3. The current engine has not been evaluated for decision quality on unseen real
   semesters under finalized budgets/policy. Historical baseline metrics predate
   it and should not be reused as its accuracy score.
4. Broader production-load and concurrency validation is still needed. A timeout
   returns only a validated feasible solution and discloses the unfinished stage.
5. Research simulations may include hypothetical sections or reconstructed seats;
   they remain distinct from verified live department inputs.

See [shared engine architecture and rules](shared-optimizer.md).

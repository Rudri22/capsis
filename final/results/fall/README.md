# Final Fall 2026-2027 results

This is the final **tree-classification-preserved-v1** replay on 188 requests
from 145 students. It supersedes the earlier 161/27 balance-first and previous
requested-first reports, which are preserved under `experiments/model-studies/`.

- **158 supported outcomes:** 150 new suggestions and 8 existing confirmations.
- **30 unresolved reviews:** 18 no permitted feasible assignment, 7 missing CRN
  preference/any-section permission, 4 new-section cases and 1 standing review.
- **101/188 exact department CRNs (53.7%)**; category agreement is separately 127/188.
- **28.68 pp physical occupancy gap** versus department 27.29 pp; lower is more even.
- No added physical-capacity or known supplied-timetable violations.
- Department history: 181 grants (122 requested, 59 alternative), 7 rejections.

[results.json](results.json) contains the full aggregate outcome, solver and safety
audit. [section-distribution.txt](section-distribution.txt) gives department/model
vectors in the same section order for all 32 requested course codes; its
[JSON equivalent](section-distribution.json) includes CRNs and explicit zeros.
[department-balance.json](department-balance.json) separates physical occupancy
balance from the distribution of newly supported request counts.

This is retrospective evidence with reconstructed starting enrollment, differing
historical staff information and unequal grant totals. Unresolved reviews may
change the final distribution; they are not automatic rejections. Suggestions
require department approval and are not executed university registrations.

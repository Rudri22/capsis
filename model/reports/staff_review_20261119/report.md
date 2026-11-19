# One-semester staff audit: preparation complete

Prepared in response to Rudy's PR 57 review. No new model was fitted, historical
labels were preserved, and no staff reason or real allocation was invented.

| Scope / selection | Count |
|---|---:|
| Frozen labelled form requests, term 202620 | 253 |
| Students | 186 |
| Courses | 39 |
| Original semester requests | 360 |
| Outside the classifier cohort, separately listed for reconciliation | 107 |
| Flagged historical labels | 117 |
| Tree grant/reject disagreements | 18 |
| Forest grant/reject disagreements | 18 |
| Distinct grant/reject disagreements across both models | 21 |
| Sampled joint-agreement controls | 20 |
| First-pass review cases | 41 |
| Follow-up action disagreements | 84 |
| Full-cohort joint agreements outside the review sample | 128 |
| Candidate observations for the classifier cohort | 1088 |
| Observed section inventory rows for the whole term | 185 |
| Public-limit conflicts in the term inventory | 17 |
| Staff reviews completed | 0 |
| Certified allocations | 0 |

The cohort reconciles: 41 first-pass cases + 84 follow-up cases + 128 retained
joint agreements = 253. The enriched review sample is 125 requests. It cannot
be used to estimate overall accuracy or an unbiased adjudicated error rate.

The latest development semester, 202620 (Spring 2025-26), was selected for the
first evidence audit rather than for a favorable model score. It contains 18
of the 27 previously prioritized tree grant/reject disagreements. Forest
reference disagreements are included as well. Agreement controls use seed 0,
include one per available historical action, then random fill.

All 253 cases currently have partial reconstructions from final schedules.
These establish observations to review, not complete request-time snapshots.
Staff must confirm the prediction cutoff, existing holdings/moves, restrictions
and approved exceptions, priorities, all mandatory meetings, fixed capacities,
starting enrollments, shared resources, per-course budgets and authorized
concrete openings. Historical extra seats are not new authorizations.

The private workbook contains first-pass factual worksheets, source mapping,
full-cohort crossfit/forward intentions, a separate list of the 107 original
requests outside the classifier cohort, candidate evidence, the whole-term
observed section inventory, and blank course-comparison fields. The first-pass
sheet hides action comparisons to reduce anchoring; staff may recognize cases,
so this is not a certified blinded study.

**Next human step:** review the first-pass cases with authorized staff. Record
an evidence-backed reason or mark that more evidence is needed. Preserve the
original outcome and put any adjudication in a separate versioned record. No
real model-versus-department CRN/access/balance comparison can yet be claimed.

See [STAFF_REVIEW.md](../../STAFF_REVIEW.md) for the exact workflow and evidence
gate. Input hashes match the completed audit and frozen classifier run. Private
workbooks, source keys and row-level files remain outside Git.

The earlier report and its generator were corrected: 270 is the number of
validation requests involving unseen courses, not distinct courses. Published
classifier metrics and fitted model bytes are unchanged. The existing PDF
brief already uses the correct request wording.

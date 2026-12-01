# Supported input preparation

The original-input version uses the approved prepared values. The updated-input
version runs pinned PR #53 nonallocating checks and recalculates
`n_clash_free_options`, `asked_n_clash_free_alternatives` and
`asked_clash_minutes`. Identities, labels and all unaffected approved inputs are
validated as unchanged except for the explicitly confirmed shared-course
correction below. See [BRANCH_EXECUTION.md](BRANCH_EXECUTION.md) to run it.

Karen confirmed EECE 503P / EECE 798S as one Agentic Systems course. Explicit
term/CRN pairs are in `course_groups.json`: one shared physical section in
202610 and two in 202710. The three course-level inputs `sections_of_course`,
`course_total_requests_per_seat` and `course_unmet_room` pool the codes using all
source requests and shared room space once. Only 12 training and four Fall rows
are affected. Source files, labels, request identities, code-specific inputs,
registration options and published limits are preserved. The same selected tree
recipe is refitted on those corrected inputs; its 188 Fall categories are unchanged.
Current room-balance means count 20 usable courses, rather than counting this
shared offering twice in the previous 21-course mean.

Source reconciliation establishes 928 of 930 training matches. Of the original
24 unresolved requests, 22 were resolved using supported nonempty exact
reconstructed timetables, corroborated identity or a unique staff profile.
Two indistinguishable staff records remain unresolved; all 930 approved rows
are retained without assigning guessed raw identities or source-only fields.
Candidate enumeration must reproduce every approved listed-section count.

Karen confirmed with staff on 30 November 2026 that the supplied data is
available at request time. Existing missing entries and partial timetable
coverage remain unknown; availability does not fill missing observations.
Prerequisite checks stay off and known clashes remain advisory. Restriction,
seat and completeness warnings remain visible rather than certifying eligibility.

The capacity replay protects all noncohort seats by subtracting only distinct
selected-cohort recorded seats from archived enrollment. It validates count
conservation and overlapping room resources. Original negative estimates stay
flagged, and proposed switch releases do not create seats before confirmation.
This is retrospective accounting conditional on selected placements being
included in the archive. Historical expansion bounds require staff review.

Karen selected the current updated-input 10-input model for refinement on
30 November 2026 because the department prefers less preparation. See
[SELECTED_MODEL.md](SELECTED_MODEL.md). No tuned candidate has replaced this
selected model. The selected workflow trains and allocates only that model.
All model-comparison results, tuning experiments and their interpretation are
kept in [experiments](../experiments/README.md). Student-level generated outputs
must stay in ignored `local-output/`.

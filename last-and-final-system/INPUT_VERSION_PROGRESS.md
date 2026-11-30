# Supported input preparation

The original-input version uses the approved prepared values. The updated-input
version runs pinned PR #53 nonallocating checks and recalculates only
`n_clash_free_options`, `asked_n_clash_free_alternatives` and
`asked_clash_minutes`. Identities, labels and all unaffected approved inputs are
validated as unchanged. See [BRANCH_EXECUTION.md](BRANCH_EXECUTION.md) to run it.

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

No final model has been selected and no fitted baseline or default was replaced.
All model-comparison results, tuning experiments and their interpretation are
kept in [experiments](../experiments/README.md). Student-level generated outputs
must stay in ignored `local-output/`.

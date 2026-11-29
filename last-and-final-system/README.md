# Last and final system

For the runnable original/updated 34/11-input comparison, read
[BRANCH_EXECUTION.md](BRANCH_EXECUTION.md) and
[INPUT_VERSION_PROGRESS.md](INPUT_VERSION_PROGRESS.md). The notes below are
historical context from before the portable replay was added; guarded legacy
scripts remain guarded. Use the documented runner rather than those scripts.

The agreed policy is in [ALLOCATOR_RULES.md](ALLOCATOR_RULES.md). This folder contains the research prototype, selected PR #53 engine and feasibility files, and focused tests.

## Current data state

The organized Fall test timetable was replaced with the source timetable after removing identified granted sections for the selected 188 requests. The original department workbook is retained in the organized department-data ZIP. The timetable file contains request IDs, pseudonyms and retained schedules, not decision labels or a removal audit. A matching CRN is removed for the same student across all selected requests.

The old Fall features, clash checks, predictions and allocator outputs were calculated against the previous timetable and must not be reused. The replay, Fall clash builder and combined train/evaluate script intentionally stop until the new organized timetable is connected, the feature and candidate inputs are rebuilt, and their provenance is validated. Do that work before the next evaluation; no new results were saved to this branch.

## Source and limitations

The starting timetable and department forms are in `last_final_data/real department data.zip`. The local decision index is generated from those department records; recorded placement CRNs include both staff-recorded and schedule-derived labels. Removal is by exact student and CRN, with no guessed sections. Unknown grants, later additions, drops and discrepancies cannot be settled just by removing identified CRNs. The two confirmed no-fixed-meeting Fall sections are listed in `fall_no_fixed_meetings.csv`.

For a future run, use only the organized source data and verify exact file versions, cohort membership, request/section joins and outcome exclusions. Missing schedules and restrictions remain unknown. Apply the user-approved section-specific increase policy and require any further authority where evidence is missing; staff confirm new sections. No registration changes happen automatically.


## Approved choices and room evidence

The allocator interface accepts explicit `manual_choices` and keeps the tree prediction separate. It raises an error if the supplied resources cannot accommodate all choices. Respect documented room constraints and flag contradictory evidence; do not assume labs meet in smaller groups or require pairs.

An experimental local rerun applied corrected inputs and user choices. The guarded branch replay has not been converted into a self-contained runner and does not automatically read those local decisions or any unverified assumptions. Rebuild all affected features and resources before a future run; do not silently substitute earlier local snapshots.

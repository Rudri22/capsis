# CAP-SIS data cleaning: decisions so far

Karen's column-by-column review of the development data (202520 Spring 2024-25 and 202610 Fall
2025-26), started 9 November 2026. The locked test term 202620 is not read. Every number is an
aggregate count; no student data is in this file. The working copies (review workbook, checklist
labels, cleaning log) stay local in `outputs/`, which is git-ignored.

**Status:** decisions are recorded here as they are made. They are not yet applied to the model
inputs: they will be built together once every feature is reviewed. Exceptions already in the
code: the season comparison (below) and the checklist labelling script (`labeling/`).

## Decided

| # | Feature | Decision | Why |
|---|---|---|---|
| 1 | Major | CCE / ECE / CSE kept; blank -> unknown; anything else -> other | Registrar codes are not used: ECMP covers both CCE and CSE |
| 2 | Capacity | The published cap (RESIS public limit = schedule "Cap On Nexus" / "Minimum Cap") is the limit students see at request time; where RESIS shows 0 (EECE 442), the schedule cap | The department's files list no seats added to limits (Spring: none raised; Fall: 8 sections, 62 seats); staff seat students above the limit instead |
| 3 | Added seats | Final enrolment - published cap; already counted in free seats at request time | Same rule as schedules: final minus granted |
| 4 | Room size | Physical ceiling, room size + 1 allowed; sections more than 1 over flagged `over_room_size`, kept, tested with and without | 186 of 196 requested sections fit; 5 went 1 over; the rest are mostly labs, probably split into groups |
| 5 | Error type | capacity / class / prereq kept; major restriction (3 requests) -> other; blank -> unknown | Blanks are staff-typed rows, not assumed prereq (none has a petition, against 85% of prereq requests). Codes already match the new Google Form |
| 6 | Staff-typed rows | 15 Spring (14 usable) kept; blank fields -> unknown; missing submit_rank -> 0.5; flag `staff_added` (test flag, not an input) | Dropping them loses 8% of Spring |
| 7 | Submission time | The 4 usable form submissions whose time was lost get their order back from the raw file's response numbers | Real data, not a guess |
| 8 | Previous-term inputs | `course_extra_seats_prev_term`, `course_capacity_requests_prev_term` dropped for now | Missing for all of Spring 2024-25, so they act as a term label |
| 9 | `is_cross_listed` | Dropped as an input | 10 requests, all one course (EECE 798K / MECH 798M), fewer than a leaf needs |
| 10 | Course level | Kept as a number (200-700), not one-hot | Order matters: 500+ get the requested section ~90% of the time, one split |
| 11 | Year of study | Renamed to the new form's codes: E1 -> SO, E2 -> JR, E3 -> SR, E4 -> S4, GR, PhD -> PH; the input stays the number `class_level` | Both forms give the standing **during the requested term** ("E2 going to E3" = E3, 511 of 811 answers), so there is no shift |
| 12 | Student notes | The five note inputs dropped; what notes say is kept under the new form's questions (required this term: 12; graduating: 9; repeating: 4, checked by hand), as non-inputs | The new form has no free-text box; the Spring form had none either |
| 13 | Petition | Kept as an input; the petition question is now on the new form (Rudy, PR #51) | Past forms asked for it |
| 14 | Rule for every input | An input must exist in both the old data and the new form. New questions with no history (repeating, required this semester, graduation) are collected, not inputs yet. Section changes, conflicts and "No registration error" go to staff, not the model | The model learns from the old forms |
| 15 | `term_type` | Train both ways and compare: one combined model (keeps `term_type`) and one model per season (without it) | One term per season: the comparison shows whether a single model is enough |

## The season comparison (in the code)

`trees.season_comparison`, run by `python -m capsis_model trees`: 5 random folds grouped by
student (a student's requests in either term stay on one side; 44 students requested in both).
In each fold, a combined model trains on both seasons and a Spring and a Fall model train on their
own season; every test request is scored by both, so the comparison is paired. Reported in
`report.md` as "One model for both seasons, or one per season".

## Department checklist labels (in the code)

`labeling/checklist.py` labels every request x candidate section with the department's checklist
(November 2026): see [labeling/README.md](labeling/README.md). Blank = unknown, never 0. Reasons
stay blank: past decisions were made orally and not recorded. Coverage on the development terms
(645 requests, 2,975 rows):

- well covered: year and major, timetable fit, room places, occupancy, outcome labels;
- partly: required for major, unlocks later courses (catalogue), restriction errors, petition;
- blank: graduation need, transcript eligibility, course budgets, staff verification, reasons;
- `already_registered_in_course` and `request_is_section_change` left blank on purpose: the
  reconstructed schedules pick up later changes in the requested course (12 students "held" the
  section they asked for although staff rejected or moved them).

Estimated priority columns (`*_inferred`) are kept apart from the evidence-only columns:
graduating this term = holds EECE 502 (10 requests), next term = holds EECE 501 (90), missing the
course delays progression (157 yes, 114 no). Built only from the request-time schedule and the
catalogue, never from staff decisions. To do: staff check a sample; train with and without.

## Open

- Drop `rule_requested_own_prerequisite` (3 requests) and `rule_violations` (a copy of
  `rule_below_standing`)?
- Staff never rejected a request for breaking a catalogue rule (89 requests): check which rules
  `feasibility.yaml` sets to hard.
- Department: are labs split into groups? Is IOEC 418 12 or 14 seats? Do the 2024-25 catalogue
  rules differ from 2025-26? Can staff check the inferred priority on ~20 Fall 2025-26 requests?

## Still to review

- Student and form: `n_submissions`, `requests_this_term`, `student_overrides_before`,
  `student_registered_sections`.
- Course: `is_lab`, `sections_of_course`, `n_existing_options`, `n_clash_free_options`,
  `course_total_requests_per_seat`, `coreq_pair_requested`, the other `rule_*` inputs.
- Requested section: the 13 `asked_` inputs (clashes, capacity, ranks, free seats, room).
- Labels: doubtful labels (assumed section, schedule-only) and "not placed" requests.

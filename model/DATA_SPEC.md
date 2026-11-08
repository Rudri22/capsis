# CAP-SIS data audit and model inputs/outputs

Written 7 November 2026, before the decision-tree work. Aggregate counts only; no student data.
Source: the local clean tables (`data/clean`, from `python -m capsis_data run`), the Resis
inventory (`data/resis`) and the request-time schedule copies (`data/request_time`).

## 1. What the model predicts (output)

**The decision staff made on one override request.** Each request is one student asking for one
course (usually naming a section). Staff answer with one of:

| Decision | Meaning | Training requests, 202520 / 202610 |
|---|---|---|
| `placed_requested` | student gets the section they asked for | 45% / 62% |
| `placed_alternative` | student gets another existing section of the course | 24% / 24% |
| `placed_new_section` | staff open a new section and place the student there | 30% / 13% |
| `rejected` | no placement | 2% / 0.4% |

How it is stored today: one row per **request × option**. The options are every listed section
of the requested course plus one `NEW` (open a new section). `label = 1` on the option staff
chose, 0 on the others; a rejected request has no positive option. A model scores every option,
and the optimizer picks one action per request for the whole term within the seat limits.

**Decided (Section 5, question 2):** the decision tree predicts the request-level decision type
directly (the four rows above), one row per request, instead of this option-level target.

## 2. When the prediction is made

Staff decide after the form closes, for the whole term at once (capacity overrides are almost all
dated after the form closes: 24 of 463 EECE capacity grants before close in 202520, 8 of 808 in
202610). The optimizer works the same way. Today's inputs mix two cut-offs:

- **At arrival:** only what existed when this request was submitted (earlier requests, earlier
  overrides).
- **At form close:** everything submitted on the form that term (all requests, the student's
  other requests, total demand per course).

Both are known before any decision. **Decided:** prediction at form close, and every input
defined at that cut-off (Section 5, question 1).

## 3. Inputs available at prediction time

Status: **A** known when the request arrives; **C** known when the form closes (uses the term's
other requests); **R** reconstructed from final data with the department's rule (2 November 2026:
final minus granted = request time); **fix** needs correcting before use.
Coverage = share of existing-section option rows with a value, 202520 / 202610.

### 3.1 The request (from the form)

| Input | Meaning | Status | Coverage |
|---|---|---|---|
| `term_type` | fall or spring | A | 100 / 100 |
| `major` | student's major (CCE, ECE, CSE, other) | A, **fix** (Section 4.1) | 98 / 100 |
| `class_level` | year of study (1 to 6) | A | 98 / 100 |
| `error_type` | registration error: capacity, class, prerequisite, major | A | 98 / 100 |
| `has_petition` | student attached a petition | A | 100 / 100 |
| `has_student_note` | student wrote a note | A | 100 / 100 |
| `note_time_conflict` | note mentions a time conflict | A | 100 / 100 |
| `note_graduating` | note says the student is graduating | A | 100 / 100 |
| `note_focus_area` | note mentions a focus area | A | 100 / 100 |
| `note_required_course` | note says the course is required | A | 100 / 100 |
| `n_submissions` | times the student submitted the form | C | 100 / 100 |
| `hours_since_form_open`, `submit_rank` | when the request was submitted | A | 94 / 100 |
| `requests_this_term` | the student's requests this term | C | 100 / 100 |

### 3.2 The course and the option (from the published schedule and the catalogue)

| Input | Meaning | Status | Coverage |
|---|---|---|---|
| `is_requested_section` | this option is the section the student asked for | A | 100 / 100 |
| `is_new_section_option` | this option is "open a new section" | A | 100 / 100 |
| `is_lab`, `is_cross_listed`, `course_level` | course type and level | A | 100 / 100 |
| `sections_of_course`, `n_existing_options` | listed sections of the course | A | 100 / 100 |
| `capacity`, `capacity_rel` | section's published capacity, absolute and relative to its sibling sections | A, **fix** (Section 4.4) | 95 / 96 |
| `room_capacity`, `room_slack` | room size, room size − capacity | A | 93 / 95 |
| `start_minute`, `days`, `duration`, `time_rank` | meeting time | A | 95 / 98 |
| `instructor` | section's instructor | A | 95 / 96 |
| 11 catalogue rules (`rule_*`) | standing, prerequisites, corequisites, program fit, plan year | A (C for `rule_requested_own_prerequisite`) | 100 / 100 |

### 3.3 The student's schedule

| Input | Meaning | Status | Coverage |
|---|---|---|---|
| `clash_minutes`, `opt_clash_free` | weekly minutes the option overlaps the student's other courses | R (fixed with `--schedules`, Section 4.3) | 67 / 96 |
| `n_clash_free_options`, `n_clash_free_alternatives`, `is_only_clash_free` | how many clash-free places the student has | R (fixed with `--schedules`) | 67 / 96 |
| `student_registered_sections` | sections in the student's request-time schedule | R | 67 / 96 |
| `student_overrides_before` | overrides the student already got this term in other courses | A | 85 / 100 |

### 3.4 Demand and seats

| Input | Meaning | Status | Coverage |
|---|---|---|---|
| `earlier_requests_for_section`, `demand_pressure`, `section_requests_per_seat`, `fill_rank` | requests for this section submitted earlier | A | 100 / 100 |
| `course_requests_before`, `course_requests_per_seat` | earlier requests for the course | A | 100 / 100 |
| `course_total_requests_per_seat` | all the term's requests for the course per published seat | C | 100 / 100 |
| `coreq_pair_requested` | the student also requested the paired course (lecture/lab) | C | 100 / 100 |
| `section_registered_requesters` | requesting students already in the section | R | 67 / 96 |
| `free_seats_at_open` | public limit − (final enrolled − students staff placed there) | R | 63 / 93 |
| `room_seats_left_at_open` | the same for the shared room | R | 63 / 93 |
| `cap_overrides_before` | capacity overrides already given in the section | A (almost always 0: nearly all capacity grants come after the form closes, Section 2; kept under `--department` for completeness, but close to a constant) | 85 / 100 |
| `course_extra_seats_prev_term`, `course_capacity_requests_prev_term` | last term's totals for the course | A | 0 / 99 |

### 3.5 Never inputs (they are the answer or come after it)

`label`, `outcome`, `placed_crn`, `staff_status`, staff notes (`note_crn`, `note_section`, ...),
`has_override`, `enrolled_crns`, the raw final schedules and enrollment counts, overrides granted
for this request, `label_source`, `label_confidence`. Also left out: `staff_added` (staff entering
a request may reflect the decision), the form type (same as `is_lab`), credits (recorded for
202710 only).

Note: the clean-data guide says enrollment counts, overrides and final schedules are never
features. The **R** inputs use them only through the department's final-minus-granted rule and
only before the decision; this was approved for the Stage 3 runs and should be confirmed with
the professor. They are opt-in (`--schedules`, `--department`) and never in the default feature
set; until the professor confirms, no `--department` result is reported as a headline number.

## 4. Data problems found, and proposed cleaning

| # | Problem | Size | Proposed fix |
|---|---|---|---|
| 4.1 | `major` has free-text values: `451L`, "didn't fill the form", `MECH`, "Mechanical Eng.", "Computational Science", `CS` | 12 requests | map to CCE / ECE / CSE / other / unknown |
| 4.2 | missing `major`, `class_level`, `error_type`, submission time | Spring 2024-25: 2–3% of option rows (major, year, error type), 15% (submission time); Fall 2025-26: none | keep the rows, mark as unknown (a tree can split on "unknown") |
| 4.3 | `clash_minutes` uses the final schedule minus the requested course, so it still contains sections staff granted for the student's other requests | 112 of 2,664 development option rows with a known schedule (always lower, never higher) | **done:** with `--schedules`, recomputed from the copied meetings before any feature, the optimizer or the metrics use it |
| 4.4 | sections with no capacity (22 in 202520, 6 in 202610) or capacity 0 (3 and 3; e.g. EECE 442 filled "by ID") | 5% / 4% of option rows | fill from Resis public limit; flag capacity 0 |
| 4.5 | 57 of 183 training labels in 202520 (31%) have `section_from = assumed_requested`: the placed section was assumed to be the requested one, without evidence | 57 requests (6 in 202610) | keep but flag; test the model with and without them |
| 4.6 | 95 labels come from the final schedule only (medium confidence); staff note and schedule disagree on 10 (202520) and 37 (202610) | 17 / 78 requests | keep; report agreement on high-confidence labels separately |
| 4.7 | placed in a section the option list does not contain | 1 (202520) | stay excluded (no model can pick them) |
| 4.8 | no schedule file for a third of 202520 requesters (67% covered) | 33% of 202520 option rows | keep as unknown; report results by coverage |
| 4.9 | 202710 (Fall 2026-27, 192 labelled requests) is unused: the export is from August–September 2026, while the term was in progress | +30% training data | ask the department for the final 202710 export, then add it |
| 4.10 | `room_capacity` empty for all 202710 options | 202710 only | fill from Resis |
| 4.11 | the option list is every section in the **final** schedule, so sections staff opened after the form (the new-section decision) are listed as options and leak into the number of sections, clash-free alternatives, relative capacity and ranks | 7 sections, 214 option rows in options.csv (development terms); 3 more used for new sections were asked for on the form and stay | **done:** `data.staff_opened_sections` removes them before any feature (trees, data report, and `evaluate` unless `--keep-opened-sections`) |

Not problems: no duplicate request ids, no student with the same course twice, every request has
at most one positive option.

## 5. Decisions for the decision-tree run (decided 8 November 2026)

1. **Prediction time: at form close.** The model predicts once the form closes, for all of the
   term's requests together, as staff do. Every input uses that cut-off: anything known at form
   close may be used (the term's whole demand, the student's other requests, schedules and seats
   at form close); nothing after it (decisions, overrides granted for these requests, final
   schedules beyond the department's final-minus-granted rule).
2. **Output: one decision per request.** One row per request; the tree predicts requested section,
   another section, new section or rejected. When it predicts another section, a simple rule picks
   which one (clash-free first, then most free seats), and that rule is reported separately.
   Option-level scores stay available for comparison with the earlier GB results.
3. **Cleaning: fix, flag, test both.** Apply 4.1, 4.2, 4.4 and 4.10 (4.3 and 4.11 are done). Keep the
   assumed and schedule-only labels (4.5, 4.6) but flag them, and report every result with and
   without them. Ask the department whether the "not placed" requests are rejections and for the
   final 202710 export (4.9).

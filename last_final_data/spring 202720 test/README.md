# Spring 2026-2027 (202720) — test inputs for the selected model

A prospective test set: the Spring 2026-2027 EECE requests prepared as the
selected model's 10 inputs, so the model can predict on a term it was not
trained on. Spring is still mid-registration, so these requests have **no final
department decisions yet** — the department will review the model's predictions
request by request and confirm which are right.

## Files

| File | What it is |
| --- | --- |
| `spring model inputs (all 10).xlsx` / `.csv` | The 10 model inputs for 395 Spring requests (7 base + 3 competition), with course, student year and requested CRN. Pseudonymous request IDs only. |
| `resis spring 202720 schedule.json` | The Spring section schedule pulled from RESIS (CRN, course, section, published seats, meeting times, rooms). Course/section data only — no personal fields. |

The raw registration forms and the student course schedule are **not** included:
they contain student ID numbers. They were used only to build the pseudonymous
inputs above.

## How it was prepared

Built through the project's own feature pipeline for term `202720` (the same
`capsis_model` code used for the training and Fall inputs), in a decisions-free
mode because Spring has no outcomes yet.

- **Requests:** 345 course requests + 107 lab requests → 395 prepared
  (3 requests with invalid CRNs removed; 13 blank-CRN requests kept and treated
  as any-section / joker).
- **Student year:** the Spring forms use registrar codes, mapped to the model's
  E-scale on the department's instruction (Karen, 1 Dec 2026):
  **SO → E1, JR → E2, SR → E3, S4 → E4** (GR → 5, PhD → 6).
- **Capacities and competition:** published seat limits, demand and competition
  features from the RESIS export and the forms.
- **Room features** (`asked_room_seats_left_at_open`, `course_unmet_room`): use
  the **actual physical room size** of each section's room (fixed AUB room
  sizes, matched by location), as the model requires — not the published limit.
- **`clash_free_alternatives`:** the real PR#53 feasibility checker (prerequisites
  off, clashes as warnings) plus each student's timetable.

## Reading the inputs

Blank cells are correct "unknown" values the tree handles as missing: the 13
any-section requests have no `requested_crn_requests` / `higher_priority_competitors`
(they named no section), and `asked_fill_rank` is blank where a section has no
demand rank. The `Student year`, `Course` and `Requested CRN` columns are for
reading only; the model uses the 10 input columns.

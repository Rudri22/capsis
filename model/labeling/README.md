# Department checklist labels

Labels the past requests with the department's checklist (November 2026): student priority,
class/year and major, eligibility, request and timetable, capacity, and outcome labels.
Development terms only (202520, 202610); the locked test term is never read.

From `model/`, with the clean tables, RESIS exports and request-time schedules in `data/`:

```powershell
python -m labeling.checklist
```

It writes `outputs/labeling/checklist_labels_dev.csv` and `.xlsx` (git-ignored: pseudonymous
rows). The workbook has a Read me, a Field guide (where every field comes from, with 1 / 0 /
blank counted by formulas) and the Labels sheet. `--repeat-notes` points to the hand-checked
repeat notes, kept local; without it, `repeating_course` uses the previous term's schedules only.

## Rules

- One row per request x candidate section; `NEW` = open a new section.
- **Blank = unknown or not applicable, never 0.** A one-hot group (year, major) is all blank when
  the value is unknown.
- **Reasons stay blank.** Past decisions were made orally; an unrecorded reason is not invented.
- `request_approved`, `candidate_section_assigned` and `reason_*` are labels: never inputs.
- Student answers (year, major, registration error, petition, notes) are claims, not verified.
- `already_registered_in_course` and `request_is_section_change` are left blank: the
  reconstructed schedules (final minus granted) pick up later changes in the requested course.
- Columns ending in `_inferred` are estimates (e.g. holding EECE 502, the second half of the
  Final Year Project, = graduating this term), built from the request-time schedule and the
  catalogue only, never from staff decisions. They are kept apart from the evidence-only columns
  and should be checked by staff on a sample before they are trusted.

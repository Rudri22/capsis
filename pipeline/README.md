# CAP-SIS data pipeline (`capsis_data`)

Turns each term's raw registration files (request forms, section schedule, overrides, student
schedules) into **one set of clean tables with the same columns for every term**, spring or
fall, any year. Real student IDs are replaced by keyed pseudonyms in the first step.

No data lives in this repository: the code reads the raw files where they are and writes the
clean tables to a folder you choose (`.gitignore` blocks `.xlsx`/`.csv` anyway).

## Run

```bash
cd pipeline
python -m capsis_data run \
  --raw    "<CAP-Files folder holding 'DataSet - 2024-2025', 'DataSet - FALL', ...>" \
  --out    "<output folder>" \
  --secrets "<secrets.json OUTSIDE OneDrive and Git>"      # created on the first run
# optional: --terms 202610 202710
```

Needs Python 3.10+, pandas, openpyxl, cryptography. About 30 seconds for four terms.

Outputs under `<out>`:

| Path | What |
|---|---|
| `clean/<table>.csv` | the tables below, all terms stacked |
| `clean/report.md` | per-term counts, where each decision came from, data issues and assumptions |
| `vault/id_vault.enc` | encrypted pseudonym -> ID map; useless without the secrets file |

To look up one student (logged): `python -m capsis_data reidentify --out <out> --secrets <file> --pseudonym S-1a2b3c4d5e --reason "..."`.

**Keep `secrets.json` safe.** Lose it and the next run gives everyone new pseudonyms and the
vault can't be opened. Never put it in OneDrive, Git or a chat; a password manager is best.

## Terms

All term differences live in [`capsis_data/terms.py`](capsis_data/terms.py): file names, the
master sheet of each form, summary sheets to skip, the schedule header row, and CRN renames.
Adding a term = adding one entry there.

| Code | Term | Notes |
|---|---|---|
| 202520 | Spring 2024-25 | course master is "Sheet1 (2)"; staff notes in `Column1`-`Column3` |
| 202620 | Spring 2025-26 | staff notes mostly in "Points - Type of restriction error" |
| 202610 | Fall 2025-26 | master "22.5.25"; staff decisions in "Feedback - Class" / "Email sent"; EECE 442 renumbered |
| 202710 | Fall 2026-27 | term in progress; student schedule export covers about 64% of requesters |

Every row carries `term_code`, `academic_year` and `term_type`, so terms never mix by accident.

## Tables

**requests**: one row per student x course (repeat submissions merged, latest kept).
`request_id, student, course, cross_listed_as, is_lab, requested_crn, major, class_code`
(class during the requested term: fall forms' "E2 going to E3" -> E3), `class_level` (1-4 = E1-E4,
5 = GR, 6 = PhD), `class_raw, error_type` (capacity / class / prereq / major), `has_petition,
start_time, hours_since_form_open, requests_this_term, n_submissions, staff_added` (row staff
added for a student who never filled the form), `tabs`, and flags from the student's own note
(`has_student_note, note_time_conflict, note_graduating, note_focus_area, note_required_course`;
the note text itself is dropped).

**sections**: one row per CRN. `course, section, title, days` (MTWRFS, R = Thursday),
`start_minute, end_minute, duration, room, capacity` (as published), `capacity_cell_edited`
(cell like "37+5"), `room_capacity, room_slack, instructor, sections_of_course,
listed_in_schedule` (False = named by requests/notes/overrides/schedules but missing from the
export), `enrollment_post_decision` (**label/diagnostic only, never a feature**).

**meetings**: weekly meetings of each section (lecture, recitation, lab, experiential).

**enrollments / enrollment_meetings**: the final student schedules (post-decision; used for
labels and clash checks only). **overrides**: overrides granted (post-decision).

**decisions**: one row per request.

| Column | Meaning |
|---|---|
| `outcome` | `placed_requested`, `placed_alternative`, `placed_new_section`, `rejected`, `not_placed` (inferred), or excluded: `already_registered`, `duplicate`, `withdrawn`, `unresolved`, `placed_section_unknown` |
| `placed_crn` | where the student was placed |
| `label_source` | `staff_note`, `override` or `schedule` |
| `label_confidence` | high (staff wrote it), medium (override or final schedule), low (not placed, inferred from absence) |
| `section_from` | how the section was found: `note_crn`, `note_section`, `note_new_section`, `assumed_requested`, `override_crn`, `schedule` |
| `train_default` | in the default training set (placed or rejected, high or medium confidence) |
| `staff_status`, `note_*`, `schedule_disagrees`, `enrolled_crns`, `has_override` | diagnostics |

Decision rule: **staff note first** (decoded from whichever staff column was used; CRN >
section number > requested CRN if staff granted without naming one), **then an override**, **then
the final schedule** (enrolled = placed there; in the file but not in the course = not placed).

**options**: one row per request x candidate section (every section of the course, plus one
`NEW` option for a section opened later). Features use only what was known when the request
arrived: section capacity and timing, room capacity, demand from earlier requests, clashes with
the student's other courses. `label` = 1 for the placed section (or `NEW`), 0 otherwise; empty
when the request is excluded.

## Tests

`pytest pipeline/tests` checks the staff-note decoder on wordings from all four terms.

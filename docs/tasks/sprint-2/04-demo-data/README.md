# Task 4: Generate realistic demo data

**Category:** Demo data and fixtures  
**Owner:** Karen  
**Status:** In Review (23 October 2026 snapshot)  
**Jira:** [SCRUM-21](https://gapsters.atlassian.net/browse/SCRUM-21)  
**Branch:** [`karen-sprint-2-task-4`](https://github.com/Rudri22/capsis/tree/karen-sprint-2-task-4)

## Existing files

| File or folder | Purpose |
|---|---|
| [`web/core/management/commands/seed_demo.py`](../../../../web/core/management/commands/seed_demo.py) | The `seed_demo` management command. |
| [`web/core/management/commands/_demo_terms.py`](../../../../web/core/management/commands/_demo_terms.py) | Generated: the real EECE timetable of the four semesters `seed_demo` can build. |
| [`web/tests/test_seed_demo.py`](../../../../web/tests/test_seed_demo.py) | Timetable copy, request mix, demo users, repeat-run and per-term tests. |
| [`web/core/models.py`](../../../../web/core/models.py) | Shared schema that generated demo records follow (unchanged, no migration). |
| [`web/tests/conftest.py`](../../../../web/tests/conftest.py) | Small synthetic test fixtures; separate from the demo generator. |

## How to run it

```bash
cd web
python manage.py seed_demo                     # Spring 2025-2026 (202620), 300 requests
python manage.py seed_demo --reset             # replace that term's data
python manage.py seed_demo --term 202710       # Fall 2026-2027
```

With Docker: `docker compose exec web python manage.py seed_demo`.
`--term` is one of the four real semesters: 202520 (Spring 2024-2025), 202610 (Fall 2025-2026),
202620 (Spring 2025-2026) and 202710 (Fall 2026-2027). The command prints a summary, the request
mix and a random password for newly created `staff1` (Staff) and `admin1` (Admin) accounts. Existing accounts are never changed.

## What it creates

- **The real timetable of that semester:** every EECE course it offered (52-59 courses) and every
  section (138-184), each with its real CRN, days, times, room, capacity and room capacity.
  Cross-listed courses are stored once, with all their CRNs (e.g. EECE 490 with EECE 690).
  Instructors appear as `Demo Instructor <n>` (the same number for the same person that term)
  or `Staff`; no names are stored.
- **200 synthetic students** with pseudonyms like `S-3fa91cdemo`: CCE 53%, ECE 24%, CSE 23%.
  Spring: E3 40%, E2 25%, E4 21%, E1 8%, GR 4%, PhD 2%. Fall (students have moved up a year):
  E3 48%, E2 and E4 23% each, almost no E1. Each has 2-5 clash-free EECE sections at their level.
- **`--requests` synthetic requests** (default 300), all pending: 87% capacity and, for the rest,
  class 72%, prerequisite 22% and major 6% (261 / 28 / 9 / 2). Courses are requested in
  proportion to the real requests of that semester. Students almost always name a CRN that fits
  their schedule; petitions come with prerequisite requests; most students send one request.
- **Timing of that semester's request form:** 202520 opened 19 November 2024 09:15, 202610
  30 April 2025 08:00, 202620 13 November 2025 11:00, 202710 29 April 2026 08:00. About 70% of
  requests arrive on the opening day, the rest over the following week.

## How realistic it is

Courses and sections are copied from the department's EECE course schedules (timetable facts
only). The proportions for students and requests come from aggregate counts over the four
semesters: request forms, course schedules, student schedules and unused overrides. No student,
request or instructor record is in the repository. Missing capacities or room capacities in the
source (a few sections, and most Fall 2026-2027 room capacities) are filled with typical values.

Known differences from the real data:

- **Differs from the Jira text:** the task asks for about 30 courses with 2 to 4 sections each.
  The command copies the real timetable instead (52-59 courses, 1-14 sections per course).
- The 87% capacity share comes from the task. It matches Fall 2025 and Spring 2026 (86-88%);
  Spring 2025 was 60% and Fall 2026 95%.
- Demo sections look nearly empty: only the 200 demo students are enrolled, while real sections
  are often full. The model has no separate enrolment count.
- Graduate requests for a cross-listed course are stored under its undergraduate code
  (EECE 490, not EECE 690), as the data model keeps one course per cross-listing.
- Only the four real semesters are supported; there is no summer data.

## Validation and repeat runs

- `--term` must be one of the four real semesters; `--requests` must be 1-2000.
- If the term already has sections or requests, the command stops without changes and asks for
  `--reset`.
- `--reset` deletes that term's sections and requests (with their suggestions and decisions) and
  demo students left without data. Courses are shared across terms and are only updated.
- The same `--seed` (default 21) always produces the same data, so every teammate sees the same demo.
- `_demo_terms.py` is generated from the department files, which stay outside the repository.
  To change the timetable, regenerate that file rather than editing it by hand.

## Completion criteria

- [x] The seed_demo command creates synthetic terms, sections, students, and requests.
- [x] Generated records match the request mix and relationships specified in Jira.
- [x] The generated data supports the dashboard, scoring, and review demonstrations.
- [x] Validation and repeat-run behavior are documented and tested.

## Completion evidence

- Tests: `pytest tests/test_seed_demo.py` (included in CI).
- Pull request, passing CI run and merge: add the links once merged.

[Back to Sprint 2](../README.md) · [Complete file map](../../../file-map.md)

### Review correction

Existing accounts named `staff1` or `admin1` are preserved, including passwords, groups and staff flags. The command creates missing demo users only and prints a random password only for those new users. Re-running or resetting demo data does not reset existing accounts.

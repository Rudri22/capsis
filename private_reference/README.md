# Training timetable reference - 930 requests

`training_timetables_930_requests.csv` has one row for each request in the selected tree's training cohort: 182 requests in Spring 2024-25, 463 in Fall 2025-26 and 285 in Spring 2025-26. Filter the semester or search for a request ID to find a timetable. The student identifier is pseudonymous; a student's timetable may appear on multiple rows if they submitted multiple requests.

## What is in the table

- Semester and term code identify the correct semester.
- Request ID, student pseudonym and requested course identify the request.
- Timetable status distinguishes reconstructed records, missing source schedules and a reconstruction with no retained sections.
- Retained sections and sections without meeting times summarize available information.
- The last column lists each retained course, its CRN and available meeting days and times. A missing meeting is shown as `meeting time unavailable`.

There are no staff decision labels or granted-section identifiers in this table. It contains student-level pseudonymous timetable data and must be handled as private academic data.

## How the schedules were prepared

The department's training-semester student schedules were provided after registration decisions. The project's existing reconstruction removes sections identified by the recorded grant CRN for each student in that semester, across all of that student's requests. The retained sections are displayed here; original files are not modified.

These are **partial reconstructions**, not verified snapshots at each request's submission time. Other later additions, drops and swaps cannot be reliably removed without dated registration records. Removing all known granted sections may also omit a section that was already held before a later request. A decision with an unknown granted CRN cannot be removed reliably. Do not treat an absent schedule or an empty reconstruction as an empty timetable.

## Coverage

| Semester | Requests | Reconstructed timetable available | No source timetable | No sections remain; completeness unknown |
|---|---:|---:|---:|---:|
| Spring 2024-25 | 182 | 118 | 64 | 0 |
| Fall 2025-26 | 463 | 447 | 15 | 1 |
| Spring 2025-26 | 285 | 284 | 1 | 0 |
| **Total** | **930** | **849** | **80** | **1** |

The source is the selected tree's 930-request training table and the existing `schedules_without_granted_sections.csv`, `meetings_without_granted_sections.csv` and request-level coverage records. The Fall 2026-27 test cohort is not included.


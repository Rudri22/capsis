# Copies of final schedules without granted sections

`python -m capsis_data.request_time --clean PATH --out NEW_DIRECTORY` (from `pipeline/`)
creates a separate, pseudonymous copy of the schedules for students with requests.
It never overwrites the source tables or writes to the live database.

For each student and term, only CRNs with a recorded `placed_*` outcome and a known
`placed_crn` are removed. This includes grants through the student's other requests,
so those placements are not left in the copied schedule. The course's other sections
are not deleted. Already-registered, rejected and pending outcomes do not remove a
section. Duplicate enrollment and meeting rows are collapsed. Term boundaries remain
separate. Successful decisions without an identified CRN are flagged, not guessed.

The output includes schedules, matching meetings, a removed-section audit, per-request
coverage, and a manifest with source SHA-256 hashes and aggregate counts.
The output directory must be new, preventing accidental source replacement.

These are **partial reconstructions**, not verified schedules at request time. Removing
known grants cannot restore earlier dropped courses, reverse unknown swaps, determine
registration dates, or prove that retained courses predate the request. An empty result
does not prove an empty schedule. The audit itself uses outcome data, so the output
does not establish that model evaluation is leakage-free.

The department confirmed on 2 November 2026 that the final schedule minus the granted
sections is the schedule at request time. On that basis the copies are an **opt-in** model
input: `python -m capsis_model evaluate --schedules DIR` adds two schedule columns and
recomputes clash minutes from the copied meetings. They are never loaded by default, and
never used for occupancy calculations or staff schedules. The removed-section audit uses
decisions and is never a model input.

Verified request-time schedules need a complete opening snapshot plus dated ADD/DROP
events, or complete per-request snapshots with an as-of timestamp. Final schedules and
decisions remain available separately as historical evidence and labels.

## Local export on 2 November 2026

| Term | Granted enrollment rows removed | Enrollment rows retained |
|---|---:|---:|
| 202520 | 89 | 654 |
| 202610 | 310 | 1,733 |
| 202710 | 101 | 572 |
| Total, without the locked term | 500 | 2,959 |

Successful decisions without a granted CRN are flagged in the coverage file, as are
request records whose student has no final schedule available. Coverage retains
source request IDs, including source-marked duplicate requests, for traceability;
schedule enrollment rows are unique per student/term/CRN.

The export also covers the locked test term 202620, as a data transformation only; its
counts are left out here. No model evaluation, fitting, tuning, or locked-term result was run.

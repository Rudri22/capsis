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
does not establish that model evaluation is leakage-free. It is not automatically
loaded into training, GNN registration edges, occupancy calculations or staff schedules.

Verified request-time schedules need a complete opening snapshot plus dated ADD/DROP
events, or complete per-request snapshots with an as-of timestamp. Final schedules and
decisions remain available separately as historical evidence and labels.

## Local export on 2 November 2026

| Term | Granted enrollment rows removed | Enrollment rows retained |
|---|---:|---:|
| 202520 | 89 | 654 |
| 202610 | 310 | 1,733 |
| 202620 | 213 | 1,371 |
| 202710 | 101 | 572 |
| Total | 713 | 4,330 |

Six successful decisions lack a granted CRN. The coverage file flags these and the
196 request records whose student has no final schedule available. Coverage retains
source request IDs, including source-marked duplicate requests, for traceability;
schedule enrollment rows are unique per student/term/CRN.

Exporting the locked term's schedule copies is a data transformation only. No model
evaluation, fitting, tuning, or locked-term result was run.

## Reviewed opt-in model usage

The reviewed model branch supports `capsis_model evaluate --schedules DIR` as an
explicit historical reconstruction experiment, following the department's
2 November 2026 rule (final schedule minus granted sections). This is not evidence
of a complete, verified request-time schedule. The new `allocation-plan` experiment
requires a separate verified fact snapshot; reconstructed schedules cannot satisfy
that contract. Never use the removal audit as an inference-time input.

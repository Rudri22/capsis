# Allocation policy experiment: first fix

This is the first step of the retraining handoff, not a completed model-versus-
department evaluation. It integrates the reviewed PR #49 model with main's single
canonical allocator. No classifier parameters, final-test results, live records
or website policy are changed by this experiment.

## Objective order

The existing `legacy` policy remains the default for website and historical-table
adapters. The new `course_access` policy is explicitly selected by the experiment:

1. Maximize distinct student/course accommodations.
2. Preserve recorded, evidence-backed priorities; no inferred year/major weights.
3. Minimize authorized optional section openings before optimizing balance.
4. Minimize the sum of per-course fill-rate gaps, then squared-fill dispersion.
5. Maximize assignments to requested sections.
6. Minimize recorded disruption and expansion costs.
7. Maximize supplied learned scores, then apply stable input-order tie-breaking.

Each stage uses the same feasibility constraints. Access and priorities are
locked before balance. The gap stage locks the vector from one jointly feasible
plan; the dispersion stage cannot trade a worse course gap for a better average.
At zero tolerance, subsequent stages preserve each course's achieved gap and
squared-fill dispersion. Capacities are fixed inputs, not expansion variables.
Every supplied section remains in the balance report, including sections with no
candidates. Single-section courses have comparative balance `null` (N/A).

`balance_tolerance_pp` defaults to **0 percentage points**. A nonzero value is an
explicit department policy, not a tuning parameter: it relaxes each course's gap
bound relative to the joint balance-stage plan. Under that setting, dispersion
remains a balance-stage preference rather than a later hard lock. The report
still exposes the final gap and mean absolute deviation. Do not silently choose
a nonzero tolerance to obtain more requested-section assignments.

The allocator reports completed stages, unfinished stages, placement bounds,
per-stage relative solver gaps and bounds, and final per-course fill rates. A
validated timeout incumbent is feasible, not a lexicographic optimum.

## Reproduce the synthetic example

From `model/`, using the project Python environment:

```powershell
python -m capsis_model allocation-plan --facts examples/balance_snapshot.json --out outputs/objective_fix/legacy --objective-policy legacy
python -m capsis_model allocation-plan --facts examples/balance_snapshot.json --out outputs/objective_fix/research --objective-policy course_access --balance-tolerance-pp 0
```

Choose fresh output paths for later runs; the command refuses to overwrite prior
results. Each run writes private `results.json` and `manifest.json` with input
hashes before/after, output hash, source hashes, configuration and solver-library
versions. The committed example contains invented students, sections and scores.

Two sections each start with 20 students and have a fixed 40-seat target. Ten new
students can use either section, all request section A, and all have scores that
favor A. These independently checked results are expected:

| Policy | New course access | Final A / B enrollment | Fill-rate gap | Requested section |
|---|---:|---|---:|---:|
| Legacy | 10 / 10 | 30 / 20 | 25 percentage points | 10 / 10 |
| Course access, zero tolerance | 10 / 10 | 25 / 25 | 0 percentage points | 5 / 10 |

This demonstrates the priority correction. It does not establish that the model
outperforms staff on real requests.

## Input contract and current boundary

The research output flags student/course pairs without a proposed placement
for human-in-the-loop intervention. Each queue entry includes
`decision_action: "human_intervention"`, its pending review status, and why
the optimizer could not propose a seat. A proposal for an alternate section counts
as course access. The department decides the outcome of each pending request.
Supply `request_roster` as a list of `student` and `course` pairs to include
requests with no candidate sections. The report indicates whether the queue
covers the supplied roster or only the pairs represented by candidates.

For an E4 preference trial, provide `e4_balance_allowance_pp` (0 to 2) with a
department benchmark. Mark verified E4 candidates with
`verified_class_level: "E4"`. The optimizer starts with a strict department
balance plan that favors giving E4 students new course access. It can then use
the specified allowance in a course only if it gives at least one more E4
student new access there. Course access totals and E4 placements per course
cannot fall below the strict plan. The report shows each plan's E4 counts.
The existing seat, timetable, eligibility, and room constraints still apply.
At a fixed number of seats, a change in priority may send a different request
to staff review. Omit the field to use the standard policy.

To compare two already-built plans on the same roster and starting inventory,
run `python -m capsis_model.compare_department_plans snapshot.json --out comparison.json`.
The snapshot supplies the term, evidence reference, section capacities and
starting enrollments, each student's held and requested section, and both
plans' final placements. The report compares course access, fill-rate gaps and
requested-section matches. Validate eligibility, timetables and shared-room
limits before comparing the plans.

`allocation-plan --help` exposes the implemented flags. `AllocationConfig` is the
equivalent Python configuration. The JSON example documents the initial schema:

To compare against a department plan over the same requests and offered sections,
include `department_section_grants` (a map of section resource IDs to the
department's new-grant count, including explicit zeros) and `department_reference`
(the source of those counts). With `course_access` and zero tolerance, every
course must receive at least as many new placements and stay within the
department's fill-rate gap, measured using the shared starting enrollments and
fixed capacities. The allocator improves requested-section matches within those
targets before using finer balance and learned scores to break ties. It reports
the change in access and gap for each course. An infeasible comparison returns
an error instead of relaxing either target. This mode takes a fixed offered
inventory and currently supports new-course requests.

- Evidence must be explicitly synthetic or a supplied verified request-time
  snapshot with an evidence reference and complete offered-section inventory.
  The parser checks the contract; it does not certify the underlying evidence.
- Each candidate needs pseudonymous student/course identifiers, verified
  eligibility and timetable evidence, an explicit allowed flag, recorded priority,
  requested-section flag, resource use and score. Negative scores remain eligible;
  no score threshold removes a feasible candidate before access is optimized.
- `new_course` snapshots cover new requests in concrete offered sections.
  `mixed_existing_sections` snapshots add keep-or-move choices for verified
  holdings. Set `not_already_enrolled` explicitly for every candidate and mark
  exactly one allowed option per existing holding with `retains_existing: true`.
  Its resources include the held section and every shared resource that seat
  consumes. Starting occupancy for each resource includes the held seats.
  The engine guarantees one option for every existing holding. The report
  counts newly placed requests separately from preserved existing access.
- Mixed snapshots require the `course_access` policy and an existing section
  inventory. To enforce the department benchmark, supply
  `department_final_enrollments` for every offered section and a
  `department_reference` from the same cohort and background enrollments.
  The benchmark preserves each course's access count and caps its fill-rate
  gap at the department's gap before maximizing requested-section matches.
  A benchmark uses zero tolerance. Include incompatibilities among keep and
  move options in `conflicts`, including across courses. The standalone
  comparator reports final outcomes on the original starting enrollments.
  Authorized section openings for mixed snapshots remain pending.
- Every resource needs an explicit authorized expansion limit, including zero.
  Extra seats share a per-course budget across sections, with one seat per unit.
  Physical/shared rooms must be included as separate constraints. Empty conflict
  lists and budget mappings must be supplied explicitly, not inferred from missing
  evidence. Unknown/reconstructed evidence is refused rather than recast as valid.
- Historical simulation tables and the four-action classifier are not wired into
  this command. No per-section probabilities are invented from action predictions.

## Validation and next step

Regression tests cover access/priority precedence, balance before preference and
score, per-course locks under coupled resources, unequal capacities, fixed full
sections, optional openings, shared room and course budgets, duplicate submissions,
incomplete facts, explicit tolerance and solver timeouts. Tiny allocations are
also checked against independent exhaustive enumeration. The earlier PR review
regressions remain part of the integrated test suite.

Next, audit private request-time facts and build the real-data adapter: complete
offered inventories, existing course holdings and moves, all mandatory meetings,
approved eligibility exceptions, physical/shared capacities, and course budgets.
Only then connect out-of-sample predictions, compare exact CRNs and course balance
with staff, and use valid development plans for parameter selection. The already
inspected 202710 term remains retrospective; no new final test is run here.

# One CAP-SIS allocation engine

> Historical shared-engine design. The selected website model uses the pinned
> PR70 joint allocator through `workflow/pr70.py`; see
> [model release](model-release-pr70.md) and [current workflow](current-workflow.txt).
> This page's engine/budget descriptions apply to the older coordinated routes.

## What is shared

`web/capsis_allocation/engine.py` is the single allocation implementation. It has
no Django or pandas dependency. Both existing Docker images include it.

- `workflow/services.py` converts current department records into candidates and
  resources. It also uses this engine for the assignable-capacity calculation.
- `model/capsis_model/optimizer.py` and `policy.py` are compatibility adapters and
  research option generators, not separate solvers. `research_allocation.py`
  converts their tables into the same candidates/resources. The model import
  bridge requires the normal full repository checkout, including `web/`.
- The old `greedy()` name delegates to the shared engine; it cannot bypass room
  or new-section constraints through an alternate allocation algorithm.

Scoring and allocation remain different jobs. Rules, CatBoost or a future Random
Forest can supply scores without changing the solver or authorizing exceptions.

## Objective order

The engine solves and locks each objective before starting the next:

1. Maximize accommodated requests, with at most one candidate per request.
2. Maximize the sum of recorded department priority values.
3. Maximize candidate preference scores minus authorized expansion costs.
4. Minimize the sum of per-course peak projected section occupancy rates when
   verified occupancy/capacity data are supplied.
5. Minimize the sum of squared projected occupancy rates among solutions with
   the same best peaks. This prevents a fixed full section from masking poor
   distribution among the remaining sections. The integer-seat epigraph is exact.
6. Prefer stable input order for otherwise equivalent solutions.

More placements take precedence over priority. Priority is still department-entered
on the website; the new binary labeling checklist does not automatically create a
graduation/major/repeat priority policy. No unapproved policy weights were added.
Requested-section preference precedes balancing, so the engine does not move a
student from their requested section solely to improve balance.

Input order is stable, but equivalent solutions may still tie under the final
aggregate objective. Do not treat a solver tie as an academic reason for approval.

## Mandatory limits

- At most one placement per request.
- Explicit forbidden candidates remain forbidden regardless of their score.
- Explicit section major restrictions, with CCE/ECMP and ECE/EECE aliases;
  CSE remains a distinct major.
- Section, shared-room and department course-budget resource limits.
- Pairwise incompatibilities across one student's jointly considered requests.
- Explicit expansion bounds and group budgets, including simulated new-section
  budgets in research mode.

The website preserves its closed-form, setup-readiness, same-semester RESIS,
verified-time, conditional-drop and stale-plan approval checks. An approved
exception is not an additional seat and cannot override a room or course budget.

## Major restrictions and exceptions

Staff can enter comma-separated **Allowed majors** in section settings. Blank
means no explicit major list has been entered; it does not certify that all
university eligibility checks were performed. Staff eligibility evidence is
still required before approval. Generation and approval both check the list.

A reported major-registration error also requires resolution. Use the explicit
major-exception approval field with verified eligible status and supporting
official evidence. A student marking **petition submitted** is never enough.
The research prerequisite checker likewise distinguishes a submitted petition
from the new `petition_approved` evidence field.

The research feasibility engine now treats known R4 restrictions as hard. Missing
tables still produce named warnings. This engine cannot infer a student's completed
prerequisites without a transcript or official evidence. Curriculum requirements
and eligibility prohibitions are distinct; a course not required for CSE is not
automatically forbidden to CSE. Existing 2025-26 curriculum tables are not silently
applied as authoritative restrictions for every semester/catalog year.

Research candidate tables can supply `major`, `allowed_majors` (a sequence of codes)
and `major_exception_approved`. Historical simulation defaults and missing tables
must be disclosed; using the shared engine does not turn a simulated seat snapshot
into real request-time evidence. Live placement never opens hypothetical sections.

## Solver guarantees and limits

SciPy/HiGHS MILP is the only backend. Each call has one total time budget across
all objective stages (15 seconds for a website plan; 60 seconds for research).
Returned integer values are checked against bounds, resource limits, request
uniqueness, conflicts and locked earlier objectives. Invalid/fractional results
are rejected. Eligibility/exception flags must be actual booleans, not strings or
numbers. Invalid/missing existing-section CRNs are rejected, never treated as
resource-free placements. Known physical room limits also cap simulated public
free seats, even when the published registration limit exceeds the room limit.
If no valid incumbent exists, generation fails without publishing
a replacement plan. A timeout may return a validated feasible incumbent but is
never reported as optimal. Expansions report only capacity actually needed.

Results include completed/unfinished objectives, objective values, elapsed time,
and the placement-count upper bound when available. A plan may have a proven
maximum placement count while its priority or balancing stage is unfinished;
the status distinguishes these cases. Website generation stores these diagnostics
in the audit record and original proposal; research results expose them in attrs.
Sparse constraints are assembled once and extended with objective locks rather
than rebuilt for each stage.

The engine's `Optimal` status means optimal for the supplied data and configured
objective order. It is not a claim of academic policy correctness or predictive
accuracy. The website continues to require staff approval before offers.

## Updating and testing

Apply `python manage.py migrate` from `web/` (migration 0020 adds major lists and
explicit exception approval). Existing restrictions default to empty lists;
existing requests receive no automatic exception approval. Existing generated
plans become stale through the allocation-policy digest change and require
regeneration before approval.

Tests use synthetic records only:

```text
cd web
python -m pytest tests/test_allocation_engine.py tests/test_workflow.py

cd ../model
python -m pytest tests/test_shared_allocation.py tests/test_model.py tests/test_feasibility.py
```

Coverage includes independent exhaustive-search comparisons, adversarial scores,
shared budgets, joint timetable conflicts, numerical/timeout rejection, explicit
CSE restrictions and approval-time revalidation. Historical accuracy numbers in
`model/BASELINE.md` predate this engine. They are not fresh results for this version.
Do not run or tune against the locked final semester as a software validation step.

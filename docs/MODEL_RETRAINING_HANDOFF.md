# CAP-SIS: course access, section balance and requested-section preference

## Task

Improve and retrain the modeling pipeline according to the priorities below. This
is a separate model/evaluation task, outside the website. Do not redesign the UI,
change live semester records, send offers or publish student data.

Deliver working code, tests, reproducible development results, and concrete
allocations that can be compared with the department's decisions per course.
Do not stop at changing classifier parameters or reporting higher accuracy.

## 1. Start from the right code

- PR #49: https://github.com/Rudri22/capsis/pull/49
- Reviewed implementation: `6cd696155310e17ac9f688928d0a4b4939f72cb0`.
- Refreshed evaluation: `8b7b0403d53c8ad3e7b1df46328eb392037636de`.
- As checked on 19 November 2026, PR #49 remains open and is stacked on #47.
  Verify the current refs before starting; do not assume the website checkout
  already includes the reviewed decision-tree code.
- Preserve unrelated local changes. Integrate the reviewed model changes with
  the current canonical allocation engine in an isolated checkout/branch.
- The canonical engine in this workspace is `web/capsis_allocation/engine.py`;
  `model/capsis_model/allocation.py` is its model adapter. Maintain one allocation
  engine. Do not restore an older independent solver from the PR's base branch.

The previously reviewed model fixes must survive integration: same-term-only
student backfill, shared room limits, label-independent opening cutoff, handling
of used-then-dropped grants, final training-option propagation, complete mandatory
meeting constraints, and integer-feasible room allocation.

## 2. The actual objective

We want the model to provide the course, preserve section balance, and then satisfy
requested sections. Historical agreement is a comparison metric, not the sole
definition of a good decision.

### Mandatory feasibility checks

Before calling a plan valid, check:

- Verified major, class-standing and prerequisite restrictions, including recorded
  approved exceptions. A submitted petition alone is not an approved exception.
- No unresolved timetable clashes across any required lecture/lab/recitation.
- The department's extra-seat budget **per course**, consumed across its sections.
- Every physical/shared room resource, not just each section in isolation.
- Whole students and at most one final assignment per student/course request.
- Existing registrations, approved moves and permitted course/section changes.
- New-section authorization, room/time/staffing feasibility and opening budget.

Unknown evidence is unknown. Do not silently replace it with eligibility, a zero
budget, free room capacity or a fabricated timetable. Keep reconstruction-based
historical comparisons explicitly separate from verified request-time snapshots.

### Ordered objectives, not one arbitrary weighted score

Implement explicit, separately solved stages and lock each completed result:

1. **Course access:** maximize valid distinct student/course accommodations.
   Separately identify newly granted courses, retained registrations and successful
   section changes. A rejected section-change request does not mean the student
   lacks the course; transfers and duplicate submissions are not extra grants.
2. **Who receives access:** preserve the agreed, evidence-backed graduation and
   progression priorities when equally large plans serve different students.
   Do not infer undocumented departmental priority weights from year or major.
3. **Section balance:** optimize the complete course distributions while
   preserving the course-access and priority results above.
4. **Requested sections:** maximize valid requested-section assignments without
   degrading the achieved balance beyond an explicitly configured tolerance.
5. **Disruption and tie-breaking:** prefer fewer unnecessary moves, resource
   expansions and other changes; use learned scores to rank remaining feasible
   choices, then deterministic tie-breaking.

New sections must not be opened merely to make a balance score look better when
the same students can be served by existing sections under the approved policy.
Use a recorded authorization/necessity constraint, or an explicit minimum-opening
stage before balance. If new sections are advisory only, do not count them as
confirmed placements.

**Inspect the current engine:** its documented order is placements, recorded
priority, learned score/resource costs, balance, then stable order. Score before
balance does not implement the requested policy. Change the ordered objectives
and adapters explicitly; changing model class weights alone will not fix this.
Keep hard feasibility checks ahead of every objective. Preserve and report
solver timeouts, feasible incumbents, optimality gaps and completed objectives;
do not claim a lexicographic optimum if an earlier stage was not solved.

## 3. Define and report balance per course

Freeze the offered sections and verified balancing capacities/targets before
comparing plans. Use the same starting enrollments, course budgets, timetable and
resource assumptions for the department and model. Do not omit a lightly filled
section from the model's report to improve its apparent balance.

For course `c`, section `s` and plan `p`:

```text
final_enrollment[c,s,p] = starting_enrollment[c,s]
                        + approved_new_placements[c,s,p]
                        + transfers_in[c,s,p] - transfers_out[c,s,p]

fill[c,s,p] = final_enrollment[c,s,p] / fixed_balancing_capacity[c,s]

balance_gap_pp[c,p] = 100 * (max_s(fill[c,s,p]) - min_s(fill[c,s,p]))
```

The denominator is a verified, department-approved usable limit/target, fixed
across compared plans. It is not a number the optimizer may inflate to improve
its score. Shared-room feasibility still needs separate joint constraints.

Lower gap is better. Example: fill rates 80%, 85%, 90% have a 10-percentage-point
gap; 60%, 85%, 100% have a 40-point gap. Also report a dispersion measure such as
mean absolute deviation: a fixed full section must not hide avoidable imbalance
among the other sections. State which balance objectives the solver actually
optimizes, and evaluate the requested gap even if an existing convex surrogate
is retained.

For a single-section course, mark comparative balance N/A rather than treating it
as an informative perfect score. Unknown/zero limits or invalid occupancy must
not become a numerical balance score. Report sections with no fixed meetings
according to their verified asynchronous/online mode, not as missing time by default.

Preserve each course's balance: do not hide one worsened course inside an improved
average. At fixed access/priority, requested-section optimization should satisfy:

```text
gap_after_preference[c] <= best_feasible_gap[c] + balance_tolerance_pp
```

Use the gap vector achieved by one jointly feasible balance-stage plan; do not
combine independently minimized per-course targets that cannot coexist because
students and resources couple the courses.

Start with strict zero tolerance for the experiment; treat any nonzero tolerance
as a department policy setting, not an automatically tuned shortcut. Separately
compare with the department's gap. If greater course access or documented need
makes that historical gap unattainable, show the trade-off for human judgment;
do not silently sacrifice access or claim no balance loss.

## 4. Keep the classifier and allocator distinct

The current tree predicts requested / alternative / new section / rejected. It
does not choose an exact alternative CRN or prove that all its recommendations
can coexist. Its aggregate confusion matrix cannot establish section balance.

Connect out-of-sample predictions to concrete feasible candidate assignments
through the canonical allocator. Specify and validate the scoring adapter; do
not invent per-section probabilities from a decision-type classifier. Compare
the full classifier-plus-allocator system with the department's full allocation.
Report classifier-only and final constrained outcomes separately, including
recommendations overridden by the allocator and the reason.

Build candidates from verified eligible options, not only the classifier's chosen
action. A predicted rejection or low preference score must not silently remove a
feasible existing-section placement before the course-access objective runs.
Explain how the learned new-section threshold affects advisory recommendations;
it must neither authorize a section nor conceal an approved feasible candidate
without an explicit department policy.

Do not replace the original historical labels with the model's answers. Human
adjudication is a separate, versioned target with its evidence and reviewers.

## 5. Parameter tuning and retraining

First reproduce the reviewed baseline with its recorded configuration. Suggested
bounded search candidates below are experiment settings, not claimed optimal values:

| Setting | Baseline | Development search |
|---|---|---|
| Tree maximum depth | Pick from 2, 3, 4, 5 | Compare candidates 2 through 6 |
| Minimum samples per leaf | 5 | 5, 10, 20 |
| Class weighting | none | none, mild, balanced |
| New-section recommendation threshold | 0.70 | 0.70 and 0.85; authorization always required |
| Balance tolerance | 0 percentage points | Keep 0 unless the department explicitly authorizes another value |
| Random seed | 0 | Tune with 0; check finalists with 7 and 42 |

- Use a bounded/coarse search and the tree-only quick mode for screening; avoid
  repeatedly fitting every expensive reference model for every combination.
- Use nested student-grouped development validation for parameter selection.
  Preprocessing/encoding learned from data must be fitted on each training split.
- Include forward whole-term validation as the deployment-oriented check; use
  course-grouped evaluation as a transfer diagnostic. Clearly label backward
  evaluation as diagnostic, not evidence of forward deployment performance.
- Select among **valid allocation plans** by the ordered objectives above, not
  simply by higher four-class accuracy, raw grant count or requested-section rate.
  Predicting grants for everyone is not a quality improvement if constraints fail.
- If full allocation evidence is unavailable, mark plan-level selection pending;
  do not assert that classifier-only tuning established a better balanced plan.
- Keep the forest and boosting references on the same features, splits and
  constraints. Run the full reference evaluation for the selected configuration.
- Keep flagged-label sensitivity checks. Do not silently discard rejection cases
  or convert unresolved outcomes into confirmed rejections to improve metrics.
- Keep every final-evaluation option consistent with development: weighting,
  grouping, flagged-label policy, features, thresholds and preprocessing.
- The already-inspected Fall 2026–27 term (`202710`) is retrospective only. Do not
  use `--final` during this search or tune on its results. A new blind test needs
  a genuinely untouched future cohort. Verify current term constants in code.

The reviewed baseline CLI, available on the PR #49 implementation, is:

```powershell
# Run from model/ in the integrated checkout, with the private inputs available.
# This is a baseline reproduction, not the entire new allocation evaluation.
python -m capsis_model trees --clean "data/clean" --resis "data/resis" --schedules "data/request_time" --department --depths "2,3,4,5" --min-leaf 5 --weighting none --group-by student --new-section-bar 0.7 --seed 0 --out "outputs/course_balance/baseline"
```

Check `--help` before running. Implement explicit configuration/CLI support for
new allocation objectives and balance tolerance; do not present proposed flags
as already available. A checkout without `trees` must first integrate the model
code. Preserve earlier run directories instead of overwriting evidence.

## 6. Required evaluation outputs

Produce these local/private artifacts; use hashes and aggregate summaries for Git:

1. `predictions.csv`: run, fold, term, pseudonymous student/request, historical
   action, predicted action, and relevant scores. Keep each request once within
   a named evaluation; do not add overlapping cross-fit/forward/backward folds.
2. `allocations.csv`: exact historical/model CRNs, requested/current CRN, final
   action, verified/conditional status, resource consumption and constraint checks.
   For a new section, include an approved concrete proposal or mark it advisory.
3. `sections.csv`: every comparable offered section, fixed limit/target, starting
   enrollment, additions/transfers and final enrollment under both plans.
4. `course_comparison.csv`: per-course access and balance, not only global accuracy.
5. `human_review_cases.csv`: request-time evidence references and the grant/reject
   disagreements first; then section/action disagreements. Keep source mapping
   separate if presenting blinded A/B cases, and include sampled agreement controls.
6. Aggregate `report.md`, `results.json` and a run manifest with the exact commit,
   configuration, package versions, seeds, fold definitions and input/output hashes.
   Capture input hashes before and after the run and flag changed inputs.

The per-course comparison must include:

```text
term, course, evaluated_requests,
historical_course_access_count, model_course_access_count,
historical_course_access_pct, model_course_access_pct,
newly_granted_count_by_plan, retained_course_count_by_plan,
historical_requested_section_pct, model_requested_section_pct,
historical_alternative_section_pct, model_alternative_section_pct,
historical_new_section_pct, model_new_section_pct,
historical_balance_gap_pp, model_balance_gap_pp, balance_change_pp,
section_fill_rates_by_plan, common_granted_cohort_size,
hard_violation_count_by_plan, unknown_evidence_count,
solver_status, completed_objectives, human_review_required
```

State every denominator. Report percentages over all eligible requests and,
separately, requested-section satisfaction within the same cohort accommodated
by both plans. Keep rejection, unresolved, conditional and advisory cases distinct.
Report which students gain or lose access under documented priorities, not just
the net count. Preserve original grant/reject labels and separately record actual
course access for students who already held the course.

For reference, the published cross-fit classifier results contain 930 labelled
requests: department grant labels 900 (96.8%), model grant predictions 912 (98.1%).
The 295 action-type disagreements comprise 16 proposed grants against historical
rejections, 4 proposed denials against historical grants, and 275 different positive
action types. These are **intentions**, not verified extra seats or balance gains.
Do not promote them to allocation-quality results without the new outputs.

## 7. Acceptance tests

- All seven original PR review regressions still pass.
- No future-term backfill or post-decision features enter fitting/prediction.
- Shared resources, all mandatory meetings and integer seats are respected;
  incomplete constraints remain unknown.
- Two feasible plans serve the same requests: raising requested-section scores
  cannot make the selected course distribution less balanced at zero tolerance.
- A higher requested-section score cannot sacrifice valid course access.
- Unequal section sizes are compared using the same fixed targets/limits.
- Pre-existing enrollment, transfers and section changes do not inflate grants.
- One unchanged full section cannot mask worsened dispersion in the other sections.
- Course budgets remain shared across sections; cross-listed/shared rooms are not
  double-counted. Advisories are never counted as confirmed offers.
- Solver timeout and infeasibility are exposed rather than labelled optimal.
- Per-course percentages and totals reconcile with request-level allocations.
- No aggregate-only input is reported as a verified section-balance comparison.

## 8. Final handoff

Return the selected parameter configuration, objective order, before/after
per-course tables, class-level metrics, constraint audit, solver diagnostics,
and a list of cases needing human judgment. Explain any course-access/balance
trade-offs. Separate independently measured results from unknown or inferred data.

Keep the system experimental and require department review for real decisions.
Open a reviewable PR; do not merge, deploy or modify the live semester as part of
this task. Do not commit private inputs, student identifiers, request-level
predictions or human-review records.

# One-semester staff evidence review

This is preparation for the next step recommended on PR 57. It fits no model,
changes no historical label and certifies no allocation. Completed staff review
and exact-CRN comparison remain pending evidence.

## Current scope

The first packet uses development term **202620 (Spring 2025-26)**, selected as the
latest development semester rather than for favorable performance. It keeps all
253 requests in the frozen labelled form cohort, from 186 students and 39 courses.
The original semester contains 360 requests. The other 107 are listed separately
for reconciliation; absence from classifier evaluation must not become rejection
or silent exclusion from a future full-semester allocation comparison.

The 253 requests include 18 of the previously prioritized 27 tree grant/reject
disagreements. The forest adds three distinct cases, giving a union of 21.
The first-pass batch contains those 21 cases plus 20 seeded agreement controls
where both models match the historical action. Each available agreement action
is represented before random fill. Another 84 cases have a different positive
action or another non-binary disagreement. The 128 remaining joint agreements
stay in the full cohort. Thus 41 + 84 + 128 = 253; the case-review sample is 125.

This deliberately enriched sample must not be used to estimate population
accuracy or an adjudicated error rate. No reviewed outcome is inferred from
agreement, disagreement or an observed final registration.

## Run from model/

```powershell
python scripts/prepare_staff_review.py --clean data/clean --schedules data/request_time --resis data/resis --evidence outputs/request_evidence/AUDIT --predictions outputs/improvement/STUDY/nested_seed0 --out outputs/staff_audit/NEW_PACKET --term 202620 --controls 20 --seed 0
```

Use the same private sources as the completed evidence audit and classifier
study. Checksums, request identities, historical outcomes and the full frozen
cohort must agree. Existing output directories cannot be overwritten. All
request-level outputs are private and ignored by Git. Public summaries contain
only aggregate counts and hashes.

## Workbook sequence

1. **Start_here:** read the scope and limitations. Do not interpret prefilled
   observations as verified request-time facts.
2. **First_pass:** review the 41 mixed cases before viewing model/historical
   actions in Full_comparison. Record the verified request kind, independent
   recommendation, staff reason and evidence reference. Choose
   `needs_more_evidence` when the facts cannot support a judgment. Main fields
   are visible; additional evidence fields can be unhidden. This reduces
   anchoring but is not a certified blinded study: staff may recognize cases.
3. **Source_mapping:** locate the original request and decision rows using the
   retained pseudonymous source keys. Obtain original case notes rather than
   infer staff rationale from a structured action label.
4. **Follow_up:** examine the remaining 84 action disagreements with the same
   evidence requirements.
5. **Full_comparison:** compare the historical action and retrospective crossfit
   intentions after the independent assessment. Separate forward intentions
   and rules are included so the two evaluation settings are not conflated.
   A classifier action does not supply an exact alternative CRN.
6. **Candidate_evidence / Section_review:** confirm each candidate and the complete
   offered inventory. Reconcile capacity conflicts and document all mandatory
   meetings, shared room resources, starting enrollments, fixed targets, course
   budgets and concrete authorized openings. Submitted petitions are not
   approved exceptions. Historical extra seats are not new authorizations.
7. **Outside_cohort:** reconcile the 107 original requests outside the classifier
   cohort before claiming a full-semester comparison.
8. **Course_comparison:** fill this only after both complete exact-CRN plans use
   identical, verified request-time inputs. Blank access, balance and violation
   fields mean unknown, not zero. Preserve the full scope and every offered
   section used by the comparison.

## Minimum facts for each case

- The prediction cutoff and evidence that each input was available by that cutoff.
- Whether the request seeks new course access, retention or a section change.
- Existing holdings and dated registration, ADD/DROP and move history.
- Applicable eligibility rules, approved exceptions and documented priorities.
- Complete student and section meetings, including lecture/lab/recitation and
  verified asynchronous delivery where applicable.
- Fixed approved usable capacities, starting enrollments, shared resources and
  authorized extra-seat budgets per course.
- A concrete authorized room/time/staffing proposal for a new section.
- The department's recorded reason, supporting source and reviewer/date.

Preserve the recorded historical label. Any human-adjudicated interpretation is
a separate versioned record with evidence, reviewer and date. Do not train on
the review answers or change model parameters during this evidence review.

## What the existing files establish

All 253 cases have partial reconstructions from final schedules; none thereby
establish a complete request-time snapshot. The term's observed inventory has
185 section rows, including 17 public-limit conflicts. There are 1,088 candidate
observations for the evaluated cohort. These are observations to reconcile, not
certified feasible choices. There are 117 flagged historical labels in the cohort.

The tool leaves staff reasons, actual course-access effects, exact model CRNs and
allocation-quality metrics unresolved. The output status is
`prepared_not_staff_adjudicated`.

## Gate before the allocation experiment

Proceed only when the participating requests, eligibility, existing holdings,
offered sections, mandatory meetings, capacities, resources, priorities and
authorizations have auditable request-time evidence. Otherwise report missing
facts explicitly and keep affected cases pending.

Use earlier-term, out-of-sample scores for chronological replay; retrospective
crossfit triage is not evidence of a deployable policy. The action classifier
must not invent per-CRN probabilities or prune feasible course access. Use one
canonical allocator, access/priority locks, a jointly feasible per-course balance
vector at zero tolerance, requested-section preference and then tie-breaking.

Compare department and model plans using identical resources, distinguish newly
granted courses from retained registrations/transfers, and report per-course gap,
dispersion, requested/alternative assignments, violations, unknowns, solver status
and completed objectives. The inspected 202710 semester remains excluded from
model development and staff-packet selection.

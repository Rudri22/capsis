# Feature 36: one-semester department labeling pilot

Follows Rudy's recommendation on PR 59, comment 7059245015. This prepares a
review; it does not invent graduation facts or replace the original targets.

## Fixed scope before sampling

- Development term 202610, Fall 2025-26. Its original request files and matching
  2025-26 catalogue reference are available; individual cohort applicability is
  still unverified. Do not use 202710 or live 202720.
- Start from the saved hash-checked 930-request / 470-student 35-input export.
  Only the chosen term enters the pilot. Original values and targets remain untouched.
- Three reference groups: compulsory, elective/restricted-lab choice, unclassified.
  Catalogue absence is unknown, not proof that the course is optional or required.
- Four historical action strata: requested section, another section, new section,
  rejected. Select two requests per group x action: up to 24 cases. Report
  shortages instead of replacing absent groups or inventing cases.
- Seed 49036, fixed before the real-data run. Do not resample after seeing labels.
  The sample is deliberately balanced and exploratory, not representative accuracy data.

## Prepare the packet in VS Code

Karen runs this from the repository root after synthetic checks pass:

```powershell
& "C:\Users\user\anaconda3\envs\capsis-gnn\python.exe" "model\input_review\prepare_graduation_pilot.py" prepare
```

Default output: model/input_review/outputs/04_graduation_need_staff_pilot.
Existing output directories are never overwritten. Actual selected counts are
unknown until Karen runs the command. The assistant has not sampled real cases.

The output contains:

| Location | Who should see it |
|---|---|
| staff/INSTRUCTIONS.md | Both independent reviewers |
| staff/reviewer_A.csv | Reviewer A only |
| staff/reviewer_B.csv | Reviewer B only |
| coordinator_only/private_key.csv | Coordinator only; contains historical decisions and request/student keys |
| coordinator_only/strata.csv | Coordinator only; sampling coverage and shortfalls |
| coordinator_only/cutoff_template.csv | Coordinator/archivist to establish genuine request/batch cutoffs |
| coordinator_only/manifest.json | Coordinator only; source/output hashes and protocol |

Do not give staff the entire folder. Case IDs do not encode action or category.
Staff files use an explicit context allowlist, excluding the decision, model
predictions, existing model features, outcome uncertainty flags and free-text
resolution annotations. Major/year and catalogue classification are recorded
context, not newly authenticated pre-cutoff facts.

## Obtain the evidence before known labels

The coordinator uses the existing approved identity map to retrieve the right
student's archived facts for each opaque case ID. Attach masked pre-cutoff degree
plan, remaining credits/requirements, planned graduation timing and feasible
alternative information. Do not reconstruct raw identities or copy later
enrollment/decision notes into the packet.

Establish the actual historical request/batch freeze using department archive
references, timezone-aware timestamps and an identified verifier. A later export
date or today's recollection is insufficient. Do not invent missing cutoff dates.
Review and freeze that separate cutoff CSV and record its SHA-256 BEFORE staff
labeling. Then rebuild the packet to a new directory with the same term/seed:

```powershell
& "C:\Users\user\anaconda3\envs\capsis-gnn\python.exe" "model\input_review\prepare_graduation_pilot.py" prepare --cutoffs VERIFIED_CUTOFF_CSV --cutoffs-sha256 PREVIOUSLY_RECORDED_SHA256 --out NEW_PACKET_DIRECTORY
```

The same source and seed preserve the sample/case mapping. Staff see only each
case's bound cutoff time/reference. A no-cutoff packet prepares evidence gathering;
it cannot support accepted 1/0 answers. Missing facts/cutoffs remain unknown.

## Independent staff work and comparison

Use two different reviewers who have not seen the case outcomes. The sampling
coordinator has seen outcomes and must not act as a blind reviewer. Each reviewer
uses their own file without seeing the other's answers. Record identity, actual
review time, exposure status and source references; keep pending cases distinct
from reviewed unknowns. Source availability must precede the historical cutoff,
even though manual review happens now.

1 means missing the course this term would delay graduation after considering
feasible alternatives. 0 needs explicit evidence the student could graduate on
time without it. An optional E4 personal focus-area preference is separate.

Both known values require a recorded planned graduation term using the department's
six-digit ordered term code (for example 202620), graduation_timeline_reference,
degree_plan_applies_to_requested_term = yes and degree_plan_reference. The planned
graduation term must not precede the request term. Also describe the remaining
requirement, record its source in remaining_requirement_reference and give
remaining_requirement_status as outstanding, satisfied or not_applicable.

| Claimed value/basis | Structured supporting facts |
|---|---|
| 1 | Requirement outstanding; requested_course_satisfies_requirement = yes; feasible_alternative_available_in_time = no; alternative_details and alternative_reference establish the assessment. All graduation_without_course_* fields blank. |
| 0, feasible_alternative | Requirement outstanding; requested_course_satisfies_requirement = yes; alternative assessment = yes; identify and reference a substitute or approved later completion plan that finishes in time. |
| 0, requirement_already_met | Requirement status = satisfied; alternative assessment = not_applicable; cite the completed-requirement degree audit. |
| 0, not_needed_for_degree | Requirement status = not_applicable; requested_course_satisfies_requirement = no; alternative assessment = not_applicable; cite why the course is not needed for timely graduation. |

Every 0 also needs graduation_without_course_reason (one of the three basis codes
above), graduation_without_course_explanation and graduation_without_course_reference.
These are staff-recorded facts and references, not proof automatically authenticated
by the script. Missing or other bases need evidence review rather than a forced label.
Placeholder text such as unknown, pending, n/a or none is not a supporting
description or source reference. Existing packets lacking the new structured
fields must be regenerated to a new output directory; do not overwrite them.
The checks enforce structured consistency; they do not authenticate documents
or detect every possible contradiction in free-text notes.

Keep the blank forms. Lock completed copies and their hashes before discussing
disagreements or showing the historical outcome. Then the coordinator can run:

```powershell
& "C:\Users\user\anaconda3\envs\capsis-gnn\python.exe" "model\input_review\prepare_graduation_pilot.py" summarize --pilot PILOT_DIRECTORY --reviewer-a COMPLETED_A_CSV --reviewer-b COMPLETED_B_CSV --out NEW_COORDINATOR_SUMMARY_DIRECTORY
```

The summary checks unchanged case context, distinct recorded reviewers, completed
status, source timing and the independently sealed cutoffs for known labels. It
reports blind paired agreement including unknowns, agreement on known pairs and
pending/yes/no/reviewed-unknown coverage by term and outcome. Outcome-exposed
pairs do not count as blind agreement. An untouched blank template never counts
as 100% agreement. Blinding and staff identities still need human oversight.

Incomplete/contradictory known claims are excluded from both eligible agreement
including reviewed unknowns and known-pair agreement. For example, two 1 answers
that cite a timely substitute are not counted as known agreement. Coverage
retains claimed_yes/claimed_no separately from supported yes/no, and reports
incomplete_or_contradictory cases separately from reviewed unknowns and pending.
The coordinator queue preserves each raw answer and its support issue codes;
every affected case is flagged for adjudication or more evidence. It is never
silently converted into an agreed unknown or final training answer.

Consensus is NOT automatically a training label: adjudication fields stay blank.
Check evidence gaps, agreement, coverage and sampling selection with Rudy before
deciding whether a fixed 35-vs-36 comparison is supported. The existing 35-input
file, trained model, allocator, targets and live semester stay unchanged.

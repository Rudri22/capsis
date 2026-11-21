# Feature 36 proposal: course needed to graduate on time

For Rudy's review before labeling or retraining. This proposal follows Karen's
department-policy clarification of 21 November 2026.

Rudy subsequently verified the importer fixes and recommended a one-semester
staff pilot. Karen authorized preparing that workflow. See
[PILOT_PROTOCOL.md](PILOT_PROTOCOL.md) for fixed sampling, separate staff packets,
archived cutoff/evidence collection and descriptive agreement checks. This is
preparation code only; no real pilot cases or feature-36 values have been generated.

The pilot comparison additionally checks the declared graduation timeline,
remaining requirement and feasible alternatives before including a known claim
in agreement. Incomplete/contradictory claims keep their original values and
receive per-reviewer evidence-review flags; matching raw answers cannot establish
known agreement. See the protocol for required structured facts and supported No bases.

## Decision context and definition

First priority goes to students who need the requested course in the requested
term to graduate on time. An elective can satisfy this definition. E4 students
requesting electives supporting their own focus area should receive additional
preference, even if the elective is optional for graduation. That preference is
separate and must not outrank a student with a documented graduation timing need.

Proposed predictor: **course_needed_to_graduate_on_time**, on one request row.

| Value | Meaning |
|---|---|
| 1 | An archived department/degree record establishes that not obtaining this course in this requested term would delay the student's planned graduation. |
| 0 | An archived record explicitly establishes no such graduation timing need for this request. |
| Blank | Missing, ambiguous, unavailable at prediction time, or not independently established. |

An optional focus-area elective stays 0 only when its lack of graduation urgency
is established. It is not changed to 1 merely to grant an E4 preference. Unknown
does not become 0. E1/E2/E3 or graduate students can receive 1 when evidence
establishes actual graduation timing need; the new feature is not an E4 indicator.

Existing checklist equivalent: missing_course_delays_graduation. Requiredness for
a major and needing a course eventually do not by themselves establish this
term's urgency. The new name makes the timing requirement explicit.

## Cumulative data setup

The original 34 predictors and historical decision targets stay unchanged.
Feature 35 is graduating_this_academic_year, derived from Karen's reported
department rule: E4 = 1, E1/E2/E3 = 0, graduate/PhD/missing standing unknown.
Its generated local development export has 197 yes / 713 no / 20 unknown on
930 requests from 470 students. Those are requests, not numbers of graduates.
This annual rule is derived from class_level and adds no independent evidence;
its historical effective dates and individual outcomes are not certified.

training_setup.json declares the original 34 + annual field + proposed feature
36. The already-generated 35-input file is preserved. The separate manual
prepare_graduation_need.py command appends feature 36 to a new review export,
keeps all existing inputs/metadata/targets, and writes an evidence template.
Without supplied accepted records, all 930 new values remain blank. A declared
36-input schema is not 36 fully labeled or usable predictors.

The CSV boundary reads all original cells, evidence identities and cutoff
identities as text before pandas inference. It writes the original decoded CSV
rows in their original order, appends only the new value, and rechecks every
original cell against the emitted CSV using the standard CSV parser. Leading
zeros, NA-like strings, blanks, scientific numeric spelling and embedded quoted
newlines are preserved. CSV quoting and line-ending bytes may differ; original
field text must not. A dataframe equality check after inference is insufficient.

## Source and leakage boundaries

Reuse the existing checklist validator for identity-matched development requests,
archived allowed source kinds, source/cutoff/verifier references, binary values,
explicit timezones, source <= available <= prediction cutoff, duplicate rejection
and protected-term exclusion. A candidate also needs a separate independently
reviewed and frozen request-cutoff CSV, pinned by its previously recorded SHA-256.
The cutoff binds request_id, term_code, student and course to a cutoff instant,
cutoff_reference and cutoff_verified_by. Request cutoffs are not taken from the
evidence rows, the training target, today's clock or an invented semester date.

The evidence cutoff instant and reference must match that independent binding;
conflicts are rejected. Requests without an established binding stay unknown,
even when an evidence row is internally consistent. Duplicate or foreign cutoff
identities, missing references/verifiers/timezones, hash drift and cutoff years
outside the academic-year label or its preceding year are rejected. That broad
year bound is only a sanity check, not an authoritative request/form-close date.
Separate file paths and a pinned hash do not authenticate an archive; department
review must establish provenance and the cutoff before evidence ingestion.

Do not derive this feature from department decisions/reasons, assigned sections,
final enrollment, actual eventual graduation, E4 standing, catalogue requiredness
or major-wide focus-area membership. Student claims remain separate from accepted
department evidence. A label entered today needs a traceable archived basis that
was available at the historical cutoff; today's recollection is insufficient.

The 2025-26 catalogue is a classification reference, not proof of each student's
entry-cohort requirements or remaining credits. Older-term applicability remains
unverified. No raw student rows or private notes are included in this PR.

## Learning versus enforcing the policy

A supported input can let a classifier learn department decision patterns; it
does not guarantee use in a split, improve accuracy by itself, or enforce strict
priority. No model is trained by either preparation command. All-unknown or
constant extra fields must be excluded inside each training fold before a
separately reviewed development comparison. The new exporter is not wired into
the existing trainer automatically, and no trained model is promoted.

Each export also reports evidence selection/coverage by development term and by
term x historical department outcome: total requests, submitted values, accepted
values, yes/no/unknown and submission/coverage rates. These diagnostic outcomes
are joined only after feature values have been fixed; they never determine which
facts are accepted. Review differing coverage before comparing models. Feature
35 remains a recoding of class_level, not an independent graduation observation.

Strict graduation-first allocation requires a separate allocator decision about
its ordering relative to total access, ties, feasibility and authorized resources.
This proposal does not change the legacy website default, shared allocator,
objectives, permissions, budgets or live semester data.

The existing rule_focus_area means a course appears in some focus-area list for
the major. It does not identify the student's own focus area. A future personal
match feature needs that recorded area and a supported course-area mapping; it
is not silently added as feature 37 here.

## Review requested from Rudy

1. Agree or revise the binary graduation timing definition and its separation
   from the optional E4 focus-area preference.
2. Confirm what department evidence can establish yes and no, the relevant
   prediction cutoff, and which historical terms the annual E4 rule covers.
3. Decide whether guaranteed graduation-first behavior belongs in an explicit
   allocator priority hierarchy in addition to an evidence-based classifier input.
4. Confirm the evidence/coverage milestone required before a fixed 35-vs-36
   development comparison. No test/holdout run or accuracy gain is claimed.

## Manual checks and preparation

Karen runs local commands in VS Code from the repository root:

```powershell
$env:PYTHONPATH = "model;web;pipeline"
& "C:\Users\user\anaconda3\envs\capsis-gnn\python.exe" -m pytest "model\tests\test_graduation_need.py" -q
& "C:\Users\user\anaconda3\envs\capsis-gnn\python.exe" -m ruff check "model\capsis_model\graduation_need.py" "model\input_review\apply_graduation_year_assumption.py" "model\input_review\prepare_graduation_need.py" "model\tests\test_graduation_need.py"
```

The original 35-input command is preserved for a fresh output directory:

```powershell
& "C:\Users\user\anaconda3\envs\capsis-gnn\python.exe" "model\input_review\apply_graduation_year_assumption.py"
```

It uses the completed frozen development study at
model/outputs/checklist_retraining/20261120_frozen_main_tree and writes
model/input_review/outputs/02_graduation_year_with_baseline. Existing outputs are
never overwritten; use the already-generated output when present.

After definition review, prepare the proposed 36-input file and evidence template:

```powershell
& "C:\Users\user\anaconda3\envs\capsis-gnn\python.exe" "model\input_review\prepare_graduation_need.py"
```

This reads the hash-checked 35-input export and writes a separate ignored
outputs/03_graduation_need_proposal folder. Without evidence, this is a review
template with unknown new values, not completed training data. Fill
graduation_need_evidence_template.csv only from genuine archived sources.

For any accepted values, first establish the per-request historical cutoffs in
independent_cutoff_template.csv using independently verified archival references.
Keep this review separate from graduation-need evidence. Freeze and record the
approved cutoff file's SHA-256 before ingestion; no real cutoff dates are
provided or manufactured by this PR. Then run a supported revision with:

```powershell
& "C:\Users\user\anaconda3\envs\capsis-gnn\python.exe" "model\input_review\prepare_graduation_need.py" --evidence PRIVATE_EVIDENCE_CSV --cutoffs INDEPENDENT_FROZEN_CUTOFF_CSV --cutoffs-sha256 PREVIOUSLY_RECORDED_SHA256 --out NEW_OUTPUT_DIRECTORY
```

The cutoff CSV must be a separate artifact from the evidence CSV. A no-cutoff
run can create a review template, but cannot accept any historical feature value.
The template does not invent dates. Coverage exports are coverage_by_term.csv
and coverage_by_term_and_outcome.csv, with the same aggregate data in the receipt.
No raw forms, protected final term or live semester is scanned. Neither command
fits or scores a model. Private outputs and evidence stay under outputs/ or data/.

Synthetic tests cover optional electives with/without graduation urgency,
independence from outcomes and standing, metadata/time/source violations,
unknown preservation, source drift and preservation of the original 35 values.
Review regressions also cover numeric-looking CSV identities such as 0000,
numeric spelling/blank/quoted text, a self-supplied January 2030 cutoff, absent
independent cutoffs, conflicting bindings and pin mismatches, and coverage by
term/outcome. No real historical evidence or cutoff artifact has been ingested.
Local tests and real-data preparation were not run by the assistant for this
proposal. Check GitHub CI for execution results.

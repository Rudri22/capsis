# CAP-SIS coordinated workflow

> Historical workflow/design record. For the reviewed course-request interface,
> use [current workflow](current-workflow.txt) and [selected model release](model-release-pr70.md).
> Budgets, Solutions, offer links and Tracking below describe legacy routes.

Implements the workflow in the user-approved **CAP-SIS Design Specification** (five pages), alongside the existing model and legacy reporting/review routes. The primary navigation is now Dashboard, Capacity Requests, Solutions and Registration Tracking. The maroon university banner, account/notification drawers and semester picker share the login identity.

## Walkthrough

1. Log in and select a semester. Dashboard shows Total Requests and Unique Students throughout the workflow. Outcome cards appear only after a plan exists. Semester settings live in the account drawer and Dashboard.
2. Load requests and section data using the existing validated import flow. Baseline enrollment is the student's current sections. Add every lecture, lab and tutorial meeting through the Meetings admin screen; child meetings replace the legacy single time slot, so enter the complete set.
3. In Semester settings, record dates and supporting notes. Dashboard checks section capacities, room capacities, meeting times and existing enrollment against the limits. Enrollment source information is informational, not a coordinator certification. Close forms from Dashboard. The open/close dates are recorded metadata; the explicit forms control governs generation, not a scheduled university form integration.
4. Generate Solutions. A SciPy/HiGHS mixed-integer solver produces **one coordinated plan**. It maximizes accommodated requests, then uses recorded priority, requested-section preference and submission order as tie-break preferences. It enforces shared departmental reserve budgets and physical room limits and conflicts across all meetings and all requests by a student. It never counts a proposed drop as a newly available seat.
5. Start in Capacity Requests with the courses that have capacity requests. Open a course to see its department reserve, section rooms and filtered requests. Outcome tabs and additional filters are under Filter requests. Click a request row or Review to open a right drawer; search, filters and table position remain available. Previous/Next follow the active filters. Full student profile shows all requests and the current/proposed timetable. Conditional drops are previews only.
6. Record verified eligibility (including a negative result), priority evidence and any authorized graduation-safe conditional drop. Modifications preserve the original proposal, reopen coordinated review, invalidate old offers and flag previous verification for review. Revalidation checks the whole plan before individual or bulk approval. Approvals do not change official enrollment.
7. Link university-verified student accounts and their email addresses through Student Access admin. Prepare offers, review personalized recipients/messages, then explicitly confirm sending. Celery performs delivery. Failed deliveries remain visible for explicit retry. Reminders also require a reviewed batch; uploads never trigger email. Sending stays disabled until configured.
8. Students follow a signed, expiring offer link and authenticate as the exact linked account. The link is bound to the active plan/item revision and current recipient. Accept/Decline records consent only; Cannot Accommodate is an informational notice. Revised, withdrawn, unsent, expired, forwarded and stale-source links cannot authorize changes.
9. Upload enrollment CSV/XLSX in Registration Tracking. Columns are exactly `student,crn`, using CAP-SIS pseudonyms and semester CRNs. A blank CRN explicitly represents no courses. Select complete semester snapshot only when all students/courses are covered; otherwise use partial/delta.
10. Validate and preview before confirmation. Original files are private; the batch retains uploader, timestamp, digest, normalized snapshot, plan/version/revisions, coverage, counts and warnings. Confirmation rejects a changed plan. Repeated files warn; confirmation is idempotent. Verified results and contradictions retain comparison history. Partial absence cannot undo a resolution or prove a conditional drop. Alternative/Conditional registration needs recorded consent. Export CSV/Excel from Solutions or Tracking with proposal, coordinator, email, reply and registration states kept separate.

## Local demonstration and checks

`python manage.py seed_workflow_demo` creates a separate synthetic semester with three students and all four outcomes. It refuses to overwrite an existing demo. Student accounts have unusable passwords; they are placeholders for verified identity linkage, not production student logins. The existing `seed_demo` data and model test split are untouched.

Run from `web/`:

```powershell
python manage.py migrate
python manage.py check
python manage.py makemigrations --check --dry-run
python -m pytest
ruff check .
```

`tests/test_workflow.py` exercises joint capacity/priority and timetable allocation, eligibility and conditional drops, immutable proposals and revision invalidation, permission/term boundaries, authenticated consent, expiration and tampering, mail failure/retry, explicit queue confirmation, CSV/XLSX validation, preview/confirmation/version guards, historical comparisons, partial evidence, contradictions and exports. Existing tests cover legacy compatibility and the semester-first login flow. The synthetic browser demonstration also checks draft review and enrollment preview/confirmation.

## Deployment and remaining external inputs

- Install updated web requirements (SciPy 1.15.2) and apply workflow migrations. New model permissions are granted by the existing role setup after workflow migrations. Keep migrations/history and student mappings backed up privately.
- Use PostgreSQL and the existing Celery/Redis worker in deployment. SQLite development does not provide PostgreSQL row-lock guarantees. CI runs migrations/tests against PostgreSQL.
- `WORKFLOW_EMAIL_ENABLED=False` is the default. Set the approved SMTP host/port/TLS, private credentials, verified sender and reachable HTTPS host before enabling. The signed links use the request's allowed host. The email backend's accepted status is not an inbox-delivery receipt. Sending is best effort: a process crash between SMTP acceptance and database commit can leave uncertain status; reconcile with provider logs before retrying. No unattended automatic retry/reminders are enabled.
- `CAPSIS_PRIVATE_STORAGE` defaults to `~/.capsis/private-uploads`, outside the checkout. Docker web uses its private media volume. Do not expose it through nginx or a public MEDIA_URL. Downloads require the upload-data permission. Enrollment files contain pseudonyms, not an authorized raw-ID mapping.
- Department eligibility, graduation, staffing and fairness rules need verified evidence; no undocumented university policy is guessed. Section data checks validate the specific loaded capacities/times; they do not certify every university rule. Section/room capacities and meeting times come from loaded data. Recorded request-level evidence supports academic review; it is not automatic integration with AUB academic systems.
- Verified university identity/SSO mapping, approved student email/registration formats and actual deadlines remain deployment inputs. The implementation does not create an official registration, drop a course, reserve a seat or send a real student message during local testing.
- The new coordinated workflow uses explicit reviewed constraints. Existing model/GNN work is preserved; richer trained GNN explanations/reporting remain later model integration, not a claim about this solver's predictions.

## Fixing section data

Dashboard's **Review section data** opens the selected semester's actionable section checks.
Download the populated Excel or CSV correction template, correct missing capacities/days/times,
and upload for validation and preview. Confirmation updates only matching existing CRNs whose
course/section identifiers are unchanged. Invalid files save nothing; a changed source invalidates
the preview. New sections continue to use the existing add-only import. Separate child meetings
are preserved and managed through Meetings admin. Corrections retain before/after audit records.

Each section also has a **No additional students** restriction with a required department reason.
The coordinated solver excludes new placements into closed sections, and revalidation blocks
manual placements that violate the restriction. Restrictions survive correction-file uploads.
After source changes use **Regenerate plan** in Solutions; previous offers become invalid immediately
through their source fingerprint and are withdrawn when the new plan is generated.

Legacy semester enrollment/resource-confirmation flags remain in stored historical data but are no
longer checklist items or approval/link gates. They cannot substitute for the actual data checks.


### Course budgets and sourced room headroom

Each course has an explicit `CourseSeatBudget` for **new additional placements in the current
allocation round**, shared across all its sections. The department enters this number on the course
page. A starting budget can be initialized by summing positive historical extra seats given across that course’s matched sections. It is marked as historical and remains editable; it is not a room ceiling or a new confirmed authorization. A missing budget
blocks generation; zero is a valid budget. Approvals consume both this budget and physical headroom.
Budgets cannot be reduced below approved commitments. Changing them invalidates previous plans.

`SeatHeadroom` stores the supplied Resis/department room report as a dated source snapshot, separate
from synthetic student identities and original core section records. The importer parses only the
embedded JSON, never executes HTML/JavaScript, and matches on semester name, CRN and course-section
label. Unmatched rows remain stored without creating fictional sections, requests, or timetables.

Import with `python manage.py import_headroom "path/to/EECE Seat Headroom.html"` for a preview;
add `--apply` to save. Add `--seed-budgets` to initialize missing budgets from positive historical extras without overwriting existing department settings. The current report contains 220 rows across four semesters; 58 match the
existing Fall 2025–2026 semester. Other semesters are retained as reference snapshots.

For EECE 310-1 in Fall 2025–2026: public limit 40, enrolled 44, room 60, extra already given 4,
room headroom 16. EECE 310-4 has three extra seats already given, so the editable course starting budget is 4 + 3 = 7. New approved placements reduce that headroom and the course's current-round budget.
When enrollment is below the public limit, regular-registration vacancies do not inflate reserve seats.
Reported shared occupancy can further reduce headroom below room capacity minus section enrollment.

The HTML does not identify exact shared meeting groups. Until those groups are supplied/verified,
all reported shared rows in the same room use one conservative common pool, capped at the smallest
reported headroom. This can underallocate across different meeting times, but does not count the same
shared room space repeatedly. Unknown, uncertain (`?`), split-lab warnings and overfull room limits
never create allocatable seats. Sections absent from a sourced semester report are unverified.
Neither the report's aggregate request counts nor enrollment totals create individual student records.

Both generation and coordinated approval enforce course, section and shared-room budgets. Source
snapshots and budgets participate in the input fingerprint. Existing plans require regeneration.
The historical `SectionRestriction.additional_seats` field remains unused.

Dashboard generation is enabled only when all data checklist checks pass and request forms are closed. The server enforces both conditions even for a direct POST. Issues are shown inside the checklist; the duplicate Dashboard attention banner is removed.

## Course-first capacity requests

The default Capacity Requests page groups capacity requests by course for the selected semester.
It shows course request/section counts before showing student rows. Search uses course code/title; the visible landing page focuses on capacity requests without a request-type filter. Courses sort by recorded level, then code; a true curriculum-year mapping is not stored. Existing all-types URLs remain compatible. Selecting a course scopes every request table,
filter, outcome tab, pagination and drawer neighbor to that course and semester.

The course page shows **Course budget remaining** and **Seats you can assign now**. Sections show
public registration limit, current enrollment, historical extra seats given, physical room capacity,
and remaining headroom. Unknown sections are excluded. Section settings retain room names and closure
controls; course budgets use a separate validated, audited, term-locked action. Approvals refresh the
summary and request table while retaining the course and filters.


## Full Resis inventory bundle

`python manage.py import_resis_inventory "path/to/Resis stuff"` validates the five CSV tables
without writing. `--apply` imports the bundle atomically. The local import on 30 October 2026
covered 804 source sections in four semesters, 1,034 source meeting rows and 167 exact sharing groups.
640 sections were added, 17 existing section course labels were corrected, and obsolete Fall CRNs
11432 and 13294 were retained for history but closed to allocations. No student identities, requests,
offers or official enrollments are synthesized from aggregate counts.

The importer preserves CRN-based section identities, replaces the current timetable from source,
and keeps original files unchanged. It creates missing terms and canonical courses. Request course
labels remain historical; the coordinated workflow allows their verified cross-listed family as
candidate sections. Related courses share one editable budget; manually edited budgets survive
reimport. Historical starting budgets are refreshed from the complete positive-extra-seat totals.
If pre-existing manual family settings conflict, the lowest is the effective safe budget until edited.

Every lecture/lab/recitation contributes its own physical resource limit. Exact sharing group IDs
combine allocations only for sections actually using that resource, instead of merging every class
in the same room. Both the solver and approval enforce all resource limits and the family budget.
The course summary solves the same resource packing problem to avoid inflated assignable totals.
Room headroom and usable extra reserve are displayed separately: public registration vacancies
cannot inflate the departmental reserve. No-room research/project sections receive zero allocatable
seats; uncertain room capacities and overfull resources cannot create new seats.

All imported resources and shared budget keys are fingerprinted, so older proposals and offers
require regeneration. The local database backup is kept privately under `.local/`.


## Imported semester request and decision history

`python manage.py import_semester_history "path/to/CAP-SIS Clean Data/clean"` previews the
pseudonymous requests, decisions, final enrollments, enrollment meetings and overrides. `--apply`
loads them in one transaction, with an optional `--actor` username for provenance. The import checks
request/decision identity and recognized evidence/outcome values before writing. It never reads the
identity vault, raw student identifiers, model predictions or training/evaluation outputs.

Historical batches are versioned per semester and source digest. Reimporting an identical source
reuses the batch. A changed source creates a new active version and preserves older records. Class,
major, requested/as-submitted CRNs, source request ID, submitted time, structured decision evidence,
confidence, final registration observations and overrides remain scoped to their semester. Naive AUB
request timestamps are interpreted and displayed in Asia/Beirut; missing timestamps remain missing.

The imported data includes 1,418 request/outcome pairs, 5,070 final course enrollment rows and 10,035
override rows: 276 requests in 202520, 542 in 202610, 360 in 202620 and 240 in 202710. It does not create
new live `core.Request`, `Student`, approval or email records, or treat final enrollment as a pre-request
timetable. Previous local simulation plans/offers in those semesters are retired. Source CSV files and
model splits are unchanged; this is a historical display import, not training or evaluation.

For semesters with imported history, Dashboard shows the real source request/student totals and
coverage. Capacity Requests retains the course-first layout and section inventory with historical
request rows. Solutions shows past outcomes with evidence source/confidence. Registration Tracking
compares the recorded placement with the final course schedule. Read-only detail drawers show the
student’s other requests, final schedule and course overrides. The historical view has no new approval
or email controls; direct generation is blocked for these imported archives. The live workflow remains
available for semesters without imported history.

A staff rejection, a schedule-derived non-placement, an issued override, an observed registration,
and an unresolved outcome are distinct observations. `not_placed` is displayed as “Not found in final
course schedule”, never as a staff rejection. Staff/schedule contradictions remain visible. Unknown
placement sections, missing dates, form dates/deadlines, email delivery and student consent are not
invented from enrollment data. Existing historical generation is not used as evidence of a new decision.


### Duplicate handling

Normal historical views exclude source-marked duplicate requests from all counts, filters, course
lists and other-request panels. The seven source-marked duplicate records (five in 202520 and two
in 202620) remain in the source/import audit. The four semesters display 1,411 non-duplicate requests:
271 in 202520, 542 in 202610, 358 in 202620 and 240 in 202710. Import validation and a database
constraint permit only one non-duplicate request per student/course in each batch. Repeated imports
still reuse the same source version. The duplicate audit found no repeated enrollment identities,
exact override records or cross-listed-family request identities in the active imported data.


## Department semester setup and hosted requests

From the semester selector, **Create semester** opens a draft with its student
form closed. Choose blank, a saved department preset, or an earlier semester.
Reuse copies room details, course extra-seat budgets (including shared budget
groups), and form wording only. CRNs, section schedules, student links, requests,
decisions and dates are never copied. Historical room limits require confirmation.

The setup page has four expandable steps: student form settings; rooms, sections
and budgets; student access and current schedules; reusable defaults. Room limits
and existing course budgets can be edited directly. All six CSV templates are
available in context and include current values where available. Missing budget
values stay blank until the department supplies a number; zero is an explicit
allowance. A shared budget group represents one allowance, not one per course.
Saving an existing preset name updates that preset for future semesters; selecting
it as the usual setup preselects it on new-semester creation. Existing semesters
retain independent copies.

Imports accept UTF-8 CSV, at most 2 MB / 10,000 rows. The preview writes no domain
records. Confirmation revalidates the rows under the semester lock, checks the
preview token and input fingerprint, and expires after 15 minutes. Duplicate
identities and conflicting shared budgets are rejected. Reconfirming a consumed
preview cannot create duplicates. Imports and setup changes require a closed form
and no generated plan. Historical semesters cannot be edited with these endpoints.

Sections carry current aggregate enrollment separately from linked student
schedules. Each overlapping room/day/time segment is a shared resource. Its available
seats equal verified physical capacity minus combined enrollment across every
section using that segment, including unfilled published places. Every new
approval consumes one seat in each of its meeting resources. Historical course
budgets and expansion ceilings do not limit this balance. Unconfirmed or missing room data cannot
open intake or generate a solution.

Student access files link existing active non-staff accounts; they do not create
accounts, reset credentials, or configure university SSO. Existing verified
StudentAccess pseudonyms are preserved. New links receive stable account-derived
pseudonyms. Major and class are recorded per semester without changing previous
semester metadata. Staff must import current schedules; a blank CRN explicitly
confirms that the listed student has no current registrations. Schedule files
replace only listed students' current-term schedules, preserving other semesters.

A shared student form URL requires authentication and a roster link for that exact
semester. Students see only their own requests. Staff must explicitly open the
form after the setup checks pass; open/close times use Asia/Beirut and are enforced
on POST. One student/course/semester request is allowed, including repeat clicks.
Students may select any suitable section or one belonging to the chosen course.
Only enabled request types are accepted. Explanations are preserved for staff
review. Submissions create pending requests, never eligibility verification,
approvals, seat assignments, emails or registration records. After closure, the
existing coordinated generation, review, offer and registration workflows apply.


## Editable student form definitions

The semester selector includes a reusable **Student form template** editor.
Staff with `core.upload_data` can design the form before creating a semester,
save a named template, optionally make it the usual setup, then choose
**Create semester with this form**. Semester setup also links its independent
form editor and a staff-only preview. Saved templates copy wording, enabled
request types and question definitions; subsequent template edits do not modify
existing semesters.

New blank semesters and new form templates offer all four supported registration
errors: capacity, class restriction, prerequisite/test score, and major restriction.
The department can disable types for an individual form. Course and registration
error remain mandatory; optional section preference, petition and explanation
questions can be configured. The petition checkbox cannot be made mandatory,
which would otherwise force students to claim a petition exists.

Editors can add up to ten additional questions: short answer, paragraph, dropdown,
multiple-choice checkboxes or Yes/No. Server validation enforces required answers,
choice lists, bounded text, unique question identifiers and the question limit.
Question text and help are rendered as text. Submitted answers retain a snapshot
of the question wording for coordinator review, even if the form is later edited.
Custom answers never certify eligibility or approve a placement automatically.
Previewing unsaved edits writes no form settings or student requests, and the
standalone staff preview rejects submission POSTs. Published semester forms must
be closed before editing, and generated solutions retain the existing setup lock.

New semesters default to Google Forms intake. CAP-SIS keeps the editable form
definition; students use the actual Google responder URL, and Google retains the
originals independently. Existing hosted semesters remain available for legacy
use until staff select Google Forms. The hosted submission POST is disabled for
Google-mode semesters. See `docs/google-forms.md` for connection and sync setup.

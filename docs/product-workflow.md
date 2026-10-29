# CAP-SIS coordinated workflow

Implements the workflow in the user-approved **CAP-SIS Design Specification** (five pages), alongside the existing model and legacy reporting/review routes. The primary navigation is now Dashboard, Capacity Requests, Solutions and Registration Tracking. The maroon university banner, account/notification drawers and semester picker share the login identity.

## Walkthrough

1. Log in and select a semester. Dashboard shows Total Requests and Unique Students throughout the workflow. Outcome cards appear only after a plan exists. Semester settings live in the account drawer and Dashboard.
2. Load requests and section data using the existing validated import flow. Baseline enrollment is the student's current sections. Add every lecture, lab and tutorial meeting through the Meetings admin screen; child meetings replace the legacy single time slot, so enter the complete set.
3. In Semester settings, record dates and supporting notes. Dashboard checks section capacities, room capacities, meeting times and existing enrollment against the limits. Enrollment source information is informational, not a coordinator certification. Close forms from Dashboard. The open/close dates are recorded metadata; the explicit forms control governs generation, not a scheduled university form integration.
4. Generate Solutions. A SciPy/HiGHS mixed-integer solver produces **one coordinated plan**. It maximizes accommodated requests, then uses recorded priority, requested-section preference and submission order as tie-break preferences. It enforces shared section/room seat budgets and conflicts across all meetings and all requests by a student. It never counts a proposed drop as a newly available seat.
5. Start in Capacity Requests with the courses that have capacity requests. Open a course to see its assignable seats, room headroom, section allowances and filtered requests. Outcome tabs and additional filters are under Filter requests. Click a request row or Review to open a right drawer; search, filters and table position remain available. Previous/Next follow the active filters. Full student profile shows all requests and the current/proposed timetable. Conditional drops are previews only.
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


### Extra seats and remaining room places

In **Section data → Manage seats**, set **Extra seats authorized** for each section. This is the
additional allowance above the ordinary section capacity, bounded by physical room capacity.
The solver and approval checks use `min(section capacity + authorized extra seats, room capacity)`.
Existing enrolled students consume the base capacity first, then the extra allowance. Approved
placements consume remaining places; pending proposals do not decrement the displayed approved
balances but are jointly constrained by the solver. Rejected/withdrawn approvals release their
local commitments. Conditional drops never create speculative availability.

The section table, Solutions and request drawer show updated seat balances after approval.
The physical room capacity stays fixed; **Room places left** decreases. These balances describe
the approved CAP-SIS plan, not an official university seat reservation. Baseline students already
in a section are not counted twice as new placements. Source/budget changes require regenerating
and reviewing the plan again; delivery links for the prior source cannot be used.

Dashboard generation is enabled only when all data checklist checks pass and request forms are closed. The server enforces both conditions even for a direct POST. Issues are shown inside the checklist; the duplicate Dashboard attention banner is removed.

## Course-first capacity requests

The default Capacity Requests page groups capacity requests by course for the selected semester.
It shows course request/section counts before showing student rows. Search uses course code/title; the visible landing page focuses on capacity requests without a request-type filter. Courses sort by recorded level, then code; a true curriculum-year mapping is not stored. Existing all-types URLs remain compatible. Selecting a course scopes every request table,
filter, outcome tab, pagination and drawer neighbor to that course and semester.

The course page separates **Seats you can assign** (known existing capacity and authorized extras,
less approved commitments) from **Room to expand** (verified headroom beyond the currently authorized
limit). Unverified sections are excluded from these totals and flagged for correction. Each section
shows its recorded room names, room limit, remaining places and extra allowance. No inventory of
unrecorded university rooms is invented. The primary room name and allowance can be edited in the
course; edits use the existing term lock, approval/room-limit guards and audit history and return to
the same course. Capacity changes still require regenerating the plan.

Approving a request refreshes both the course seat/section summary and the request table, retaining
the active course and filters. Room headroom is per-section potential, not permission to expand seats
or an official reservation.

# CAP-SIS coordinated workflow

Implements the workflow in the user-approved **CAP-SIS Design Specification** (five pages), alongside the existing model and legacy reporting/review routes. The primary navigation is now Dashboard, Capacity Requests, Solutions and Registration Tracking. The maroon university banner, account/notification drawers and semester picker share the login identity.

## Walkthrough

1. Log in and select a semester. Dashboard shows Total Requests and Unique Students throughout the workflow. Outcome cards appear only after a plan exists. Semester settings live in the account drawer and Dashboard.
2. Load requests and section data using the existing validated import flow. Baseline enrollment is the student's current sections. Add every lecture, lab and tutorial meeting through the Meetings admin screen; child meetings replace the legacy single time slot, so enter the complete set.
3. In Semester settings, record dates and evidence confirming complete baseline enrollment and department review of room/teaching constraints. Close forms from Dashboard. The open/close dates are recorded metadata; the explicit forms control governs generation, not a scheduled university form integration.
4. Generate Solutions. A SciPy/HiGHS mixed-integer solver produces **one coordinated plan**. It maximizes accommodated requests, then uses recorded priority, requested-section preference and submission order as tie-break preferences. It enforces shared section/room seat budgets and conflicts across all meetings and all requests by a student. It never counts a proposed drop as a newly available seat.
5. Review the outcome tabs in Capacity Requests. Click a row or Review to open a right drawer; search, filters and table position remain available. Previous/Next follow the active filters. Full student profile shows all requests and the current/proposed timetable. Conditional drops are previews only.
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
- Department eligibility, graduation, staffing and fairness rules need verified evidence; no undocumented university policy is guessed. Section/room capacities and meeting times come from loaded data. Manual confirmations are review gates, not automatic integration with AUB academic systems.
- Verified university identity/SSO mapping, approved student email/registration formats and actual deadlines remain deployment inputs. The implementation does not create an official registration, drop a course, reserve a seat or send a real student message during local testing.
- The new coordinated workflow uses explicit reviewed constraints. Existing model/GNN work is preserved; richer trained GNN explanations/reporting remain later model integration, not a claim about this solver's predictions.

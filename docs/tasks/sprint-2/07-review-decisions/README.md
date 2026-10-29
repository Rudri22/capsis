# Task 7: Build the request review screen

**Category:** Request decisions and audit trail  
**Owner:** Jad  
**Status:** Done; [PR #30](https://github.com/Rudri22/capsis/pull/30) merged with passing CI. Approve/revise/reject, clash refusal, permissions and audit persistence rechecked on 29 October 2026.  
**Jira:** [SCRUM-24](https://gapsters.atlassian.net/browse/SCRUM-24)  
**Branch:** [`jad-sprint-2-task-7`](https://github.com/Rudri22/capsis/tree/jad-sprint-2-task-7)

## Files

| File | Purpose |
|---|---|
| [`web/review/decisions.py`](../../../../web/review/decisions.py) | Options with clash minutes, weekly preview blocks, and `decide()`: the approve/revise/reject rules and the audit-log write. |
| [`web/review/views.py`](../../../../web/review/views.py) | `detail` (`core.view_request`; HTMX returns only the preview) and `decide_view` (POST only, `core.decide_request`). |
| [`web/review/urls.py`](../../../../web/review/urls.py) | `review:detail` (`/review/<id>/`) and `review:decide` (`/review/<id>/decide/`). |
| [`web/templates/review/detail.html`](../../../../web/templates/review/detail.html) | Student and request panels, ranked sections, preview, decision form, per-request audit log. |
| [`web/templates/review/partials/week_preview.html`](../../../../web/templates/review/partials/week_preview.html) | Mon–Sat grid with a text summary of the fit or clash. |
| [`web/templates/review/partials/decision_actions.html`](../../../../web/templates/review/partials/decision_actions.html) | Approve / Revise / Reject buttons, enabled for the selected section. |
| [`web/templates/review/partials/decision_panel.html`](../../../../web/templates/review/partials/decision_panel.html) | HTMX response: new preview plus the buttons out-of-band. |
| [`web/static/css/capsis.css`](../../../../web/static/css/capsis.css) | Review screen and weekly grid styles. |
| [`web/tests/test_review_decisions.py`](../../../../web/tests/test_review_decisions.py) | 35 tests: screen, preview, each action, clash blocking, audit records, permissions, CSRF. |
| [`web/core/models.py`](../../../../web/core/models.py), [`web/core/admin.py`](../../../../web/core/admin.py) | Unchanged: `Decision` is the audit log; the admin list stays read-only. |

## How it works

- **Detail:** student (pseudonym, major, class), request info, and every section of the requested course: ranked suggestions first with score and reasons, then unranked sections, each marked "No clash" or "Clash · N min/wk".
- **Weekly preview:** the student's other sections this term in grey, the chosen section highlighted, and clashing blocks in red on the clashing days only. A section of the same course the student would leave is shown dashed. Choosing another section re-renders the preview and the buttons with HTMX. A text summary repeats what the grid shows.
- **Approve** grants the top suggestion. **Revise** grants any other section of the course (also used when no suggestion exists). **Reject** needs a reason. Approve and revise are refused on the server if the section clashes (`Section.overlaps()`), and the buttons are disabled in the page.
- Each decision runs in one transaction with a row lock, updates `status` and `granted_section`, and writes a `Decision` (actor, time, action, section, old and new status, reason).
- Only *pending* or *suggested* requests can be decided; a decided request is read-only and previews the granted section.
- `decide` requires `core.decide_request` (Staff and Admin) and POST with CSRF. The request page shows that request's audit log; the full log stays in Django admin for Admin.
- No model changes and no migration.

## Completion criteria

- [x] A detail screen shows the request, suggestions, and schedule preview.
- [x] Authorized users can approve, revise, or reject a request.
- [x] Each decision records the actor, time, old/new values, and reason in the audit log.
- [x] Tests cover decision transitions, audit records, and permission checks.

## Shared files and boundaries

The Decision model and read-only admin are foundation infrastructure. They do not implement the staff-facing decision screen. Coordinate shared review files with Task 6.

## Completion evidence

- Pull request: to be added after merge.
- CI: to be added after merge.
- Screenshots (`seed_demo` data, signed in as `staff1`):
  - [Clashing section: preview in red, approve and revise blocked](evidence/2-clash-blocked.png)
  - [Approved](evidence/3-approved-audit.png) · [Revise preview](evidence/4-revise-preview.png) · [Revised](evidence/5-revised-audit.png) · [Rejected with reason](evidence/6-rejected-audit.png)
  - [Admin audit log with all three decisions](evidence/8-admin-audit-log.png)
- Try it: `python manage.py seed_demo`, generate suggestions as `admin1`, then as `staff1` open a request from the review queue and approve, revise or reject it.
- Tests: `cd web && pytest tests/test_review_decisions.py`

[Back to Sprint 2](../README.md) · [Complete file map](../../../file-map.md)

# Task 10: Admin/Staff workflow tests (SCRUM-27)

Owner: Rudy. Branch: `rudy-sprint-2-task-10`. Status: In Progress; partial coverage only.

## Coverage and outstanding dependency

The available browser journey passes: anonymous redirect, Admin login, empty term, invalid upload, sections/requests preview and confirmation, generation, logout, Staff login, queue search, request detail, approve/revise/reject, immutable decided requests, audit display and logout. A separate database check verifies all three final statuses, selected sections, actor, transition and exactly one audit entry per request.

Staff upload/generation endpoints are denied. Invalid rejection and decided-request replay cannot create decisions. Existing HTTP CSV/XLSX and asynchronous Celery checks remain in CI, rather than being replaced or copied. The existing generation unit suite gains a failure/retry sequence that runs the real task on retry and checks that a failed dispatch leaves no partial suggestions.

**The full Sprint 2 journey has not passed.** SCRUM-22's overview charts, term filter and exports are not on main. SCRUM-21 demo generation, SCRUM-23 queue and SCRUM-24 decisions are present, but the smoke test deliberately creates its own synthetic fixtures instead of calling seed_demo. Once SCRUM-22 merges, verify its actual routes and export contract, extend the browser assertions, remove the full-run guard, and rerun CI before moving SCRUM-27 to In Review/Done.

Without `--core-only`, the command exits nonzero and explicitly reports the pending integration. CI labels the current run as partial coverage.

## Local setup and one-command run

Prerequisites: a running local development app with migrated database, the same database configuration in this shell, Python development dependencies, and Node.js 24.

From `web/`, install once:

```sh
npm ci --prefix browser
browser/node_modules/.bin/playwright install chromium
```

Run:

```sh
python scripts/verify_workflow.py --core-only
```

On Windows with Chrome already installed, the browser download is optional; use `python scripts/verify_workflow.py --core-only --browser-channel chrome`. No demo accounts or passwords need to be supplied. `VERIFY_BASE_URL` defaults to `http://127.0.0.1:8000`.

For the existing Compose stack, use `python web/scripts/verify_workflow.py --core-only --docker-project capsis-ci` from the repository root. The controller creates/verifies/cleans database fixtures inside the web container; the browser runs on the host. CI installs Chromium, reuses the existing Docker smoke job, and publishes synthetic screenshots as an artifact.

Fixtures use unique users, a separate term/course and synthetic pseudonyms. Credentials are passed in an owner-private temporary file, removed after use. Cleanup targets exact owned records; it never flushes the development database. Run against development/test databases only. Screenshots exclude login/password fields.

## Files

- `web/scripts/verify_workflow.py`: orchestrator, explicit coverage guard and guaranteed cleanup.
- `web/scripts/workflow_fixture.py`: isolated fixtures and persisted-state assertions.
- `web/scripts/workflow_browser.mjs`: real Playwright browser journey.
- `web/browser/package*.json`: pinned browser tooling; screenshots and node_modules are ignored.
- `web/tests/test_suggestions.py`: integrated failed dispatch / successful retry regression.
- `.github/workflows/ci.yml`: browser stage in the existing Docker/Celery smoke job.

## Synthetic demo checklist

1. Run the one-command core check against an empty or populated development database.
2. Confirm Admin imports and suggestions appear for its unique synthetic term.
3. Confirm Staff can review but cannot upload/generate.
4. Confirm approved section 1, revised section 2 and rejected request each have one audit entry.
5. Confirm invalid rejection and replay do not alter saved decisions, then log out.
6. Inspect `browser/artifacts/decision-*.png`; the database fixture is already cleaned up.
7. Do not present this as full MVP acceptance until SCRUM-22 is integrated and covered.

No integration regression was found in the available journey. Local browser run and generation/retry checks pass; CI evidence is attached to the PR.

![Synthetic browser approval and audit log](synthetic-approval.png)

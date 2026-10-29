# Task 10: Admin/Staff workflow tests (SCRUM-27)

Owner: Rudy. Branch: `rudy-sprint-2-task-10`. Status: Done; [PR #41](https://github.com/Rudri22/capsis/pull/41) merged with all four CI checks passing. Jira remains the live workflow record.

## Coverage

The available browser journey passes: anonymous redirect, Admin login, empty term, invalid upload, sections/requests preview and confirmation, generation, logout, Staff login, queue search, request detail, approve/revise/reject, immutable decided requests, audit display and logout. A separate database check verifies all three final statuses, selected sections, actor, transition and exactly one audit entry per request.

Staff upload/generation endpoints are denied. Invalid rejection and decided-request replay cannot create decisions. Existing HTTP CSV/XLSX and asynchronous Celery checks remain in CI, rather than being replaced or copied. The existing generation unit suite gains a failure/retry sequence that runs the real task on retry and checks that a failed dispatch leaves no partial suggestions.

The full run includes SCRUM-22's real overview and export routes. Admin and Staff each see three rendered charts, switch to an empty control term and back, and download both CSV and Excel. The controller parses the actual downloaded files and checks exact term membership, pseudonyms, statuses, decision actor and granted sections. Admin exports precede decisions; Staff exports contain the final approved/revised/rejected results. The database must contain exactly four export logs with the correct actor, format, term and row count.

Desktop and 375px mobile screenshots are captured, and horizontal overflow fails the check. This exposed and fixed a chart grid sizing bug in SCRUM-22. Full coverage is the default locally and in Docker CI. `--core-only` remains an explicitly partial diagnostic option; missing reporting routes make the default command fail. Fixtures are created independently of seed_demo.

## Local setup and one-command run

Prerequisites: a running local development app with migrated database, the same database configuration in this shell, Python development dependencies, and Node.js 24.

From `web/`, install once:

```sh
npm ci --prefix browser
browser/node_modules/.bin/playwright install chromium
```

Run:

```sh
python scripts/verify_workflow.py
```

On Windows with Chrome already installed, the browser download is optional; use `python scripts/verify_workflow.py --browser-channel chrome`. No demo accounts or passwords need to be supplied. `VERIFY_BASE_URL` defaults to `http://127.0.0.1:8000`.

For the existing Compose stack, use `python web/scripts/verify_workflow.py --docker-project capsis-ci` from the repository root. The controller creates/verifies/cleans database fixtures inside the web container; the browser runs on the host. CI installs Chromium, reuses the existing Docker smoke job with real PostgreSQL/Celery, and publishes synthetic screenshots as an artifact.

Fixtures use unique users, a separate term/course and synthetic pseudonyms. Credentials are passed in an owner-private temporary file, removed after use. Cleanup targets exact owned records; it never flushes the development database. Run against development/test databases only. Screenshots exclude login/password fields.

## Files

- `web/scripts/verify_workflow.py`: orchestrator, actual CSV/XLSX validation, coverage guard and guaranteed cleanup.
- `web/scripts/workflow_fixture.py`: isolated fixtures and persisted-state assertions.
- `web/scripts/workflow_browser.mjs`: real Playwright browser journey.
- `web/browser/package*.json`: pinned browser tooling; screenshots and node_modules are ignored.
- `web/tests/test_suggestions.py`: integrated failed dispatch / successful retry regression.
- `.github/workflows/ci.yml`: browser stage in the existing Docker/Celery smoke job.

## Synthetic demo checklist

1. Run the default full check against an empty or populated development database.
2. Confirm Admin imports and suggestions appear for its unique synthetic term.
3. Confirm Staff can review but cannot upload/generate.
4. Confirm approved section 1, revised section 2 and rejected request each have one audit entry.
5. Confirm invalid rejection and replay do not alter saved decisions, then log out.
6. Confirm Admin and Staff chart totals, empty-term filtering, downloaded values and all four export audit records.
7. Inspect `browser/artifacts/decision-*.png` and `*-dashboard*.png`; fixtures and downloaded files are already cleaned up.

Local full browser run passes: three persisted decisions, three decision audits and four verified exports. The initial core journey was merged in [PR #36](https://github.com/Rudri22/capsis/pull/36); dashboard implementation is [PR #40](https://github.com/Rudri22/capsis/pull/40). [PR #41 checks](https://github.com/Rudri22/capsis/pull/41/checks) run the full journey in CI; merge requires lint, PostgreSQL, model and Docker checks to pass on the final commit.

![Synthetic browser approval and audit log](synthetic-approval.png)

![Synthetic Staff dashboard after all decisions](synthetic-dashboard.png)

![Synthetic Staff dashboard on mobile](synthetic-dashboard-mobile.png)

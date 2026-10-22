# Task 1: Set up the web app

**Category:** Platform and shared foundation  
**Owner:** Rudy  
**Status:** Done (22 October 2026 snapshot)  
**Jira:** [SCRUM-18](https://gapsters.atlassian.net/browse/SCRUM-18)  
**Branch:** [`rudy-sprint-2-task-1`](https://github.com/Rudri22/capsis/tree/rudy-sprint-2-task-1)

## What is already present

| File or folder | Purpose |
|---|---|
| [`docker-compose.yml`](../../../../docker-compose.yml) | Starts Django, PostgreSQL, Redis, and the Celery worker. |
| [`web/config/`](../../../../web/config) | Settings, routes, WSGI, and Celery configuration. |
| [`web/accounts/`](../../../../web/accounts) | Roles, permission checks, and role setup after migration. |
| [`web/core/models.py`](../../../../web/core/models.py) | Shared database contract for all later tasks. |
| [`web/core/migrations/0001_initial.py`](../../../../web/core/migrations/0001_initial.py) | Initial database schema. |
| [`web/core/admin.py`](../../../../web/core/admin.py) | Administration pages and read-only decision audit records. |
| [`web/templates/registration/login.html`](../../../../web/templates/registration/login.html) | Login form. |
| [`web/templates/base.html`](../../../../web/templates/base.html) | Shared navigation and layout. |
| [`web/static/css/capsis.css`](../../../../web/static/css/capsis.css) | Shared styling. |
| [`web/engine/scoring.py`](../../../../web/engine/scoring.py) | Fixed scoring interface. |
| [`web/tests/test_foundation.py`](../../../../web/tests/test_foundation.py) | Foundation behavior and access tests. |
| [`.github/workflows/ci.yml`](../../../../.github/workflows/ci.yml) | Lint, migrations, system checks, tests, and Docker startup verification. |

## Completion criteria

- [x] Docker Compose builds and starts the complete stack.
- [x] The root URL redirects to a working login form.
- [x] Staff and Admin roles and server-side permissions exist.
- [x] Shared data models, page scaffolds, and the scoring interface are in place.
- [x] Lint, migration checks, Django system checks, tests, and Docker smoke checks pass on main.

## Shared files and boundaries

The home counters, basic queue, neutral scorer, and background scoring job were created here as scaffolding. Their presence does not complete Tasks 2, 5, 6, or 7.

## Completion evidence

- [PR #2](https://github.com/Rudri22/capsis/pull/2): foundation lint fixes, required CI jobs, branch guide, and review workflow.
- [PR #3](https://github.com/Rudri22/capsis/pull/3): full Docker startup, login-page HTTP check, and Celery ping.
- [Passing main CI run](https://github.com/Rudri22/capsis/actions/runs/39822251642), commit `a3b20a8`.
- Docker verification ran in GitHub Actions. A slow local image download was cancelled; it is not a locally running deployment.

[Back to Sprint 2](../README.md) · [Complete file map](../../../file-map.md)

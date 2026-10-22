# Task 2: Build the suggestion engine

**Category:** Scoring and background jobs

**Owner:** Rudy

**Status:** Done — [PR #5 merged](https://github.com/Rudri22/capsis/pull/5) on 22 October 2026

**Jira:** [SCRUM-19](https://gapsters.atlassian.net/browse/SCRUM-19)

**Branch:** [rudy-sprint-2-task-2](https://github.com/Rudri22/capsis/tree/rudy-sprint-2-task-2)

## Implemented files

| File | Purpose |
|---|---|
| [engine/stub.py](../../../../web/engine/stub.py) | Explainable rules-1 scorer. |
| [engine/scoring.py](../../../../web/engine/scoring.py) | Fixed scoring interface, retained for future model replacement. |
| [engine/tasks.py](../../../../web/engine/tasks.py) | Background ranking, storage, row locking, and progress. |
| [engine/forms.py](../../../../web/engine/forms.py) | Validates the generation term. |
| [engine/views.py](../../../../web/engine/views.py) | Admin-only generation and session-scoped job status. |
| [engine/urls.py](../../../../web/engine/urls.py) | Generation and status routes. |
| [templates/engine/](../../../../web/templates/engine) | Generation controls, live progress, and ranked explanations. |
| [core/views.py](../../../../web/core/views.py), [home.html](../../../../web/templates/core/home.html) | Overview integration and active-job restoration. |
| [review/views.py](../../../../web/review/views.py), [queue.html](../../../../web/templates/review/queue.html) | Current-version ranked suggestions in the queue. |
| [tests/test_suggestions.py](../../../../web/tests/test_suggestions.py) | Ranking, permissions, CSRF, progress, failure, and inline-mode tests. |
| [scripts/verify_suggestions.py](../../../../web/scripts/verify_suggestions.py) | Real Docker HTTP-to-Celery verification with temporary synthetic records. |
| [CI workflow](../../../../.github/workflows/ci.yml) | Runs the HTTP/worker check after Docker startup. |

## Ranking rules

Base score is 0.5; the requested section receives a 0.3 bonus. Room margin (room capacity minus section capacity), clamped to -50..50 and divided by 500, adds at most +/-0.1. Any known clash with current sections in the same term multiplies the resulting score by 0.1, outweighing both bonuses. Missing schedule/capacity data is explicitly explained for manual checking. Each option has three reasons; section ID breaks score ties consistently.

These are heuristic ranking hints, not learned probabilities or final feasibility/approval decisions.

## Generation and progress

An Admin submits the current term from Overview. Only pending requests are processed. HTMX polls once per second and refreshes when the job finishes. Staff can read ranked options/reasons in Review queue but cannot generate or inspect jobs.

Only the session that started a job can inspect its status. Backend outages show a reconnecting state; failures stop polling with a retry link. Requests without candidates remain pending and are reported. Row locks and status rechecks protect decisions and prevent overlapping jobs from duplicating work. SQLite/inline development completes immediately without polling Redis.

## Review checklist

- [x] Requested sections, time conflicts, and room margins affect ranking with readable reasons.
- [x] Admin-only POST action uses permission and CSRF checks.
- [x] Progress polls every second and refreshes on success.
- [x] Staff can read ranked options and explanations.
- [x] Local lint, migration checks, system checks, and 32 tests pass.
- [x] GitHub checks, including the real HTTP/worker flow, passed on PR #5.
- [x] Rudy merged PR #5 on 22 October 2026 (commit ff5e3c1).

## How to verify

Start Docker and create an Admin account as described in the project README. Load synthetic requests/sections, sign in as Admin, and click **Generate suggestions** on Overview. After progress finishes, open **Review queue** and expand the rankings. A requested non-clashing section should rank highest; a clashing section should rank lower. Staff can read results but receive HTTP 403 from generation endpoints.

Automated Docker verification: `docker compose exec -T web python scripts/verify_suggestions.py`. It creates unique synthetic records, performs real HTTP login/generation/status requests through Celery, checks rankings and the rendered queue, and removes only its own records. This is a verification script, separate from Task 4's planned reusable demo generator.

## Preview

![Ranked suggestions using synthetic records](preview.png)

## Shared-file coordination

Task 5 owns future charts/exports; preserve the overview generation controls. Tasks 6 and 7 own queue filtering and the full decision screen; preserve suggestion prefetching and explanations. No database migration or scoring-interface change is needed.

[Back to Sprint 2](../README.md) · [Complete file map](../../../file-map.md)

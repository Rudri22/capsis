# Task 2: Build the suggestion engine

**Category:** Scoring and background jobs  
**Owner:** Rudy  
**Status:** To Do (22 October 2026 snapshot)  
**Jira:** [SCRUM-19](https://gapsters.atlassian.net/browse/SCRUM-19)  
**Branch:** [`rudy-sprint-2-task-2`](https://github.com/Rudri22/capsis/tree/rudy-sprint-2-task-2)

## What is already present

| File or folder | Purpose |
|---|---|
| [`web/engine/scoring.py`](../../../../web/engine/scoring.py) | Shared interface supplied by Task 1. |
| [`web/engine/stub.py`](../../../../web/engine/stub.py) | Neutral placeholder scorer; currently returns 0.5 and a placeholder reason. |
| [`web/engine/tasks.py`](../../../../web/engine/tasks.py) | Existing job ranks and stores suggestions and reports progress. |
| [`web/engine/urls.py`](../../../../web/engine/urls.py) | Empty URL scaffold for the generation and status endpoints. |

## Planned files

These paths are proposed task deliverables and do not exist yet.

| Planned path | Purpose |
|---|---|
| `web/engine/views.py` | Admin-only generation and job-status endpoints. |
| `web/templates/engine/` | Generate control and progress display; proposed template location. |

## Completion criteria

- [ ] Explainable rules rank the requested section, time conflicts, and room slack.
- [ ] An Admin-only Generate action starts the job.
- [ ] HTMX polls job status and shows progress.
- [ ] Tests prove ranking behavior and reject generation by non-admin users.

## Shared files and boundaries

The neutral scorer and working job are foundation code. Rule scoring, the Generate button, and the polling UI are still task deliverables.

## Completion evidence

No completion evidence yet. Add the merged PR, passing CI run, and demonstration/test instructions when this task is completed.

[Back to Sprint 2](../README.md) · [Complete file map](../../../file-map.md)

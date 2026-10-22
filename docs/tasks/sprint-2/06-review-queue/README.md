# Task 6: Build the request review queue

**Category:** Review list and navigation  
**Owner:** Jad  
**Status:** To Do (22 October 2026 snapshot)  
**Jira:** [SCRUM-23](https://gapsters.atlassian.net/browse/SCRUM-23)  
**Branch:** [`jad-sprint-2-task-6`](https://github.com/Rudri22/capsis/tree/jad-sprint-2-task-6)

## What is already present

| File or folder | Purpose |
|---|---|
| [`web/review/views.py`](../../../../web/review/views.py) | Basic permission-protected queue limited to 200 requests. |
| [`web/review/urls.py`](../../../../web/review/urls.py) | Queue route. |
| [`web/templates/review/queue.html`](../../../../web/templates/review/queue.html) | Foundation queue table. |
| [`web/accounts/decorators.py`](../../../../web/accounts/decorators.py) | Shared permission checks. |

## Planned files

These paths are proposed task deliverables and do not exist yet.

| Planned path | Purpose |
|---|---|
| `web/templates/review/partials/` | Proposed HTMX result fragments. |
| `web/tests/test_review_queue.py` | Proposed filters, search, and pagination tests. |

## Completion criteria

- [ ] HTMX filters, search, and pagination operate on the queue.
- [ ] Results respect the filters specified in Jira.
- [ ] The queue remains permission-protected.
- [ ] Tests cover filtering, searching, paging, and unauthorized access.

## Shared files and boundaries

The foundation queue is a scaffold. Task 6 owns list behavior; coordinate shared review routes and templates with Jad's Task 7.

## Completion evidence

No completion evidence yet. Add the merged PR, passing CI run, and demonstration/test instructions when this task is completed.

[Back to Sprint 2](../README.md) · [Complete file map](../../../file-map.md)

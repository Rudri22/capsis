# Task 7: Build the request review screen

**Category:** Request decisions and audit trail  
**Owner:** Jad  
**Status:** To Do (22 October 2026 snapshot)  
**Jira:** [SCRUM-24](https://gapsters.atlassian.net/browse/SCRUM-24)  
**Branch:** [`jad-sprint-2-task-7`](https://github.com/Rudri22/capsis/tree/jad-sprint-2-task-7)

## What is already present

| File or folder | Purpose |
|---|---|
| [`web/core/models.py`](../../../../web/core/models.py) | Request, Suggestion, and Decision tables supplied by Task 1. |
| [`web/core/admin.py`](../../../../web/core/admin.py) | Read-only audit display in Django admin. |
| [`web/review/views.py`](../../../../web/review/views.py) | Currently provides the queue; detail and decision actions remain to be built. |
| [`web/review/urls.py`](../../../../web/review/urls.py) | Registration point for detail and decision routes. |

## Planned files

These paths are proposed task deliverables and do not exist yet.

| Planned path | Purpose |
|---|---|
| `web/templates/review/detail.html` | Proposed request detail, schedule preview, and decision controls. |
| `web/tests/test_review_decisions.py` | Proposed authorization, decision, and audit tests. |

## Completion criteria

- [ ] A detail screen shows the request, suggestions, and schedule preview.
- [ ] Authorized users can approve, revise, or reject a request.
- [ ] Each decision records the actor, time, old/new values, and reason in the audit log.
- [ ] Tests cover decision transitions, audit records, and permission checks.

## Shared files and boundaries

The Decision model and read-only admin are foundation infrastructure. They do not implement the staff-facing decision screen. Coordinate shared review files with Task 6.

## Completion evidence

No completion evidence yet. Add the merged PR, passing CI run, and demonstration/test instructions when this task is completed.

[Back to Sprint 2](../README.md) · [Complete file map](../../../file-map.md)

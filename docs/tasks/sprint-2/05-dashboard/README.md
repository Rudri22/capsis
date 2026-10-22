# Task 5: Build the overview dashboard

**Category:** Reporting and exports  
**Owner:** Karen  
**Status:** To Do (22 October 2026 snapshot)  
**Jira:** [SCRUM-22](https://gapsters.atlassian.net/browse/SCRUM-22)  
**Branch:** [`karen-sprint-2-task-5`](https://github.com/Rudri22/capsis/tree/karen-sprint-2-task-5)

## What is already present

| File or folder | Purpose |
|---|---|
| [`web/core/views.py`](../../../../web/core/views.py) | Basic home counters supplied by Task 1. |
| [`web/templates/core/home.html`](../../../../web/templates/core/home.html) | Foundation overview page. |
| [`web/core/urls.py`](../../../../web/core/urls.py) | Home route and future export routes. |
| [`web/core/models.py`](../../../../web/core/models.py) | Requests, decisions, courses, and terms used by reports. |

## Planned files

These paths are proposed task deliverables and do not exist yet.

| Planned path | Purpose |
|---|---|
| `web/tests/test_dashboard.py` | Proposed chart-data and export tests. |

## Completion criteria

- [ ] Overview includes metric cards and charts by course, error type, and status over time.
- [ ] A term filter applies to the dashboard.
- [ ] Staff and Admin users can export CSV and Excel results.
- [ ] Exports are logged and permission checks are tested.

## Shared files and boundaries

Existing counters are the starting point. Charts, export endpoints, and export logging are not completed by Task 1. Coordinate core/views.py changes with Task 3.

## Completion evidence

No completion evidence yet. Add the merged PR, passing CI run, and demonstration/test instructions when this task is completed.

[Back to Sprint 2](../README.md) · [Complete file map](../../../file-map.md)

# Task 3: Upload and validate request data

**Category:** Data import and validation  
**Owner:** Rudy  
**Status:** To Do (22 October 2026 snapshot)  
**Jira:** [SCRUM-20](https://gapsters.atlassian.net/browse/SCRUM-20)  
**Branch:** [`rudy-sprint-2-task-3`](https://github.com/Rudri22/capsis/tree/rudy-sprint-2-task-3)

## What is already present

| File or folder | Purpose |
|---|---|
| [`web/core/models.py`](../../../../web/core/models.py) | Shared destination tables. |
| [`web/core/views.py`](../../../../web/core/views.py) | Currently contains home counters, not an upload endpoint. |
| [`web/core/urls.py`](../../../../web/core/urls.py) | Route registration point. |
| [`web/accounts/decorators.py`](../../../../web/accounts/decorators.py) | Shared server-side permission decorator. |

## Planned files

These paths are proposed task deliverables and do not exist yet.

| Planned path | Purpose |
|---|---|
| `web/core/forms.py` | Upload forms and validation. |
| `web/templates/core/upload.html` | Upload, preview, and row-error display. |
| `web/tests/test_uploads.py` | Proposed focused import tests. |

## Completion criteria

- [ ] Only Admin users can upload section and request Excel/CSV files.
- [ ] Rows are validated and previewed before saving.
- [ ] Invalid rows show clear errors; course codes and times are normalized.
- [ ] Downloadable templates and import tests are provided.

## Shared files and boundaries

Models and upload permission definitions already exist. They do not mean file import is implemented. Coordinate changes to core/views.py with Task 5.

## Completion evidence

No completion evidence yet. Add the merged PR, passing CI run, and demonstration/test instructions when this task is completed.

[Back to Sprint 2](../README.md) · [Complete file map](../../../file-map.md)

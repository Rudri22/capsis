# Task 4: Generate realistic demo data

**Category:** Demo data and fixtures  
**Owner:** Karen  
**Status:** To Do (22 October 2026 snapshot)  
**Jira:** [SCRUM-21](https://gapsters.atlassian.net/browse/SCRUM-21)  
**Branch:** [`karen-sprint-2-task-4`](https://github.com/Rudri22/capsis/tree/karen-sprint-2-task-4)

## What is already present

| File or folder | Purpose |
|---|---|
| [`web/core/models.py`](../../../../web/core/models.py) | Shared schema that generated demo records must follow. |
| [`web/core/management/commands/`](../../../../web/core/management/commands) | Existing package for Django management commands. |
| [`web/tests/conftest.py`](../../../../web/tests/conftest.py) | Small synthetic test fixtures; not the requested demo generator. |

## Planned files

These paths are proposed task deliverables and do not exist yet.

| Planned path | Purpose |
|---|---|
| `web/core/management/commands/seed_demo.py` | The seed_demo management command. |
| `web/tests/test_seed_demo.py` | Proposed demo-generation tests. |

## Completion criteria

- [ ] The seed_demo command creates synthetic terms, sections, students, and requests.
- [ ] Generated records match the request mix and relationships specified in Jira.
- [ ] The generated data supports the dashboard, scoring, and review demonstrations.
- [ ] Validation and repeat-run behavior are documented and tested.

## Shared files and boundaries

No seed_demo command exists in the completed foundation. Read the Jira description for the required request mix; test fixture data is a separate category.

## Completion evidence

No completion evidence yet. Add the merged PR, passing CI run, and demonstration/test instructions when this task is completed.

[Back to Sprint 2](../README.md) · [Complete file map](../../../file-map.md)

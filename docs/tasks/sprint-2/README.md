# Sprint 2 task directory

This is the starting point for understanding who owns each task and where its files live.
Status snapshot: 23 October 2026. Jira is the live workflow record; update these pages when a task is merged.

| Task | Category | Owner | Status | Jira | Branch |
|---|---|---|---|---|---|
| [1. Set up the web app](01-foundation/README.md) | Platform and shared foundation | Rudy | Done | [SCRUM-18](https://gapsters.atlassian.net/browse/SCRUM-18) | `rudy-sprint-2-task-1` |
| [2. Build the suggestion engine](02-suggestion-engine/README.md) | Scoring and background jobs | Rudy | Done | [SCRUM-19](https://gapsters.atlassian.net/browse/SCRUM-19) | `rudy-sprint-2-task-2` |
| [3. Upload and validate request data](03-data-import/README.md) | Data import and validation | Rudy | Done | [SCRUM-20](https://gapsters.atlassian.net/browse/SCRUM-20) | `rudy-sprint-2-task-3` |
| [4. Generate realistic demo data](04-demo-data/README.md) | Demo data and fixtures | Karen | To Do | [SCRUM-21](https://gapsters.atlassian.net/browse/SCRUM-21) | `karen-sprint-2-task-4` |
| [5. Build the overview dashboard](05-dashboard/README.md) | Reporting and exports | Karen | To Do | [SCRUM-22](https://gapsters.atlassian.net/browse/SCRUM-22) | `karen-sprint-2-task-5` |
| [6. Build the request review queue](06-review-queue/README.md) | Review list and navigation | Jad | To Do | [SCRUM-23](https://gapsters.atlassian.net/browse/SCRUM-23) | `jad-sprint-2-task-6` |
| [7. Build the request review screen](07-review-decisions/README.md) | Request decisions and audit trail | Jad | To Do | [SCRUM-24](https://gapsters.atlassian.net/browse/SCRUM-24) | `jad-sprint-2-task-7` |
| [8. Polish the shared web UI](08-web-ui/README.md) | Shared web interface and accessibility | Rudy | In Review | [SCRUM-25](https://gapsters.atlassian.net/browse/SCRUM-25) | `rudy-sprint-2-task-8` |
| [9. Show upload history](https://gapsters.atlassian.net/browse/SCRUM-26) | Import history | Rudy | To Do | [SCRUM-26](https://gapsters.atlassian.net/browse/SCRUM-26) | `rudy-sprint-2-task-9` |
| [10. Test the Admin web workflow](https://gapsters.atlassian.net/browse/SCRUM-27) | Web workflow verification | Rudy | To Do | [SCRUM-27](https://gapsters.atlassian.net/browse/SCRUM-27) | `rudy-sprint-2-task-10` |

## How to read a task page

- **Existing files** describe what is actually present in the repository.
- **Planned files** describe expected or suggested locations; they are not implemented yet.
- **Completion criteria** summarize the work; the linked Jira description holds the detailed requirements.
- **Completion evidence** links merged changes and passing checks for finished work.

Tasks 1 and 2 are merged (Task 2: [PR #5](https://github.com/Rudri22/capsis/pull/5)). Task 3 is merged ([PR #6](https://github.com/Rudri22/capsis/pull/6)). Task 8 is implemented and awaiting review. Tasks 4–7, 9 and 10 remain to do. Tasks 8–10 each start independently from existing main functionality.
An existing model, neutral scorer, counter, or basic table does not mean the related feature is complete.

## Completing a task

1. Push to the task's existing branch and open a PR into main.
2. Update its task page with the actual files, behavior, test instructions, and verification links.
3. Request Rudy's review and move the Jira task to In Review.
4. Rudy reviews and merges after the checks pass.
5. Update the task page and directory status to Done and move Jira to Done.
6. Keep the task folder, its evidence, and its branch saved for future reference.

[All file categories](../../file-map.md) · [Working rules](../../../CONTRIBUTING.md)

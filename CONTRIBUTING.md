# Working on CAP-SIS

## Sprint 2 rule
Each person works on the task branch listed below and pushes their completed work to that same branch.
Open a pull request into `main` and request review from Rudy (`@Rudri22`).
Rudy checks the changes, requests any fixes, and performs the final **Squash and merge**.
Task authors leave the merge to Rudy. Do not push task work directly to `main`.

## Workflow for each Sprint 2 task

```bash
git fetch origin
git checkout <your-task-branch>
git pull --ff-only origin <your-task-branch>
# Work and test on this branch.
git add -A
git commit -m "SCRUM-xx: short description"
git push -u origin <your-task-branch>
```

Then on GitHub and Jira:
1. Open a pull request from your assigned task branch into `main`.
2. Put the Jira key in the title, explain what changed, and include test steps and UI screenshots.
3. Request review from Rudy (`@Rudri22`) and move the Jira task to **In Review**.
4. Wait for CI (lint, migrations, tests) to pass. Push requested fixes to the same task branch.
5. Rudy reviews the final changes and performs **Squash and merge** into `main` when satisfied.
6. Move the Jira task to **Done** only after the pull request is merged.

Keep your branch current while you work: `git fetch origin && git merge origin/main`.
The existing approval requirement also applies to Rudy's own pull requests: another teammate reviews those,
and Rudy still performs the merge.

## Sprint 2 branches

| Task | Jira | Owner | Branch |
|---|---|---|---|
| 1. Set up the web app | SCRUM-18 | Rudy | `rudy-sprint-2-task-1` |
| 2. Build the suggestion engine | SCRUM-19 | Rudy | `rudy-sprint-2-task-2` |
| 3. Upload and validate request data | SCRUM-20 | Rudy | `rudy-sprint-2-task-3` |
| 4. Generate realistic demo data | SCRUM-21 | Karen | `karen-sprint-2-task-4` |
| 5. Build the overview dashboard | SCRUM-22 | Karen | `karen-sprint-2-task-5` |
| 6. Build the request review queue | SCRUM-23 | Jad | `jad-sprint-2-task-6` |
| 7. Build the request review screen | SCRUM-24 | Jad | `jad-sprint-2-task-7` |

The foundation's initial implementation is already on `main`; use task 1's branch for follow-up changes.
For a task's category, existing files, planned files, and completion evidence, use the
[Sprint 2 task directory](docs/tasks/sprint-2/README.md).

## Where each task works

| Task | Category and file guide |
|---|---|
| 1. Set up the web app | [Platform and shared foundation](docs/tasks/sprint-2/01-foundation/README.md) |
| 2. Build the suggestion engine | [Scoring and background jobs](docs/tasks/sprint-2/02-suggestion-engine/README.md) |
| 3. Upload and validate request data | [Data import and validation](docs/tasks/sprint-2/03-data-import/README.md) |
| 4. Generate realistic demo data | [Demo data and fixtures](docs/tasks/sprint-2/04-demo-data/README.md) |
| 5. Build the overview dashboard | [Reporting and exports](docs/tasks/sprint-2/05-dashboard/README.md) |
| 6. Build the request review queue | [Review list and navigation](docs/tasks/sprint-2/06-review-queue/README.md) |
| 7. Build the request review screen | [Request decisions and audit trail](docs/tasks/sprint-2/07-review-decisions/README.md) |

The [complete file map](docs/file-map.md) identifies shared source files and what is currently implemented.
Tasks 3 and 5 share core views; tasks 6 and 7 share review files. Coordinate those changes before review.

## Keep task records understandable

- Update the relevant task page when adding or changing files.
- List planned paths separately from existing implementation.
- Include the merged PR, passing CI, and demonstration instructions as completion evidence.
- Update the directory and task-page status when the task is completed; Jira remains the live workflow record.
- Keep completed task folders, evidence, and branches saved. Do not remove them when moving Jira to Done.

## Contracts (do not change without telling the team)
- **Data model**: `web/core/models.py`. Need a new field? Add a migration in your PR and say so in the description.
- **Scoring interface**: `web/engine/scoring.py` (`get_scorer().score(request, candidates)`).
- **Permissions**: every view uses `@permission_needed("core.<perm>")` from `accounts.decorators`.

## Rules for data
- No real student data in the repo, ever. Use `seed_demo` data. `.gitignore` blocks Excel/CSV files.
- Students appear only by pseudonym.

## Before you push
```bash
cd web
ruff check . --fix
python manage.py makemigrations --check --dry-run
pytest
```

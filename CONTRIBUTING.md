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
The A–G file ownership references below correspond to Sprint 2 tasks 1–7.

## Where each task works

| Task | Main files |
|---|---|
| B | `web/engine/stub.py`, `web/engine/views.py`, `web/engine/urls.py`, a button partial |
| C | `web/core/views.py` (upload), `web/core/forms.py`, `web/templates/core/upload.html` |
| D | `web/core/management/commands/seed_demo.py` |
| E | `web/core/views.py` (overview, export), `web/templates/core/home.html` |
| F | `web/review/views.py` (`queue`), `web/templates/review/` |
| G | `web/review/views.py` (`detail`, `decide`), `web/templates/review/` |

Two people touch `web/core/views.py` (C and E): keep your functions separate and merge `main`
into your branch before opening the PR.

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

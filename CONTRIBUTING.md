# Working on CAP-SIS

## The rule
`main` is protected. Nobody pushes to it directly. Every task is a branch and a pull request,
reviewed by one teammate, then squash-merged.

## Workflow for each task

```bash
git checkout main && git pull                       # start from the latest main
git checkout feature/<owner>/<task>                 # your task branch (already created)
git pull origin feature/<owner>/<task>
# ...work, commit often...
git add -A && git commit -m "SCRUM-xx: short description"
git push
```

Then on GitHub:
1. Open a pull request from your branch into `main` (the template fills in).
2. Put the Jira key in the title: `SCRUM-xx: Review queue filters`.
3. Wait for CI to go green, and ask one teammate to review.
4. The reviewer approves (or requests changes). After approval, **Squash and merge**.
5. Move the Jira task to Done.

Keep your branch current while you work: `git fetch && git merge origin/main`.

## Sprint 2 branches (Jira: Sprint 2 – Web app MVP, epic SCRUM-17)

| Jira | Task | Owner | Branch |
|---|---|---|---|
| SCRUM-18 | A. Project foundation | Rudy | `main` (initial commit) |
| SCRUM-19 | B. Suggestion engine (stub scorer, job, progress) | Rudy | `feature/rudy/suggestion-engine` |
| SCRUM-20 | C. Upload requests and sections | Rudy | `feature/rudy/upload` |
| SCRUM-21 | D. Demo data generator (`seed_demo`) | Karen | `feature/karen/demo-data` |
| SCRUM-22 | E. Overview dashboard and exports | Karen | `feature/karen/overview-export` |
| SCRUM-23 | F. Review queue with filters | Jad | `feature/jad/review-queue` |
| SCRUM-24 | G. Review screen, schedule preview, decisions | Jad | `feature/jad/review-screen` |

Merge **D (demo data) first** when possible: the other screens use it for their demos.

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

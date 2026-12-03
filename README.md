# CAP-SIS

Course request review for the AUB EECE department. Staff collect requests, match student
timetables, review model recommendations and record department decisions.

**Real departmental records. Explainable recommendations. One shared physical seat balance.**
The complete Fall pipeline covers 188 requests from 145 students, producing 153 new-seat
suggestions and eight existing-registration confirmations, with 27 cases retained for staff.
The [project achievements](docs/project-achievements.txt) explain the contribution and its
measured limits; the evidence links below make every result inspectable.

For EECE 490 application review, start with the [grading evidence guide](docs/grading-evidence.txt).
The [final criterion map](docs/final-review.json) and [current workflow](docs/current-workflow.txt)
distinguish completed measurements, reported stakeholder confirmations and the grader's own checks.
The [user and problem evidence](docs/application-problem-evidence.txt) records the confirmed manual workflow, historical workload and remaining observation needs.
The [success criteria](docs/application-success-criteria.txt) define the course-first priorities; the [responsible-ML evidence](docs/responsible-ml-evidence.txt) maps risks to protections and remaining checks.
The [pipeline validation guide](docs/pipeline-validation.txt) gives the comparison, target-label audit, fresh failure/recovery check and reproduction commands; [aggregate results](docs/pipeline-audit.json) are machine-readable.
The [3 December complete rerun](docs/fall-pipeline-rerun-20261203.txt) rebuilds the source inputs and verifies the native tree, current website allocation and department comparison, including the training-version sensitivity check.
For independent review, the [one-command reproduction route](docs/reviewer-reproduction.txt) uses a separately authorized private packet and creates its own environment and database. The [clean-checkout receipt](docs/reviewer-clean-reproduction.json) records exact agreement with the main comparison.
This repository is private: the course's grading account needs authorized source access,
and the evaluation packet must be provided separately through the approved review channel.

## Current release

The website uses Karen’s selected **10-input decision tree** from
[PR #70](https://github.com/Rudri22/capsis/pull/70), with the standing guard and
joint allocator. The website adds the current shared physical seat policy:
cross-listed courses draw from one room balance, including pending department approvals.

- [Selected model, source revision and allocation policy](docs/model-release-pr70.md)
- [Shared-capacity retraining evaluation](docs/shared-capacity-retraining.md) — evaluated separately; not deployed
- [Fall walkthrough](DEMO_FALL%202026-2027_Walkthrough/README.md)
- [RESIS Chrome extension](integrations/resis-connector/README.md)

Historical experiments and old PRs are reference material, not alternative website releases.

For the current semester setup, course review and decision-email preview, use the
[current workflow](docs/current-workflow.txt). The
[older coordinated workflow](docs/product-workflow.md) is retained as legacy documentation.

For the external student Google Form, department setup and ML input contract, start with
the [student form and ML handoff](docs/ml-inputs.md). The
[semester setup guide](docs/semester-setup.md) covers RESIS sync, editable templates,
student schedule matching and room limits.

## Find a task or file

- [Sprint 2 tasks by category, owner, status, and branch](docs/tasks/sprint-2/README.md)
- [Complete file map: what every file does](docs/file-map.md)
- [Project category guide](docs/README.md)

Sprint task pages are historical records. The release notes above describe the current
website and selected model.

## Stack
Django · HTMX + Bootstrap · PostgreSQL · Celery + Redis · Docker Compose.
Django serves the department workflow. The selected model runs through
`web/workflow/pr70.py`; background jobs use Celery. The older scoring interface
in `web/engine/scoring.py` remains for the legacy workflow.

```
web (Django)  ──jobs──▶  redis  ──▶  worker (Celery: scorer + optimizer)
     │                                   │
     └──────────────▶  db (PostgreSQL) ◀─┘
```

## Run it locally

### Shared Windows development environment

The website contains the pinned model artifacts and allocator in `web/workflow/`.
The `model/` folder retains historical modeling tools; `pipeline/` contains import preparation.

```powershell
.\setup_test_env.ps1 -Python "C:\path\to\python3.12.exe" -CleanDir "C:\path\to\clean"
.\scripts\dev.ps1 serve
```

The environment is stored at
`$env:USERPROFILE\capsis-env` outside OneDrive, with repo-specific paths saved only in
ignored `.local/settings.json`. For a fresh checkout, copy `.env.example` to `.env`, set
a random `SECRET_KEY`, and set `CELERY_TASK_ALWAYS_EAGER=True` for SQLite development.
Then run `python manage.py migrate` and `python manage.py seed_demo` from `web/` using
the environment's Python. Never copy raw data, the ID vault or keys into the repository.

See [model release notes](docs/model-release-pr70.md) for the website’s model contract.

### Docker

Requirements: Docker Desktop and Git.

```bash
git clone https://github.com/Rudri22/capsis.git
cd capsis
cp .env.example .env          # then set SECRET_KEY and POSTGRES_PASSWORD
docker compose up --build
```

In a second terminal:

```bash
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py seed_demo      # demo data + staff1/admin1
```

Open http://localhost:8000 and log in.

### Without Docker (quick UI work)
```bash
cd web
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```
This uses SQLite and runs jobs inline if you set `CELERY_TASK_ALWAYS_EAGER=True` in `.env`.

## Roles
- **Staff**: view requests and suggestions, approve, revise or reject, export.
- **Admin**: everything Staff can do, plus upload data, generate suggestions, manage courses, terms and users, view the audit log.

Give a user a role in the admin site (Users → Groups). Roles are created automatically by `migrate`.

## Project layout
```
web/
  config/      settings, URLs, Celery
  accounts/    roles and permission checks
  core/        data model, overview, upload, export
  workflow/    semester setup, intake, model adapter, allocation and department review
  engine/      legacy scoring interface and background jobs
  review/      review queue and review screen
  templates/   HTML (Bootstrap + HTMX)
```

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md): one branch per task, pull request, one review, squash-merge.

## Data and privacy
Keep raw student data, ID mappings, local databases and secrets outside Git.
The shareable walkthrough uses student codes; private source workbooks remain local.
Do not make historical model-data branches public without a separate data review.

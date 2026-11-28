# CAP-SIS

Course request review for the AUB EECE department: staff upload student course requests,
the system suggests sections (scored by a model, then a joint optimizer), and staff approve,
revise or reject each one with a full audit log.

For the semester-first interface, coordinated review, email offers and enrollment verification,
see the [product workflow walkthrough and deployment notes](docs/product-workflow.md).

For the external student Google Form, department setup and ML input contract, start with
the [student form and ML handoff](docs/ml-inputs.md). The
[semester setup guide](docs/semester-setup.md) covers RESIS sync, editable templates,
student schedule matching and course seat allowances.

## Find a task or file

- [Sprint 2 tasks by category, owner, status, and branch](docs/tasks/sprint-2/README.md)
- [Complete file map: what every file does](docs/file-map.md)
- [Project category guide](docs/README.md)

Tasks 1 and 2 are merged. Task 3 (data import) is implemented and awaiting review.
Tasks 4–7 have separate task records and are still to do.
Foundation scaffolding is identified explicitly in each record. Completed task records remain saved.

## Stack
Django · HTMX + Bootstrap · PostgreSQL · Celery + Redis · Docker Compose.
Scoring runs in its own worker container behind a fixed interface
(`web/engine/scoring.py`). The current scorer uses explainable rules (Task 2); a trained model can replace it in a later task.

```
web (Django)  ──jobs──▶  redis  ──▶  worker (Celery: scorer + optimizer)
     │                                   │
     └──────────────▶  db (PostgreSQL) ◀─┘
```

## Run it locally

### Shared Windows development environment

The `model/` folder contains Karen's GNN environment scaffold and the existing CatBoost
baseline. The pipeline code is in `pipeline/` (merged in PR #31).

```powershell
.\setup_test_env.ps1 -Python "C:\path\to\python3.12.exe" -Gnn -CleanDir "C:\path\to\clean"
.\scripts\dev.ps1 serve
```

Omit `-Gnn` for web/pipeline/baseline work without PyTorch. The environment is stored at
`$env:USERPROFILE\capsis-env` outside OneDrive, with repo-specific paths saved only in
ignored `.local/settings.json`. For a fresh checkout, copy `.env.example` to `.env`, set
a random `SECRET_KEY`, and set `CELERY_TASK_ALWAYS_EAGER=True` for SQLite development.
Then run `python manage.py migrate` and `python manage.py seed_demo` from `web/` using
the environment's Python. Never copy raw data, the ID vault or keys into the repository.

See [model/README.md](model/README.md) for Conda/CUDA and model checks.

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
  engine/      scoring interface, stub scorer, background jobs
  review/      review queue and review screen
  templates/   HTML (Bootstrap + HTMX)
```

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md): one branch per task, pull request, one review, squash-merge.
## Team Contributions

- **Karen El Helayel:** Prepared the data and trained the final decision-tree model.
  Also developed and trained a GNN experiment to assess whether it was suitable
  for the course-placement problem.
  
## Data and privacy
No real student data is stored in this repository. Development uses generated demo data.
Students are identified only by pseudonym (see the SCRUM-8 preprocessing plan).

# CAP-SIS

Course request review for the AUB EECE department: staff upload student course requests,
the system suggests sections (scored by a model, then a joint optimizer), and staff approve,
revise or reject each one with a full audit log.

## Stack
Django · HTMX + Bootstrap · PostgreSQL · Celery + Redis · Docker Compose.
The scoring model (CatBoost) runs in its own worker container behind a fixed interface
(`web/engine/scoring.py`), so the model can change without touching the website.

```
web (Django)  ──jobs──▶  redis  ──▶  worker (Celery: scorer + optimizer)
     │                                   │
     └──────────────▶  db (PostgreSQL) ◀─┘
```

## Run it locally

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
docker compose exec web python manage.py seed_demo      # demo data (after Task D is merged)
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

## Data and privacy
No real student data is stored in this repository. Development uses generated demo data.
Students are identified only by pseudonym (see the SCRUM-8 preprocessing plan).

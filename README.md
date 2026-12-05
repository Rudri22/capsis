# CAP-SIS - final application release

Course request review for the AUB EECE department: request collection, verified
timetables, explainable recommendations, department decisions and Excel exports.

**Start with [the reviewer entry point](final/START_HERE.md).** Use `main` or the
exact reviewed submission commit. `codex/final-release` is an older frozen
snapshot; subsequent review improvements are integrated through `main`.
Earlier models, allocation policies and result sets are [experiments](experiments/README.md).

For the 35-point team review, start with [Team review](final/TEAM_REVIEW.md).
For the agent assessment, use the [grader's first-ten-minutes guide](final/GRADER_GUIDE.md).
See the [team contribution record](final/TEAM_CONTRIBUTIONS.md) for member-by-member attribution.
The [verified-versus-open evidence list](final/GRADING_REVIEW.md) separates checks
backed by committed receipts from checks that still need a reviewer or private access.

## Final selected system

**Frozen 10-input decision tree + downstream allocator**, using
`tree-classification-preserved-v1` and `shared-physical-vacancies-v2`.
The allocator preserves the predictor's classification and enforces verified
shared-room capacity and timetable constraints. Department staff retain control;
the system never writes official registrations automatically.

**Website model vs. recommendation.** The website runs the frozen 10-input tree so
the Fall results stay reproducible; the recommendation for the next release is the
3-input tree (PR #90, [input-set decision](final/INPUT_SET_DECISION.md)). The
standalone capacity policy runs in the same prospective trial and is considered
before either tree if it leads on access and balance and passes the safety checks
([prospective protocol](final/PROSPECTIVE_COMPARISON.md)).

Final Fall result: **188 requests / 145 students; 150 new suggestions + 8 existing
confirmations = 158 supported requests; 30 unresolved staff reviews**. Exact
department CRN matching is 101/188 (53.7%). Category agreement is separately
127/188 (67.55%). The retrospective cohort and reconstructed occupancy limit claims.

- [Release manifest and model fingerprints](final/manifest.json)
- [Final Fall results and section distribution](final/results/fall/README.md)
- [Final predictor + allocator baseline comparison](final/results/baselines/Comparison.txt)
- [Current website workflow](docs/current-workflow.txt)
- [Student form, deployment ZIP and ML input contract](docs/ml-inputs.md)
- [Demo walkthrough](DEMO_FALL%202026-2027_Walkthrough/README.md)
- [RESIS Chrome extension](integrations/resis-connector/README.md)
- [Application evidence map](docs/final-review.json) and [guide](docs/grading-evidence.txt)
- [Clean-environment reproduction](docs/reviewer-reproduction.txt)

Raw student records, identity mappings, databases, credentials and private reviewer
packets stay outside Git. Repository access and private evaluation inputs require
authorized sharing.

## Source layout

The active website remains in `web/`; data preparation in `pipeline/`; selected
model verification and comparison tools in `model/`. Deployment paths and imports
are preserved. Historical source modules may remain for regression compatibility;
their presence does not select an old model. See [final/](final/README.md) for the
authoritative artifact, policy and results, and [experiments/](experiments/README.md)
for earlier work. Sprint pages and old PRs are history, not competing releases.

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
## Team Contributions

- **Karen El Helayel:** Prepared the data and trained the final decision-tree model.
  Also developed and trained a GNN experiment to assess whether it was suitable
  for the course-placement problem.
  
## Data and privacy
Keep raw student data, ID mappings, local databases and secrets outside Git.
The shareable walkthrough uses student codes; private source workbooks remain local.
Do not make historical model-data branches public without a separate data review.

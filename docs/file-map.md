# Complete file map

Each tracked source or configuration file is categorized below. Task numbers refer to Sprint 2.
Existing scaffolds are labeled as scaffolds; planned feature files live in their task pages until they are created.

| File | Category | Purpose / current behavior | Task |
|---|---|---|---|
| [`.env.example`](../.env.example) | Local configuration | Example development configuration; copy to an untracked .env. | 1 |
| [`.github/CODEOWNERS`](../.github/CODEOWNERS) | Review and ownership | Names Rudy as code owner. | 1 |
| [`.github/pull_request_template.md`](../.github/pull_request_template.md) | Review and ownership | PR checklist, reviewer instructions, and task documentation. | 1 / all |
| [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) | Quality and startup checks | Lint, tests, migrations, system checks, Docker startup, login form, and worker ping. | 1 / all |
| [`.gitignore`](../.gitignore) | Repository hygiene | Keeps secrets, student data, generated files, and local environments out of Git. | 1 |
| [`CONTRIBUTING.md`](../CONTRIBUTING.md) | Working rules | Branch assignments, review/merge workflow, and shared contracts. | 1 / all |
| [`README.md`](../README.md) | Project entry point | Local setup, stack, roles, and links to task categories. | 1 / all |
| [`docker-compose.yml`](../docker-compose.yml) | Runtime infrastructure | Four-service development stack and volumes. | 1 |
| [`web/.dockerignore`](../web/.dockerignore) | Runtime infrastructure | Files excluded from Docker build contexts. | 1 |
| [`web/Dockerfile`](../web/Dockerfile) | Runtime infrastructure | Django web image. | 1 |
| [`web/Dockerfile.worker`](../web/Dockerfile.worker) | Runtime infrastructure | Celery worker image; model dependencies are isolated here. | 1 |
| [`web/accounts/__init__.py`](../web/accounts/__init__.py) | Python package markers | Makes this directory importable; contains no task feature implementation. | 1 |
| [`web/accounts/apps.py`](../web/accounts/apps.py) | Authentication and permissions | Creates role groups after migrations. | 1 |
| [`web/accounts/context_processors.py`](../web/accounts/context_processors.py) | Authentication and permissions | Role information for templates. | 1 |
| [`web/accounts/decorators.py`](../web/accounts/decorators.py) | Authentication and permissions | Checks login and permissions on the server. | 1 / all |
| [`web/login_page/`](../web/login_page/README.md) | Login page UI | The sign-in page: one folder per feature (layout, atmosphere, campus photo, faculty logo, CAP-SIS logo, form). See its README. | Rudy |
| [`web/accounts/management/__init__.py`](../web/accounts/management/__init__.py) | Python package markers | Makes this directory importable; contains no task feature implementation. | 1 |
| [`web/accounts/management/commands/__init__.py`](../web/accounts/management/commands/__init__.py) | Python package markers | Makes this directory importable; contains no task feature implementation. | 1 |
| [`web/accounts/management/commands/setup_roles.py`](../web/accounts/management/commands/setup_roles.py) | Authentication and permissions | Management command for role setup. | 1 |
| [`web/accounts/roles.py`](../web/accounts/roles.py) | Authentication and permissions | Staff and Admin permission lists. | 1 |
| [`web/accounts/setup.py`](../web/accounts/setup.py) | Authentication and permissions | Idempotent role/group setup. | 1 |
| [`web/config/__init__.py`](../web/config/__init__.py) | Django configuration | Exposes the Celery application. | 1 |
| [`web/config/celery.py`](../web/config/celery.py) | Django configuration | Celery application setup and task discovery. | 1 / 2 |
| [`web/config/settings.py`](../web/config/settings.py) | Django configuration | Database, login/session, static/media, and scorer settings. | 1 |
| [`web/config/urls.py`](../web/config/urls.py) | Django configuration | Top-level login, admin, core, review, and engine routes. | 1 / all |
| [`web/config/wsgi.py`](../web/config/wsgi.py) | Django configuration | WSGI entry point. | 1 |
| [`web/core/__init__.py`](../web/core/__init__.py) | Python package markers | Makes this directory importable; contains no task feature implementation. | 1 |
| [`web/core/admin.py`](../web/core/admin.py) | Administration and audit | Model admin pages; decisions are read-only. | 1 / 7 |
| [`web/core/apps.py`](../web/core/apps.py) | Django app registration | Registers the core application. | 1 |
| [`web/core/management/__init__.py`](../web/core/management/__init__.py) | Python package markers | Makes this directory importable; contains no task feature implementation. | 1 |
| [`web/core/management/commands/__init__.py`](../web/core/management/commands/__init__.py) | Python package markers | Makes this directory importable; contains no task feature implementation. | 1 |
| [`web/core/migrations/0001_initial.py`](../web/core/migrations/0001_initial.py) | Shared data contract | Initial database migration. | 1 |
| [`web/core/migrations/__init__.py`](../web/core/migrations/__init__.py) | Python package markers | Makes this directory importable; contains no task feature implementation. | 1 |
| [`web/core/models.py`](../web/core/models.py) | Shared data contract | Terms, courses, sections, students, requests, suggestions, and decisions. | 1 / 2–7 |
| [`web/core/urls.py`](../web/core/urls.py) | Reporting and import routes | Home, upload, and template routes; task 5 adds reporting endpoints. | 1 / 3 / 5 |
| [`web/core/views.py`](../web/core/views.py) | Reporting and imports | Basic home counters and generation integration; task 5 adds charts and exports. | 1 / 3 / 5 |
| [`web/engine/__init__.py`](../web/engine/__init__.py) | Python package markers | Makes this directory importable; contains no task feature implementation. | 1 |
| [`web/engine/apps.py`](../web/engine/apps.py) | Django app registration | Registers the engine application. | 1 |
| [`web/engine/scoring.py`](../web/engine/scoring.py) | Scoring and jobs | Fixed scorer interface and scorer selection. | 1 / 2 |
| [`web/engine/stub.py`](../web/engine/stub.py) | Scoring and jobs | Explainable rules for requested sections, conflicts, and room margins (rules-1). | 1 / 2 |
| [`web/engine/tasks.py`](../web/engine/tasks.py) | Scoring and jobs | Background scoring with row locks, deterministic ranks, reasons, and progress. | 1 / 2 |
| [`web/engine/urls.py`](../web/engine/urls.py) | Scoring and jobs | Admin generation POST and session-scoped job-status GET routes. | 1 / 2 |
| [`web/manage.py`](../web/manage.py) | Application entry points | Django command-line entry point. | 1 |
| [`web/pyproject.toml`](../web/pyproject.toml) | Quality and startup checks | Ruff and pytest configuration. | 1 / all |
| [`web/requirements-dev.txt`](../web/requirements-dev.txt) | Dependencies | Runtime plus test/lint dependencies. | 1 |
| [`web/requirements-ml.txt`](../web/requirements-ml.txt) | Dependencies | Worker dependencies; no trained model is installed yet. | 1 / 2 |
| [`web/requirements.txt`](../web/requirements.txt) | Dependencies | Runtime packages. | 1 |
| [`web/review/__init__.py`](../web/review/__init__.py) | Python package markers | Makes this directory importable; contains no task feature implementation. | 1 |
| [`web/review/apps.py`](../web/review/apps.py) | Django app registration | Registers the review application. | 1 |
| [`web/review/urls.py`](../web/review/urls.py) | Request review | Queue, request detail and decision routes. | 1 / 6 / 7 |
| [`web/review/views.py`](../web/review/views.py) | Request review | Queue with course/status/error-type/class filters, pseudonym search, sorting, paging and HTMX fragments; request detail with HTMX preview; POST-only decide view. | 1 / 6 / 7 |
| [`web/review/decisions.py`](../web/review/decisions.py) | Request review | Section options with clash minutes, weekly preview, and the approve/revise/reject rules that write the audit log. | 7 |
| [`web/static/css/capsis.css`](../web/static/css/capsis.css) | Shared interface | Shared application styling. | 1 / all |
| [`web/templates/base.html`](../web/templates/base.html) | Shared interface | Navigation and shared page structure. | 1 / all |
| [`web/templates/core/home.html`](../web/templates/core/home.html) | Reporting interface | Home counters and Admin generation controls; task 5 expands the dashboard. | 1 / 5 |
| [`web/login_page/templates/registration/login.html`](../web/login_page/templates/registration/login.html) | Authentication interface | Login form. | 1 |
| [`web/templates/review/queue.html`](../web/templates/review/queue.html) | Review interface | Queue page with the HTMX filter bar and search; rows open the review screen. | 1 / 6 |
| [`web/templates/review/partials/queue_results.html`](../web/templates/review/partials/queue_results.html) | Review interface | HTMX fragment: result count, table with status badges, and pagination. | 6 |
| [`web/templates/review/partials/sort_header.html`](../web/templates/review/partials/sort_header.html) | Review interface | Sortable column header that keeps the active filters. | 6 |
| [`web/templates/review/detail.html`](../web/templates/review/detail.html) | Review interface | Request detail, ranked sections, weekly preview, decision form and per-request audit log. | 7 |
| [`web/templates/review/partials/week_preview.html`](../web/templates/review/partials/week_preview.html) | Review interface | Weekly grid: current sections grey, proposed highlighted, clashes red. | 7 |
| [`web/templates/review/partials/decision_actions.html`](../web/templates/review/partials/decision_actions.html) | Review interface | Approve, revise and reject buttons for the selected section. | 7 |
| [`web/templates/review/partials/decision_panel.html`](../web/templates/review/partials/decision_panel.html) | Review interface | HTMX response: preview plus out-of-band buttons. | 7 |
| [`web/tests/__init__.py`](../web/tests/__init__.py) | Python package markers | Makes this directory importable; contains no task feature implementation. | 1 |
| [`web/tests/conftest.py`](../web/tests/conftest.py) | Tests and synthetic fixtures | Small synthetic fixtures for tests, separate from the demo generator. | 1 / all |
| [`web/tests/test_foundation.py`](../web/tests/test_foundation.py) | Tests and synthetic fixtures | Foundation tests for roles, access, pages, overlaps, and scoring-job storage. | 1 |
| [`web/engine/forms.py`](../web/engine/forms.py) | Scoring and jobs | Validates generation term selection. | 2 |
| [`web/engine/views.py`](../web/engine/views.py) | Scoring and jobs | Admin generation, scoped status, recovery, and inline mode. | 2 |
| [`web/templates/engine/generate.html`](../web/templates/engine/generate.html) | Scoring interface | Generation form with CSRF and duplicate-click protection. | 2 |
| [`web/templates/engine/progress.html`](../web/templates/engine/progress.html) | Scoring interface | One-second polling, progress bar, and error recovery. | 2 |
| [`web/templates/engine/suggestions.html`](../web/templates/engine/suggestions.html) | Review interface | Ranked sections and explanations. | 2 / 6 / 7 |
| [`web/tests/test_suggestions.py`](../web/tests/test_suggestions.py) | Tests and synthetic fixtures | Scoring, authorization, CSRF, progress, and recovery tests. | 2 |
| [`web/scripts/verify_suggestions.py`](../web/scripts/verify_suggestions.py) | Full-stack verification | Temporary synthetic HTTP/Celery verification, distinct from demo generation. | 2 |
| [`docs/tasks/sprint-2/02-suggestion-engine/preview.png`](../docs/tasks/sprint-2/02-suggestion-engine/preview.png) | Task preview | Synthetic ranking screenshot. | 2 |
| [`web/core/forms.py`](../web/core/forms.py) | Data import and validation | Term, dataset and file form. | 3 |
| [`web/core/imports.py`](../web/core/imports.py) | Data import and validation | CSV/XLSX parsing, normalization, row validation, atomic save. | 3 |
| [`web/core/upload_views.py`](../web/core/upload_views.py) | Data import and validation | Admin preview, confirmation, and template downloads. | 3 |
| [`web/templates/core/upload.html`](../web/templates/core/upload.html) | Data import interface | Upload form, normalized preview and original row errors. | 3 |
| [`web/tests/test_uploads.py`](../web/tests/test_uploads.py) | Tests and synthetic fixtures | Parser, permissions, sessions, duplicates and transaction tests. | 3 |
| [`web/tests/test_review_queue.py`](../web/tests/test_review_queue.py) | Tests and synthetic fixtures | Queue filters, search, sorting, paging, HTMX fragments, shareable URLs and access. | 6 |
| [`web/tests/test_review_decisions.py`](../web/tests/test_review_decisions.py) | Tests and synthetic fixtures | Detail, preview, approve/revise/reject, clash blocking, audit records, permissions and CSRF. | 7 |
| [`web/scripts/verify_uploads.py`](../web/scripts/verify_uploads.py) | Full-stack verification | Temporary synthetic real HTTP import smoke check. | 3 |
| [`web/core/management/commands/seed_demo.py`](../web/core/management/commands/seed_demo.py) | Demo data and fixtures | `seed_demo` command: a real semester's timetable plus synthetic students, requests and demo users. | 4 |
| [`web/core/management/commands/_demo_terms.py`](../web/core/management/commands/_demo_terms.py) | Demo data and fixtures | Generated real EECE timetables (courses, CRNs, times, rooms, caps) for four semesters. | 4 |
| [`web/tests/test_seed_demo.py`](../web/tests/test_seed_demo.py) | Tests and synthetic fixtures | Timetable copy, request mix, demo users, repeat-run and per-term tests. | 4 |
| [`docs/tasks/sprint-2/03-data-import/preview.png`](../docs/tasks/sprint-2/03-data-import/preview.png) | Task preview | Synthetic import preview screenshot. | 3 |

## Task records and documentation

| Folder or file | Category |
|---|---|
| [docs/README.md](README.md) | Documentation entry point and category guide |
| [docs/file-map.md](file-map.md) | Complete source/configuration inventory |
| [docs/tasks/sprint-2/README.md](tasks/sprint-2/README.md) | Task, owner, branch, and status directory |
| [docs/tasks/sprint-2/01-foundation/README.md](tasks/sprint-2/01-foundation/README.md) | Task 1: Platform and shared foundation |
| [docs/tasks/sprint-2/02-suggestion-engine/README.md](tasks/sprint-2/02-suggestion-engine/README.md) | Task 2: Scoring and background jobs |
| [docs/tasks/sprint-2/03-data-import/README.md](tasks/sprint-2/03-data-import/README.md) | Task 3: Data import and validation |
| [docs/tasks/sprint-2/04-demo-data/README.md](tasks/sprint-2/04-demo-data/README.md) | Task 4: Demo data and fixtures |
| [docs/tasks/sprint-2/05-dashboard/README.md](tasks/sprint-2/05-dashboard/README.md) | Task 5: Reporting and exports |
| [docs/tasks/sprint-2/06-review-queue/README.md](tasks/sprint-2/06-review-queue/README.md) | Task 6: Review list and navigation |
| [docs/tasks/sprint-2/07-review-decisions/README.md](tasks/sprint-2/07-review-decisions/README.md) | Task 7: Request decisions and audit trail |

## Pipeline and model environment

| Path | Purpose |
|---|---|
| `setup_test_env.ps1`, `setup_test_env.sh` | Shared web/pipeline/baseline setup; optional CPU or CUDA GNN tools; tests only, no final evaluation. |
| `requirements-dev.txt` | Web and baseline development dependencies. |
| `scripts/dev.ps1` | Start the local server or run individual test suites and GNN checks. |
| `pipeline/capsis_data/`, `pipeline/tests/` | Pseudonymization, normalization and training-table construction; synthetic unit tests. Merged in PR #31. |
| `model/environment.yml`, `model/requirements*.txt` | Conda and pip specifications for the GNN and existing baseline. |
| `model/src/config.py` | GNN paths, locked test term and hyperparameters. |
| `model/scripts/check_env.py` | Library imports, autograd, toy heterogeneous GraphSAGE and CBC solver checks; optional clean-file presence check. |
| `model/capsis_model/`, `model/tests/`, `model/BASELINE.md` | Existing CatBoost/rule scoring, SciPy optimizer, development evaluation, tests and historical results. |
| `model/capsis_model/feasibility/` | Feasibility rules engine R1–R12 (SCRUM-50): one function per rule, `feasibility.yaml` modes and limits, clean-table adapter, `V_acad` checker; tested in `model/tests/test_feasibility.py`. |

## Shared-file coordination

- Tasks 3 and 5 share core views and routes. Keep upload and reporting functions separate and sync with main before review.
- Tasks 6 and 7 share review views, routes, and templates. Queue behavior belongs to Task 6; individual request decisions belong to Task 7.
- The data model, permission decorator, scorer interface, and shared layout are Task 1 contracts used by later tasks.
- Add new files to this map and the relevant task page. Do not copy shared models or migrations into separate task folders.

## Shared web interface (SCRUM-25)

- `web/static/js/interface.js`: submit feedback and HTMX error recovery.
- `web/core/forms.py`: accessible upload widgets and error relationships.
- `web/tests/test_interface.py`: safe login errors, role-aware empty state and upload accessibility.
- `docs/tasks/sprint-2/08-web-ui/README.md`: shared layout and responsive verification. The standalone login remains owned by `web/login_page/`.

## Upload history (SCRUM-26)

`web/core/import_history.py` defines aggregate receipts and atomic confirmation; `import_history_views.py` serves Admin-only history and detail pages. Templates live in `web/templates/core/import_history*.html` and regression coverage in `web/tests/test_import_history.py`. See [task 9](tasks/sprint-2/09-upload-history/README.md).

## Browser workflow checks (SCRUM-27)

`web/scripts/verify_workflow.py` orchestrates unique synthetic fixtures, downloaded CSV/XLSX validation and persisted-state checks in `workflow_fixture.py`, with the real Playwright journey in `workflow_browser.mjs`. Pinned tooling is in `web/browser/`; CI runs the full Admin/Staff journey, charts, term filtering, exports and audit checks in the Docker smoke job. See [task 10](tasks/sprint-2/10-web-workflow-tests/README.md) for commands and synthetic desktop/mobile evidence.

## Reporting and exports (SCRUM-22)

`web/core/reporting.py` serves the term-filtered overview and CSV/XLSX exports; `reporting_models.py` records metadata-only export logs. Dashboard assets are local in `web/static/{css,js,vendor}/`, and `web/tests/test_dashboard.py` verifies aggregate values, formats, scopes and permissions. See [task 5](tasks/sprint-2/05-dashboard/README.md).

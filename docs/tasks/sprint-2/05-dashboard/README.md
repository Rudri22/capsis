# Task 5: Overview dashboard and audited exports (SCRUM-22)

Owner: Karen. Branch: `karen-sprint-2-task-5`. Status: Done.
Merged in [PR #40](https://github.com/Rudri22/capsis/pull/40); lint, PostgreSQL tests, model checks and Docker checks passed on the final commit.
Implementation completed here to unblock SCRUM-27's full workflow coverage, at Rudy's request.

## Behavior

Staff and Admin see metric cards, term selection, and locally served Chart.js charts for requests by course, error type and current status grouped by submission date. The daily chart describes submission cohorts; it does not reconstruct historical status snapshots. Accessible data tables are available below each chart, and reduced-motion preferences are respected.

CSV and Excel downloads are scoped to an explicitly selected term and include pseudonym, course, error, requested/granted section, current status and latest decision (actor, timestamp, reason). Downloads require `core.export_data`; overview requires `core.view_request`. Invalid or missing term/format inputs cannot produce an unfiltered download.

Each successful export records actor, timestamp, term, format and row count in a read-only audit log. Exported rows/files are not retained in that log. CSV formulas are escaped and XLSX text cells remain literal. The response is built and its log saved in one transaction; request rows are locked during export so staff decisions and request status remain consistent. Empty exports contain headers and are logged with zero rows.

## Files

- `web/core/reporting.py`: selected-term reporting, aggregates, CSV/XLSX generation and audit hook.
- `web/core/reporting_models.py`, `core/migrations/0003_export_log.py`: metadata-only export audit.
- `web/core/urls.py`, `core/views.py`: overview/home routes and compatibility import.
- `web/templates/core/home.html`, `static/css/dashboard.css`, `static/js/dashboard.js`: responsive dashboard, local charts and fallback tables.
- `web/static/vendor/`: pinned Chart.js 4.4.8 and MIT license/provenance.
- `web/core/admin.py`, `accounts/roles.py`: read-only Admin log access.
- `web/tests/test_dashboard.py`: term isolation, aggregate values/time zone, role checks, CSV/XLSX content, formula literals, empty and invalid requests, and logging failure.

## Verification

From `web/`: `python -m pytest`, `ruff check .`, `python manage.py check`, `python manage.py makemigrations --check --dry-run`.
Local result: 182 passed, one PostgreSQL-only upload-history concurrency test skipped. PostgreSQL and Docker checks run in CI.
The screenshot uses existing synthetic `seed_demo` aggregates; no real student data is displayed. Full browser chart/term/export coverage is added separately under SCRUM-27.

## Demo

1. As Staff or Admin, choose a term and Apply term; verify all cards/charts change together.
2. Expand the tables to inspect the exact chart counts.
3. Export CSV and Excel; inspect current decisions and granted sections.
4. As Admin, inspect read-only Export logs in Django admin.
5. Choose an empty term: clear empty state and header-only exports.

![Synthetic dashboard aggregates](reporting-charts.png)

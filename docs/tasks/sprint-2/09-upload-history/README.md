# Task 9: Upload history (SCRUM-26)

Owner: Rudy. Branch: `rudy-sprint-2-task-9`. Status: Done; merged in [PR #35](https://github.com/Rudri22/capsis/pull/35).

Confirmed imports create an aggregate receipt with actor, timestamp, term, dataset type, imported count and skipped repeat-submission count. Upload data links to the newest-first history page; filters and pagination preserve the selected term and dataset. The success message links to the receipt. There are no delete/re-import controls, and Django admin is read-only.

## Files

- `web/core/import_history.py`: receipt model and transactional confirmation service; term row lock and unique confirmation digest prevent concurrent replay.
- `web/core/import_history_views.py`: Admin-only list and detail endpoints.
- `web/core/migrations/0002_import_history.py`: new receipt table, protected actor/term references.
- `web/core/upload_views.py`: small confirmation hook and linked summary.
- `web/templates/core/import_history*.html`: independent screen styling and receipt view.
- `web/tests/test_import_history.py`: success, replay, skipped submissions, privacy, filters, permissions, rollback and PostgreSQL concurrency.
- `web/scripts/verify_uploads.py`: cleans up only the HTTP check's own synthetic receipts.

No upload file, row content, pseudonym, student ID or name is saved in the receipt. Existing imported rows and receipts are committed in one database transaction.

## Verification

From `web/`: `python -m pytest`, `ruff check .`, `python manage.py check`, and `python manage.py makemigrations --check --dry-run`.
Local SQLite: 166 passed, one PostgreSQL-only concurrency test skipped. CI runs that test on PostgreSQL.
Browser review: Admin login, populated history and receipt detail using a separately created synthetic section import; no demo generator or student data required.

## Demo checklist

1. As Admin, upload a sections CSV, preview and confirm it. Follow the success message to the receipt.
2. Import requests with a repeated submission and verify imported/skipped counts.
3. Filter history by term and dataset; verify newest-first pagination.
4. Replay confirmation or upload an invalid file: no additional success receipt.
5. As Staff, the list, receipt and upload endpoints return 403.

![Synthetic import receipt](receipt-mobile.png)

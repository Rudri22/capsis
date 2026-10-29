# Task 3: Upload and validate request data

**Category:** Data import and validation

**Owner:** Rudy

**Status:** Done; [PR #6](https://github.com/Rudri22/capsis/pull/6) merged with passing CI. Rechecked in the 29 October 2026 Jira audit.

**Jira:** [SCRUM-20](https://gapsters.atlassian.net/browse/SCRUM-20)

**Branch:** [rudy-sprint-2-task-3](https://github.com/Rudri22/capsis/tree/rudy-sprint-2-task-3)

## Implemented files

| File | Purpose |
|---|---|
| [core/forms.py](../../../../web/core/forms.py) | Term, dataset and file selection. |
| [core/imports.py](../../../../web/core/imports.py) | Bounded CSV/XLSX parsing, normalization, per-row checks and atomic persistence. |
| [core/upload_views.py](../../../../web/core/upload_views.py) | Permission-protected preview, session-bound confirmation and template downloads. |
| [core/urls.py](../../../../web/core/urls.py) | Upload and template routes, separate from reporting views. |
| [templates/core/upload.html](../../../../web/templates/core/upload.html) | Upload, normalized preview, original invalid rows and error display. |
| [templates/base.html](../../../../web/templates/base.html) | Permission-aware Upload data navigation. |
| [tests/test_uploads.py](../../../../web/tests/test_uploads.py) | Parser, permissions, preview, validation, duplicate, expiry and rollback tests. |
| [scripts/verify_uploads.py](../../../../web/scripts/verify_uploads.py) | Real HTTP/CSRF/session/database verification with temporary synthetic records. |
| [CI workflow](../../../../.github/workflows/ci.yml) | Runs the upload HTTP check in the Docker stack. |

Shared contracts: [models](../../../../web/core/models.py) and the [permission decorator](../../../../web/accounts/decorators.py). No migration is needed.

## Behavior and normalization

Admins open **Upload data**, download a template for an existing term, upload sections first,
then requests. Both UTF-8 CSV and one-sheet XLSX are supported. Each file is limited to
2 MB and 1,000 data rows; expanded workbooks are bounded. Unknown columns and formulas
are rejected. Files are read without executing formulas and are not retained.

The preview shows every nonblank row, normalized values and field errors. Invalid rows also
expose their original values. No domain records are created before **Confirm import**.
The confirmation token belongs to the initiating session and expires after 15 minutes.
Confirmation revalidates current database state and saves the entire file in one transaction.
Existing sections/requests are rejected, preserving suggestions and reviewed decisions.

Rules follow the relevant cleaning/encoding rules in the SCRUM-8 attached preprocessing plan:

- Whitespace, including non-breaking spaces, is trimmed/collapsed. Courses use `SUBJECT 123A`.
  Slash-separated cross-listings use the first code as canonical and retain the other codes
  in `Course.cross_listed_as`; use that same canonical code in request files.
- `09:30`, `9:30 AM`, `930` and Excel time cells become minutes since midnight.
  Days use `MTWRFS`, with `R` for Thursday. Unknown schedules remain null; reversed or
  incomplete times fail validation. Blank/TBA capacities remain null, never zero.
- `FR/SO/JR/SR/PG` map to `E1/E2/E3/E4/GR`; `PhD` maps to level 6.
- Repeated requests in a file keep the latest submission timestamp. Superseded rows are
  explicitly shown as skipped. Conflicting student profiles or existing requests fail validation.
- Submission timestamps use ISO date/time; an omitted timezone means Asia/Beirut.
- Request files accept prepared `S-` pseudonyms only. Names, student IDs, free-text petitions,
  enrollment and decision outcomes are outside these template schemas. Upstream raw-file
  anonymization/vault management and model feature generation remain separate work.

Templates include synthetic examples. The section term must match the term selected on the
upload form. A requested CRN, when present, must belong to that course and term. Missing
requested CRNs mean any section; no section is silently guessed.

## Verification and review

- [x] Admin-only upload, template download and CSRF enforcement.
- [x] Preview-before-save, row errors and normalization.
- [x] Downloaded CSV/XLSX templates create rows after confirmation.
- [x] Atomic rollback, stale preview, session binding and repeat submission checks.
- [x] Local suite: 66 tests; Ruff, system checks and migration checks pass.
- [x] Real HTTP upload smoke passes locally; wired into Docker CI.
- [ ] GitHub CI passes on the pull request.
- [ ] Rudy reviews and merges; only then move Jira to Done.

Manual check: create a synthetic term in Admin, download its Sections template, preview and
confirm it, then do the same with Requests. Change a time/CRN to an invalid value and verify
the error appears with no Confirm button and no partial import.

Docker check: `docker compose exec -T web python scripts/verify_uploads.py`. The script logs
in over HTTP, downloads templates, previews and saves CSV/XLSX data, rejects a bad row,
and removes only the unique synthetic records it created.

![Synthetic upload preview](preview.png)

## Shared-file coordination

Task 5 retains ownership of dashboard charts and exports in core/views.py; upload endpoints
live separately in core/upload_views.py. Tasks 4, 6 and 7 use the existing shared models.
Keep this record and branch after completion.

[Back to Sprint 2](../README.md) · [Complete file map](../../../file-map.md)

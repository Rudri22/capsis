# Task 6: Build the request review queue

**Category:** Review list and navigation  
**Owner:** Jad  
**Status:** Done; [PR #12](https://github.com/Rudri22/capsis/pull/12) merged with passing CI. Filters, HTMX responses, sorting, pagination and permissions rechecked on 29 October 2026.  
**Jira:** [SCRUM-23](https://gapsters.atlassian.net/browse/SCRUM-23)  
**Branch:** [`jad-sprint-2-task-6`](https://github.com/Rudri22/capsis/tree/jad-sprint-2-task-6)

## Files

| File | Purpose |
|---|---|
| [`web/review/views.py`](../../../../web/review/views.py) | Queue view: filters, pseudonym search, sorting, 25-row pages, HTMX fragment and `HX-Push-Url`. |
| [`web/review/urls.py`](../../../../web/review/urls.py) | Queue route (unchanged). |
| [`web/templates/review/queue.html`](../../../../web/templates/review/queue.html) | Full page with the filter bar; row-click script. |
| [`web/templates/review/partials/queue_results.html`](../../../../web/templates/review/partials/queue_results.html) | Results fragment swapped by HTMX: count, table, status badges, pagination. |
| [`web/templates/review/partials/sort_header.html`](../../../../web/templates/review/partials/sort_header.html) | Sortable column header. |
| [`web/static/css/capsis.css`](../../../../web/static/css/capsis.css) | Row-link cursor and header hover styles. |
| [`web/tests/test_review_queue.py`](../../../../web/tests/test_review_queue.py) | 30 tests for filters, search, sorting, paging, HTMX and access. |
| [`web/accounts/decorators.py`](../../../../web/accounts/decorators.py) | Shared permission checks (unchanged; queue still requires `core.view_request`). |

## How it works

- Filters: course, status, error type and class (`student.class_code`), plus a case-insensitive pseudonym search (300 ms debounce). Unknown values are ignored.
- HTMX requests return only `partials/queue_results.html`; the response's `HX-Push-Url` header puts the cleaned filters in the address bar, so a copied URL reopens the same view as a full page.
- Sorting by student, course, status or submitted time (click a header again to reverse); filters are kept when sorting or paging, and a new filter returns to page 1.
- Rows link to the Task 7 review screen automatically once the `review:detail` route exists; until then they are not links, so nothing points to a 404.
- No model changes and no migration.

## Completion criteria

- [x] HTMX filters, search, and pagination operate on the queue.
- [x] Results respect the filters specified in Jira.
- [x] The queue remains permission-protected.
- [x] Tests cover filtering, searching, paging, and unauthorized access.

## Shared files and boundaries

The foundation queue is a scaffold. Task 6 owns list behavior; coordinate shared review routes and templates with Jad's Task 7.

## Completion evidence

- Pull request: [#12](https://github.com/Rudri22/capsis/pull/12) (merge pending review).
- CI: lint, test and docker-smoke green on PR #12.
- Screenshots (synthetic demo data, local run):
  - [Queue, top](evidence/1-queue-top.png) · [Pagination](evidence/2-queue-pagination.png)
  - [Filtered by course and class, URL keeps filters](evidence/3-filtered-course-class.png)
  - [Pseudonym search](evidence/4-search-pseudonym.png)
- Try it: log in as Staff, open **Review queue**, change any filter or type part of a pseudonym; the table updates without a page reload and the address bar keeps the filters.
- Tests: `cd web && pytest tests/test_review_queue.py`

[Back to Sprint 2](../README.md) · [Complete file map](../../../file-map.md)

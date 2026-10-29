# Task 8: Polish the shared web UI

**Owner:** Rudy

**Category:** Shared web interface and accessibility

**Status:** Original implementation merged in [PR #8](https://github.com/Rudri22/capsis/pull/8). Done after the 29 October navigation correction passes CI and merges; Jira is the live workflow record.

**Jira:** [SCRUM-25](https://gapsters.atlassian.net/browse/SCRUM-25)

**Branch:** `rudy-sprint-2-task-8`

## Scope and independence

This task builds on the existing main branch. It can be completed without Tasks 4–7, 9 or 10.
It polishes the shared shell, login, existing overview/generation controls and upload workflow.
Dashboard charts, queue features, review decisions and import history belong to their own tasks.

## Files and behavior

| File | Purpose |
|---|---|
| [base.html](../../../../web/templates/base.html) | Responsive role-aware navigation, current-page state, skip link, feedback region and assets. |
| [capsis.css](../../../../web/static/css/capsis.css) | Shared palette, spacing, cards, controls, keyboard focus, mobile layout and reduced motion. |
| [interface.js](../../../../web/static/js/interface.js) | Submit feedback, back-navigation button recovery and readable HTMX transport errors. |
| [Login page app](../../../../web/login_page/README.md) | The standalone login is owned by its own app; shared templates must not override it. |
| [home.html](../../../../web/templates/core/home.html) | Existing overview styling and role-appropriate empty-state next steps. |
| [generate.html](../../../../web/templates/engine/generate.html) | Responsive generation controls and immediate starting feedback. |
| [progress.html](../../../../web/templates/engine/progress.html) | Accessible processing/error state with a retry route. |
| [upload.html](../../../../web/templates/core/upload.html) | Template/download cards, labeled fields, validation feedback and keyboard-scrollable preview. |
| [forms.py](../../../../web/core/forms.py) | Upload widget styling, file-type hints and explicit field/error relationships. |
| [test_interface.py](../../../../web/tests/test_interface.py) | Error accessibility, safe login errors and Staff empty-state regressions. |

All current routes, permissions, validation, persistence and scoring behavior remain in place.
No database migration or new dependency is introduced. Without the feedback JavaScript,
normal form submission still works; server-side checks remain authoritative.

## Verification

- Original local suite: 74 tests passed. The 29 October audit reran the current full web suite: 183 passed, one PostgreSQL-only concurrency test skipped locally and covered in CI.
- Ruff, Django system checks and migration checks pass.
- Real HTTP CSV/XLSX upload smoke passes using unique temporary synthetic records.
- Browser: login, mobile navigation, section/request template preview and confirmation,
  suggestion generation, active-page navigation and keyboard focus checked.
- Layouts checked at 375px, 768px and 1280px. Document width does not exceed viewport width;
  the preview table scrolls inside its labeled keyboard-focusable region on narrow screens.
- Original PR #8 passed CI and merged. The follow-up fixes Overview's active navigation on both `/` and `/overview/`, with an assertion for each route. Its final CI and merge are required before closing SCRUM-25.

Manual check: sign in, use Tab and Shift+Tab to reach the skip link and controls, open the
mobile menu, upload synthetic templates, inspect errors and preview, confirm, then generate
suggestions. Verify loading/success feedback and retry guidance. Inspect all three widths.

## Screenshots

![Desktop upload and preview](upload-desktop.png)

![Mobile login](login-mobile.png)

![Mobile upload and preview](upload-mobile.png)

Keep this task record and branch after merge. Move Jira to Done only after Rudy merges the PR.

[Sprint 2 directory](../README.md) · [File map](../../../file-map.md)

### Integration review

Removed the obsolete shared registration/login.html override so the standalone login remains authoritative. Its existing safe error and username-retention checks remain covered by the interface regression tests. The earlier mobile-login screenshot is historical; the current login work is in PR #10.

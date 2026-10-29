# Jira completion audit — 29 October 2026

Scope: all 37 visible issues in project SCRUM, including epics, the unscoped subtask, completed research, every In Review issue and the Sprint 3 draft. The Jira search returned its final page. Requirements and existing review comments were compared with source, merged PRs and CI. No open GitHub PR remained at the start of this audit.

The historical research verdicts below rely on the existing Jira review records and submitted-document summaries. This audit did not independently download or verify the contents of the research attachments. Known carry-overs remain open under their Sprint 3 tickets; historical research Done states do not certify department approvals or production-ready model/rules behavior.

## Research and foundation

| Issue | Verdict / evidence |
|---|---|
| SCRUM-4 | Leave To Do. Empty description and generic “Subtask 2.1”; no acceptance criteria or deliverable to verify. |
| SCRUM-5 | Research epic ready for Done based on the accepted Sprint 1 decision record in SCRUM-15 and completed research children. Carry-overs remain tracked separately. |
| SCRUM-6 | Retain Done. Existing review accepted the inventory/dictionary; missing department sources are tracked by SCRUM-39. Attachment completeness was not independently rechecked. |
| SCRUM-7 | Retain Done. Recorded label definition, counts, exclusions and review. Department ambiguities/reference-file reconciliation remain under SCRUM-34. |
| SCRUM-8 | Retain historical Done with carry-over. Prior review explicitly found dictionary reconciliation and Karen's feature sign-off missing; SCRUM-31 owns those unresolved requirements. |
| SCRUM-9 | Retain Done. Recorded CatBoost/classification and hybrid model decision accepted in the research review. |
| SCRUM-10 | Retain historical Done with carry-over. Evaluation-spec revisions and authoritative priority weights remain under SCRUM-36. Current baseline weights are provisional. |
| SCRUM-11 | Retain Done. Recorded optimizer choice and formulation accepted; operational limits/weights are still department follow-ups. |
| SCRUM-12 | Retain Done. Existing architecture review and decision record; diagrams were not independently re-opened in this audit. |
| SCRUM-13 | Retain Done for the written rule specification, not implementation. R1–R12 implementation is SCRUM-37. |
| SCRUM-14 | Retain historical Done with carry-over. Stack is chosen; written hosting confirmation remains unverified under SCRUM-32. |
| SCRUM-15 | Retain Done. Existing review accepts recorded decisions and named owners for open questions; meeting/attachment limitations remain recorded on Jira. |
| SCRUM-16 | Retain Done. Accepted graph-model research and hybrid decision; this is not evidence that a trained GNN is complete. |

## Sprint 2 implementation review

| Issue | Verdict / evidence |
|---|---|
| SCRUM-17 | Epic ready for Done only after SCRUM-25's correction merges and every child is Done. Scope is the demo-data web MVP with placeholder scoring. |
| SCRUM-18 | Retain Done. Foundation PRs #2/#3; current Docker CI covers startup, HTTP login and Celery. |
| SCRUM-19 | Retain Done. PR #5, current scorer tests and full browser generation/decision checks. |
| SCRUM-20 | Retain Done. PR #6, upload tests and real HTTP CSV/XLSX checks; corrected stale task documentation. |
| SCRUM-21 | Review passed; changed In Review → Done. PR #11 merged with passing CI. Current tests verify timetable, synthetic students, schedules, request mix, roles, repeat/reset behavior and overview/queue. More real timetable sections than the approximate task example are an explicitly documented PR variation. |
| SCRUM-22 | Retain Done. PR #40; term charts, permission checks, literal CSV/XLSX downloads and export audit. |
| SCRUM-23 | Review passed; changed In Review → Done. PR #12 merged with passing CI. Current tests verify combined filters/search, sorting, pagination, HTMX fragments/history URLs and access. Source links queue rows to the implemented detail route. |
| SCRUM-24 | Review passed; changed To Do → Done. PR #30 merged with passing CI. Source/tests cover permission enforcement, clash blocking, preview changes, transactional decisions and immutable audit; the full browser journey verifies approve/revise/reject persistence. |
| SCRUM-25 | PR #8 already merged. Found and corrected active navigation on `/overview/` as well as `/`; regression assertions cover both. Close only after this follow-up passes CI and merges. Recent login review #39 checked both stages and 320/375/768/1440px layouts. |
| SCRUM-26 | Retain Done. PR #35; Admin-only import receipts/history, including PostgreSQL concurrency coverage in CI. |
| SCRUM-27 | Retain Done. PRs #36/#41; full local and Docker browser journeys cover imports, suggestions, role boundaries, decisions, charts, empty-term filtering, four actual downloads and four export logs. |

## Sprint 3 — do not close on code presence alone

| Issue | Remaining acceptance gap |
|---|---|
| SCRUM-28 | Keep open. Epic requires a validated full raw → feasible options → features → labels pipeline and ≥95% staff-choice coverage on both springs. The complete rules engine/coverage evidence is absent. |
| SCRUM-29 | Keep open. Term adapters, HMAC pseudonyms, encrypted vault and a CLI exist in PR #31. No attached two-spring inventory reconciliation/run report or end-to-end raw-ID output test was found. Existing pipeline tests exercise normalizers and decision decoding. |
| SCRUM-30 | Keep open. Cleaning/decision-decoding code exists, but all 32 inventory problem dispositions, output schema/join validation and reconciled per-spring outcome reports are not demonstrated. Post-decision data separation also needs acceptance against the precise ticket contract. |
| SCRUM-31 | Keep open. Feature code exists in `model/capsis_model/features.py`; the 117-field treatment map, Karen's written sign-off and the specified joined feature-table evidence are missing. |
| SCRUM-32 | Keep open. No written data-use approval/dated pending plan plus confirmed department hosting constraints was found in Jira evidence. Docker working locally is not hosting approval. |
| SCRUM-33 | Keep open. No Sprint 3 meeting record, all-ticket verdicts, training go/no-go with blocker owners or approved Sprint 4 draft was found. |
| SCRUM-34 | Keep open. Label code exists, but comparison against SCRUM-7 counts and dated OQ11/OQ12 follow-up are missing. The current builder additionally infers choices from schedules/overrides; this difference from the staff-note reference needs explicit reconciliation. |
| SCRUM-35 | Keep open. Graph-derived feature functions exist; request-time provenance, written formulas, per-spring keyed output and sanity plots are not fully demonstrated. Clash features depend on pipeline inputs that include final student schedules, so excluding named leakage columns alone does not prove request-time validity. |
| SCRUM-36 | Keep open. Synthetic-tested baseline/metrics exist, but authoritative priority weights/spec-v2 acceptance remain missing. `model/BASELINE.md` documents provisional weights and `V_acad` is not computed. No locked-term evaluation was run in this audit. |
| SCRUM-37 | Keep open. No complete R1–R12 engine, per-rule configurable hard/warn/off YAML or pass/fail tests for every rule was found. Web clash checks do not fulfill this pipeline contract. |
| SCRUM-38 | Keep open. Existing candidate generation is not the complete five-option-type, R1–R12-filtered generator. No ≥95% staff-choice coverage report with explained misses for both springs was found. |
| SCRUM-39 | Keep open. No supplied department data or dated item-by-item follow-ups for OQ4–OQ10 were found. |
| SCRUM-40 | Keep open. CI runs existing unit tests, but the committed ~20-request full raw pipeline fixture, privacy/join/leakage end-to-end assertions and both-spring run summary are missing. |

## Verification

- Current web suite: 183 passed, one PostgreSQL-only concurrency case skipped on local SQLite; Ruff and migration checks passed. PostgreSQL coverage runs in CI.
- Pipeline synthetic/unit tests: 67 passed. Model synthetic tests: 12 passed. No real student records were printed, no new real-data run was performed and the locked final term was not evaluated.
- Current full browser journey previously passed during PR #39 review, including four downloads and persisted decision/export audits. This follow-up's Docker CI reruns it against the final navigation fix.
- Task branches and historical evidence are preserved. Jira transitions to Done occur only after the supporting implementation has merged; this document's SCRUM-25/SCRUM-17 closeout is conditional until that merge succeeds.

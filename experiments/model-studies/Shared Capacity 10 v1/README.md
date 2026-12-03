# Shared Capacity 10 v1 — trained candidate

**Recommendation: retain the current website tree with the corrected shared-capacity allocator.**
The retrained candidate is saved here for review and is not the website's default.
The agreed comparison order is course access, section balance, department work,
then historical matching. It has a very small room-balance gain, but fewer course
offers, more staff reviews, and lower Fall department agreement. No department reviews or registrations were changed.

| Measure | Current tree | Retrained candidate |
|---|---:|---:|
| Grouped validation accuracy (930 requests) | 67.53% (628) | 70.54% (656) |
| Grouped balanced accuracy | 54.20% | 60.21% |
| Fall tree category agreement | 67.55% (127/188) | 58.51% (110/188) |
| Course offers or existing-registration confirmations | 161 | 158 |
| New seat suggestions | 153 | 150 |
| Unresolved staff reviews | 27 | 30 |
| Exact department CRN matches | 111 | 103 |
| Same course-grant outcome as department | 158/188 | 155/188 |
| Section-count distance from department (lower is closer) | 108 | 111 |
| Mean projected physical room-fill spread (lower is more even) | 28.35 pp | 28.04 pp |
| Additional physical capacity violations | 0 | 0 |

The 0.31 percentage-point room-spread improvement is small. The allocator comparison
uses the user's current shared physical capacity policy for **both** trees. Eight
existing registrations are confirmations in each result. Staff-review totals exclude
those confirmations. Department section-count distance is an absolute count distance
and includes differences in accepted totals; it is not accuracy or a standalone
balance measure. The room-fill metric averages each course's fullest-to-emptiest
limiting physical-group occupancy gap and is comparable only within this run.
Older Model Choice reports used different capacity/timetable assumptions.

## What was rebuilt

The ten-input contract and fixed recipe are retained: depth 5, minimum leaf 5,
seed 0, no class weighting, and a 0.70 new-section threshold. Three derived inputs
are rebuilt from full shared room/time inventory: requested-section vacancies,
course demand minus feasible shared vacancies, and combined course requests per
published seat. Cross-listed registration codes share course-level demand; all
room users, including non-requesting courses, remain in occupancy constraints.
Every lecture/lab limit is checked; unknown facts stay unknown. Unequal multiple
requested sections are not silently reduced to one numeric availability value.
The other seven inputs, cohort identities and all department labels are unchanged.

Training uses only the approved 930 requests / 470 students in 202520, 202610,
and 202620. Five grouped folds keep each student's requests together. Feature
construction does not read department outcomes or used overrides. Fall's 188
requests are evaluated only after fitting. A control refit reproduces all 188
frozen PR70 Fall predictions in scikit-learn 1.9.1. The safe JSON export exactly
reproduces all 930 training and 188 Fall native predictions.

## Limits and deployment

The available archive is post-semester. Starting occupancy is simulated as
min(recorded enrollment, published limit), retaining underfilled counts. This is
**retrospective development evidence**, not verified opening counts or an untouched
future-semester test. The inherited timetable/candidate preparation also retains
its documented retrospective assumptions. A prospective snapshot is needed before
claiming performance on live future terms. Shared inventory only protects users
present in its source; the website uses its larger current catalog for live checks.

No new student question is needed: these are department-derived capacity inputs,
not student answers. The existing form, demo HTML and deployment ZIP remain current.
The website continues to enforce the new shared-capacity rule using the current
selected tree. A retraining candidate is not automatically promoted after evaluation.

## Files and reproduction

- [Per-course section distributions](Section%20distribution.md)
- [Training and tree evaluation](evaluation.json)
- [Website allocator comparison](website_comparison.json)
- [Safe candidate tree](shared_capacity_tree.json)
- [Reproduction instructions](../../docs/shared-capacity-retraining.md)

Private fitted artifacts, paired model inputs, per-request evidence and raw
allocator outputs remain in `.local/shared-capacity-10-v1-final/`, outside Git.

## Comparison-order correction (2 December 2026)

The offline evaluator previously checked room balance before course access. It now
uses the agreed course-first order, followed by balance, unresolved reviews and
exact CRN matching. A fresh comparison reproduced every saved aggregate and
section distribution. The candidate now correctly returns `retain_current_model`
rather than qualifying on its small balance gain while offering three fewer courses.
The previous verdict and ordering are recorded in `website_comparison.json`; tree
weights, case outputs and department decisions were not rewritten.

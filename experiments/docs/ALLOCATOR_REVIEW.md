# Allocator fixes and same cohort rerun

This rerun addresses the three blockers from the department review of commit `22f67fb`. The four approved model artifacts, training inputs, 188 Fall requests and resource population are frozen. No model is retrained or selected. Department assessment of the corrected allocator remains pending.

## Course access then room balance then requested sections

| Configuration | Course suggestions | Room gap in points | Requested-section suggestions | Students with all requests suggested | Staff reviews | Suggested requests also needing review | Students with new-proposal overlaps | Students with unknown pair timing |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| before/original-34 | 146 | 17.88 | 107 | 107 | 42 | 0 | 1 | 0 |
| before/original-11 | 150 | 17.64 | 82 | 111 | 38 | 0 | 6 | 0 |
| before/updated-34 | 150 | 17.88 | 111 | 111 | 38 | 0 | 3 | 0 |
| before/updated-11 | 153 | 17.56 | 85 | 114 | 35 | 0 | 4 | 0 |
| after/original-34 | 146 | 17.88 | 106 | 107 | 42 | 0 | 0 | 0 |
| after/original-11 | 150 | 17.62 | 88 | 111 | 38 | 0 | 0 | 0 |
| after/updated-34 | 150 | 17.88 | 110 | 111 | 38 | 0 | 0 | 0 |
| after/updated-11 | 153 | 17.70 | 91 | 114 | 35 | 0 | 0 | 0 |

Department historical reference: 181 recorded placements, 17.72-point room gap and 124 verifiable requested-section matches. The department figures are recorded placements, while model figures are suggestions. Preferences are verifiable for 180 of the 188 requests.

Lower room gaps are more even, over the same 21-course usable inventory. Unknown timetable comparisons are not counted as clash-free. A staff-review flag can coexist with a suggestion because clashes are advisory.

## Individual gains and losses

| Configuration | Gain course suggestion | Lose course suggestion | Gain requested section | Lose requested section | Model predictions changed |
| --- | ---: | ---: | ---: | ---: | ---: |
| original-34 | 0 | 0 | 5 | 6 | 0 |
| original-11 | 0 | 0 | 10 | 4 | 0 |
| updated-34 | 0 | 0 | 4 | 5 | 0 |
| updated-11 | 0 | 0 | 10 | 4 | 0 |

## Fixes and interpretation

- Compare new proposals for the same known student; preserve all meeting versions and surface uncertain comparisons.
- Clashes remain advisory. Retain maximum access and academic priority, minimize the number of affected requests before submission order, and count an already-clashing request once. The pinned PR53 engine is unchanged.
- Determine sole feasibility using checked options and actual section/room availability before applying primary candidate priority.
- Check a held requested CRN regardless of predicted category, deriving the flag from the supplied registration evidence when available.
- Course access, room balance and requested-section fulfillment are separate measures. All model placements remain suggestions.
- Staff-review counts may include suggested requests with advisory overlaps or unknown pair timing; they are no longer simply the complement of suggestion counts.
- Known combined overlaps are those observed in every available pair of source versions. Missing/disagreeing evidence remains unknown and is surfaced separately.
- The room mean uses the same 21 usable multi-section courses before and after. EECE 380 and EECE 435L remain excluded from that mean because of flagged additional archived sections; all their requests remain in access and preference counts.
- All main and historical-expansion plans passed recorded room constraints. No outgoing switch releases were spent before confirmation.
- Staff-confirmed request-time availability is accepted. Fall was already inspected; this remains a retrospective comparison on the documented capacity reconstruction.
- Model selection and live-use assessment remain on hold for department review of this rerun.

The JSON summary includes per-course room gaps, per-category scores, solver diagnostics and main/expansion timetable counts. Detailed changed-request review sheets and timetable pairs remain in ignored local-output and are not committed.

## Reproduce locally

Use the saved original preparation/model directory, matching updated preparation/model directory and preserved pre-fix results from commit 22f67fb. Choose a new output directory. The driver fingerprints the supplied evidence, reruns the unchanged model artifacts through the corrected allocator and produces private case reviews plus an aggregate report.

```powershell
.\.venv\Scripts\python.exe experiments/scripts/run_allocator_review.py --run local-output/final-comparison/original --updated-inputs local-output/final-comparison/updated --baseline local-output/capacity-corrected --output local-output/allocator-review-new
```

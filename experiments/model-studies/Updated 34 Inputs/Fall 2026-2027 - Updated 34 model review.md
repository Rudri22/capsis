# Updated 34 Inputs

Fall 2026–2027 · Decision tree with allocator · 188 requests from 145 students

This retrospective comparison uses the corrected allocator from commit `e83faf5` and reconstructed starting capacity. The department column shows recorded placements. Updated 34 shows model suggestions or referrals to staff review.

## What changed

Updated 34 recalculates three existing timetable inputs: the number of options without an observed clash, the number of other options without an observed clash, and the overlap duration for the requested section. Missing timetable evidence stays unknown. The remaining 31 inputs, the 930 training requests, and the historical labels stayed the same. Both 34-input models use the same allocator.

## Department comparison

| Metric | Department | Updated 34 |
|---|---:|---:|
| Course given or suggested, any section | 181/188 (96.3%) | 150/188 (79.8%) |
| Average room occupancy gap, lower is better | 17.72 pp | 17.88 pp |
| Requested section, among known preferences | 124/180 (68.9%) | 110/180 (61.1%) |
| Another section, among known preferences | 50/180 (27.8%) | 39/180 (21.7%) |
| Seat with unknown section preference | 7 | 1 |
| No seat given or suggested | 7 rejected | 38 sent to staff review |
| Students with at least one requested course placed or suggested | 145/145 (100.0%) | 121/145 (83.4%) |
| Students with every requested course placed or suggested | 138/145 (95.2%) | 111/145 (76.6%) |

Of 21 comparable multi-section courses, Updated 34 was more balanced in 4, tied in 15, and less balanced in 2. The department recorded seven placements in a newly opened section.

## Matching the department

- The tree alone matched the recorded decision category on 111/188 (59.0%).
- The tree with the allocator matched the section outcome on 121/188 (64.4%). It matched the exact CRN in 116 cases. In five more, the department rejected the request and CAP-SIS referred it to staff without suggesting a seat.
- Of the other 67 requests, the department alone placed 33, Updated 34 alone suggested a seat for 2, and both offered different sections in 32.

## Staff-review reasons

| Reason | Requests | Dept. recorded as requested | Dept. recorded as alternative | Dept. rejected |
|---|---:|---:|---:|---:|
| Allocator couldn’t place the request under replay constraints | 16 | 5 | 7 | 4 |
| Tree predicted rejection | 15 | 9 | 5 | 1 |
| Tree suggested opening a new section | 3 | 2 | 1 | 0 |
| Requested section already appeared in the timetable | 2 | 0 | 2 | 0 |
| Semester, class level, or clash status needed checking | 2 | 1 | 1 | 0 |
| **Total** | **38** | **17** | **16** | **5** |

The tree predicted rejection 15 times. One matched a department rejection, and the department placed the other 14. Across all review reasons, CAP-SIS flagged five of the department’s seven rejections and suggested seats for the remaining two. CAP-SIS made zero automatic rejections.

## Comparison with Original 34

Updated 34 suggested four more course placements (150 vs. 146) and four more requested sections (110 vs. 106). The average room gap stayed at 17.88 percentage points. Staff reviews fell from 42 to 38, and section-outcome agreement rose from 62.8% to 64.4%. Updated 34 leads the two reviewed 34-input models. Final model selection remains open.

[Section distributions for all 32 courses](<Fall 2026-2027 - Department vs Updated 34 sections.html>) · [Allocator rerun](https://github.com/Rudri22/capsis/blob/e83faf5/experiments/docs/ALLOCATOR_REVIEW.md)

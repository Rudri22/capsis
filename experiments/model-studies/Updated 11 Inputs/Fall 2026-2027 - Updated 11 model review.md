# Updated 11 Inputs

Fall 2026–2027 · Decision tree with allocator · 188 requests from 145 students

The department figures are recorded placements. Model figures are suggestions from the retrospective replay using the corrected allocator at commit `e83faf5` and reconstructed starting enrollment. The department recorded seven placements in a newly opened section.

## Department comparison

| Metric | Department | Updated 11 |
|---|---:|---:|
| Course given or suggested, any section | 181/188 (96.3%) | 153/188 (81.4%) |
| Average room occupancy gap, lower is better | 17.72 pp | 17.70 pp |
| Requested section, among known preferences | 124/180 (68.9%) | 91/180 (50.6%) |
| Another section, among known preferences | 50/180 (27.8%) | 61/180 (33.9%) |
| Seat with unknown section preference | 7 | 1 |
| No seat given or suggested | 7 rejected | 35 sent to staff review |
| Students with at least one requested course placed or suggested | 145/145 (100.0%) | 124/145 (85.5%) |
| Students with every requested course placed or suggested | 138/145 (95.2%) | 114/145 (78.6%) |

Updated 11 had better room balance than the department in 6 of 21 comparable courses, tied in 12, and did worse in 3. The model had zero observed overlaps between its new suggestions on the same student’s timetable.

## Matching the department

The tree matched the recorded decision category in 100/188 (53.2%). The tree with the allocator matched the section outcome in 108/188 (57.4%), including 103 exact CRNs and 5 cases with no seat on either side. The model sent those five cases to staff review.

| Department | Updated 11 | Requests |
|---|---|---:|
| Gave a seat | Sent to staff review | 30 |
| Rejected | Suggested a seat | 2 |
| Gave a seat | Suggested a different section | 48 |
| **Total differences** | | **80** |

Among the 48 different section choices, the department alone gave the requested section in 28 cases, Updated 11 alone suggested the requested section in 8, and both chose different alternatives in 12.

## Staff-review reasons

| Reason | Requests | Dept. recorded as requested | Dept. recorded as alternative | Dept. rejected |
|---|---:|---:|---:|---:|
| Allocator couldn’t place the request under replay constraints | 17 | 5 | 7 | 5 |
| Tree predicted rejection | 11 | 6 | 5 | 0 |
| Tree suggested opening a new section | 3 | 2 | 1 | 0 |
| Requested section already appeared in the timetable | 2 | 0 | 2 | 0 |
| Semester, class level, or clash status needed checking | 2 | 1 | 1 | 0 |
| **Total** | **35** | **14** | **16** | **5** |

The tree predicted rejection 11 times, and the department placed all 11. The full system flagged five of the department’s seven rejections and suggested seats for the other two. CAP-SIS made zero automatic rejections.

[Section distributions for all 32 courses](<Fall 2026-2027 - Department vs Updated 11 sections.html>) · [Allocator rerun](https://github.com/Rudri22/capsis/blob/e83faf5/experiments/docs/ALLOCATOR_REVIEW.md)

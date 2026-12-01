# Original 34 Inputs

Fall 2026–2027 · Decision tree with allocator · 188 requests from 145 students

This retrospective comparison uses the corrected allocator from commit `e83faf5`, frozen Original 34 predictions and reconstructed starting capacity. Department outcomes are recorded placements. CAP-SIS outcomes are suggestions or staff referrals.

## Department comparison

| Metric | Department | Original 34 |
|---|---:|---:|
| Course given or suggested, any section | 181/188 (96.3%) | 146/188 (77.7%) |
| Requested section, among known preferences | 124/180 (68.9%) | 106/180 (58.9%) |
| Another section, among known preferences | 50/180 (27.8%) | 39/180 (21.7%) |
| Seat with unknown preference | 7 | 1 |
| No seat given or suggested | 7 | 42 sent to staff review |
| Students with at least one course placed or suggested | 145/145 (100.0%) | 119/145 (82.1%) |
| Students with all their courses placed or suggested | 138/145 (95.2%) | 107/145 (73.8%) |
| Average room occupancy gap, lower is better | 17.72 pp | 17.88 pp |

Original 34 was more balanced in 4 courses, tied in 15, and less balanced in 2 across the 21 comparable multi-section courses. The department recorded seven placements in a newly opened section.

## Matching the department

- The tree alone matched the department’s decision category on 107/188 (56.9%).
- The tree plus allocator matched the section outcome on 118/188 (62.8%), with 113 exact CRN matches and 5 cases where neither side offered a seat. Those five model cases went to staff review.
- Among the other 70 requests, the department alone placed 37, Original 34 alone suggested a seat for 2, and both offered different sections for 31.

## Staff-review reasons

| Reason | Requests | Dept. recorded as requested | Dept. recorded as alternative | Dept. rejected |
|---|---:|---:|---:|---:|
| Tree predicted rejection | 18 | 13 | 4 | 1 |
| Allocator couldn’t place the request under replay constraints | 16 | 5 | 7 | 4 |
| Tree suggested opening a new section | 3 | 2 | 1 | 0 |
| Requested section already appeared in the timetable | 2 | 0 | 2 | 0 |
| Semester, class level, or clash status needed checking | 2 | 1 | 1 | 0 |
| Requested section was unclear | 1 | 0 | 1 | 0 |
| **Total** | **42** | **21** | **16** | **5** |

The department rejected 7 requests overall. The tree predicted rejection for 18. One rejection matched directly. The allocator sent 4 more of the department’s rejections to staff review and suggested seats for the remaining 2. CAP-SIS made zero automatic rejections.

[Section distributions for all 32 courses](<Fall 2026-2027 - Department vs Original 34 sections.html>) · [Allocator rerun](https://github.com/Rudri22/capsis/blob/e83faf5/experiments/docs/ALLOCATOR_REVIEW.md)

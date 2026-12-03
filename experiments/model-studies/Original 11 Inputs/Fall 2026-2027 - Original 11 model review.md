# Original 11 Inputs

Fall 2026–2027 · Decision tree with allocator · 188 requests from 145 students

This retrospective comparison uses frozen predictions, the corrected allocator from commit `e83faf5`, and reconstructed starting enrollment. Department figures are recorded placements. Model figures are suggestions or referrals to staff review.

## Department comparison

| Metric | Department | Original 11 |
|---|---:|---:|
| Course given or suggested, any section | 181/188 (96.3%) | 150/188 (79.8%) |
| Average room occupancy gap, lower is better | 17.72 pp | 17.62 pp |
| Requested section, among known preferences | 124/180 (68.9%) | 88/180 (48.9%) |
| Another section, among known preferences | 50/180 (27.8%) | 61/180 (33.9%) |
| Seat with unknown preference | 7 | 1 |
| No seat given or suggested | 7 rejected | 38 sent to staff review |
| Students with at least one requested course placed or suggested | 145/145 (100.0%) | 121/145 (83.4%) |
| Students with every requested course placed or suggested | 138/145 (95.2%) | 111/145 (76.6%) |

Of 21 comparable multi-section courses, Original 11 was more balanced in 6, tied in 13, and less balanced in 2. The department recorded seven placements in a newly opened section.

## Matching the department

- The tree alone matched the recorded decision category on 100/188 (53.2%).
- The tree with the allocator matched the section outcome on 101/188 (53.7%), with 96 exact CRN matches and 5 cases where neither side offered a seat. CAP-SIS sent those five cases to staff review.
- Of the other 87 requests, only the department placed 33, only Original 11 suggested a seat in 2, and both offered different sections in 52.

## Staff-review reasons

| Reason | Requests | Dept. recorded as requested | Dept. recorded as alternative | Dept. rejected |
|---|---:|---:|---:|---:|
| Allocator couldn’t place the request under replay constraints | 16 | 5 | 7 | 4 |
| Tree predicted rejection | 14 | 9 | 4 | 1 |
| Tree suggested opening a new section | 3 | 2 | 1 | 0 |
| Requested section already appeared in the timetable | 2 | 0 | 2 | 0 |
| Semester, class level, or clash status needed checking | 2 | 1 | 1 | 0 |
| Requested section was unclear | 1 | 0 | 1 | 0 |
| **Total** | **38** | **17** | **16** | **5** |

The tree predicted rejection 14 times. One matched a department rejection, and the department placed the other 13. CAP-SIS made zero automatic rejections.

## Comparison with the other models

Original 11 had the lowest average room gap. Compared with Original 34, it suggested four more course placements and 18 fewer requested sections. It suggested seats for the same 150 requests as Updated 34, with a 0.26-percentage-point better room gap and 22 fewer requested sections. Updated 11 suggested three more placements and three more requested sections than Original 11, with a 0.08-percentage-point higher room gap.

[Section distributions for all 32 courses](<Fall 2026-2027 - Department vs Original 11 sections.html>) · [Allocator rerun](https://github.com/Rudri22/capsis/blob/e83faf5/experiments/docs/ALLOCATOR_REVIEW.md)

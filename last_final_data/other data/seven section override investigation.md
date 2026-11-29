# Seven-section override investigation

This investigation compares the seven sections with negative enrollment estimates. It uses the term-scoped archived RESIS section table, the cleaned department override records, the available later student schedules, and the cleaned decision records. Pseudonymous student IDs are matched by term and CRN. It does not expose individual records.

Each section's "used_students" is a count of distinct students with one or more used overrides; "capacity_override_students" requires an EA_CAP or EM_CAP record. "registered_section" counts those same override holders who appear in that exact section in the available later student export. Students not present in the export cannot be assumed unregistered: the export is incomplete. "decision_placed_unique" counts unique students with an inferred or recorded placed outcome and a placed CRN; it is not necessarily independently verified enrollment.

| Term | Course | CRN | Archive enrolled | Used override students | Capacity-override students | Override holders in exact section in available student export | Override holders present in a different section of the same course | Override holders absent from student export |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 202520 | EECE 290 | 23102 | 18 | 22 | 22 | 10 | 1 | 11 |
| 202610 | EECE 230 | 13555 | 19 | 20 | 20 | 0 | 0 | 20 |
| 202610 | EECE 455 | 13293 | 41 | 44 | 44 | 34 | 2 | 8 |
| 202620 | EECE 480L | 23300 | 16 | 17 | 17 | 14 | 1 | 2 |
| 202620 | EECE 698 | 21334 | 3 | 4 | 0 | 0 | 0 | 3 |
| 202710 | EECE 380 | 13462 | 25 | 26 | 26 | 1 | 0 | 25 |
| 202710 | EECE 435L | 13506 | 20 | 21 | 21 | 3 | 0 | 18 |

## Findings

- EECE 698: all four used override holders have EA_REQ records and no EA_CAP/EM_CAP record for that CRN. Subtracting only capacity-override holders removes its negative result, but does not establish starting enrollment: a non-capacity override could still accompany a registration, and the available schedule does not identify all students.
- EECE 290, EECE 455 and EECE 480L: respectively 1, 2, and 1 override holders are present in another section of the same course in the available later schedules. This is evidence that simply subtracting every override holder from the archived section count can overcount, though it does not establish when the changes happened.
- EECE 230, EECE 380 and EECE 435L: available student schedules cover too few override holders to resolve their differences.
- For 202620 EECE 480L CRN 23300, the cleaned decision table has 21 unique students marked placed there while the RESIS section archive shows 16 enrolled. Decisions may include inferred placements and their dates may differ from the archive; this mismatch needs further investigation.
- The pipeline notes describe the Fall 202710 department schedule export as 28 August 2026 and its override workbook as 8 September 2026. For the Fall EECE 380 and EECE 435L sections, respectively 1 and 3 distinct override holders have an activity date after 28 August. This supports checking the dates of the various snapshots, but does not establish the date of the separate archived RESIS section table or prove a particular discrepancy's cause.

The user confirmed overrides were given during the request period. That does not by itself establish whether each student was included in the archived enrollment snapshot. Do not replace negative estimates with zero or present the matched-export calculation as a verified starting enrollment. All seven remain flagged for review.

## Student-by-student review

The companion `seven section student review.csv` records all 154 distinct term/section/student combinations with used overrides in these seven sections. Each row includes pseudonym, used codes and dates, later student schedule evidence, request and decision evidence where found, and separate evidence from the supplied Fall request-time timetable. An empty request or decision field means none was found in the supplied cleaned records, not that a request or decision never existed.

Across the 154 records, the available later schedules show 62 in the same section, four in a different section of the same course, and one student whose schedule does not list that course; 87 students are absent from those exports. Schedules are not complete class rosters. The 62 matches alone do not prove that every person was present in the RESIS enrollment snapshot.

For the 47 Fall override holders, the supplied Fall request-time timetable shows 10 with the same section listed, one with a different section of the same course, and six whose timetable does not list the course; 30 are absent from that timetable. This is additional timing evidence, not proof that a particular override had already been used when the timetable was recorded; the exact timing relative to each student and the RESIS snapshot needs verification.

The review does not resolve the starting enrollment of the seven sections. Keep the existing flags and do not automatically set starting enrollment to zero.

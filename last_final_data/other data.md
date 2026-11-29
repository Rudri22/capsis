# Other data — last and final system

## Data files and cohorts

- `34 input clean data.csv`: approved original reference, 930 training requests from 470 students, with the original 34 predictors and recorded decision.
- `training data time tables.csv`: 930 request-level partial reconstructions from schedules recorded after decisions. These are not verified request-time snapshots.
- `testing data timetables.csv`: the selected 188 Fall requests from 145 students, matched to the user-confirmed request-time timetable. Request 202710-0185 was excluded at the user's instruction because its timetable was unavailable. Use the Request ID column as the cohort inclusion list; do not use the old 189-request reports or pickles as the active cohort without filtering.
- `real department data.zip`: 22 original department workbooks organized by semester with a SHA-256 manifest.
- `other data/resis capacity by course.csv` and `other data/resis capacity by section.csv`: historical RESIS counts, by semester and course or CRN. Preserve the course-and-section relationship when aggregating.

- `allocator data.xlsx`: a workbook containing the section data and the supplied department checklist on separate tabs. It is a snapshot of `allocator data.csv`; keep both synchronized when updating section data.
- `allocator data.csv`: combined capacity results, one section per row. Course totals repeat on each section row and must be counted once per course and semester.

## RESIS historical capacity interpretation

The connector documents the displayed numerator as enrolled and denominator as the published student-facing capacity. Following the user's instruction, section over-capacity is max(0, enrolled minus published capacity); the signed difference is also kept. Course totals sum positive section differences, rather than netting them against unfilled sections.

These figures describe historical counts above published capacity and are a guide to prior practice, not independently verified approvals or remaining places. The archive snapshot timing relative to requests has not been established. Do not treat historical enrollment as verified request-time occupancy or as a new seat budget without a separately documented decision. In particular, do not use held-out Fall outcomes to set a budget for the same Fall test and then call the result an independent prospective evaluation. Training-semester historical data may inform a separately specified prospective scenario, and retrospective results must say what was used.

Zero-published-capacity sections may have been added late or populated by override; their contributions are separately recorded and require review. A zero historical over-capacity observation does not prove that expansion is forbidden. Physical room size, shared rooms, and all meetings must still be checked, and proposed increases need staff approval. Room capacities and timing evidence can be missing.

For 202710 EECE 210 CRN 11335, the archive lists 18 but the user confirmed a published capacity of 20. The section file keeps both values and calculates using 20. It does not interpret the 60-seat lecture room as permission to enroll 60 students.

## Agreed experimental rules

- No prerequisite check in the present experiment; a skipped check is not proof of eligibility.
- Report timetable clashes as warnings and lower priority when a clash is known. Missing training schedules remain unknown under the user's latest instruction; do not report them as clash-free, including E1. Previous assumed-clash-free E1 model artifacts and metrics are historical scenarios and must not be treated as current.
- Spring E4 requests receive priority at the priority stage of PR #53. Ties between equally prioritized students are for staff review.
- Recommend a capacity increase for staff approval rather than automatically granting it. A predicted alternative with no feasible section or a predicted rejection goes to staff review; a new section requires staff to confirm its details.
- Compare 34-input and 11-input versions. A retrospective real-data comparison on 188 requests is available in `other data/Fall replay - summary.md`; many cases still require staff review.

## Scope

The research replay prototype is in `../last-and-final-system`; it is not a completed production system. Some listed courses in the Fall timetable lack usable meeting times (59 requests affected); a capacity calculation cannot establish their meeting times, so clashes involving them remain unknown.

## Reconstructed starting enrollment from override records

At the user's instruction, estimate each section's starting enrollment by subtracting distinct students with used overrides for the same semester and CRN from archived enrollment. Multiple codes for the same student and CRN count once; explicitly unused overrides are excluded. The all-used-override estimate includes non-capacity override types and is a retrospective scenario, not a verified snapshot. An additional calculation subtracts only students with used capacity override codes, and another subtracts used override students who also appear in the supplied later student export. The student export is incomplete, so nonmatches are not proof the student was absent. The user confirmed that overrides were always given during the request period. The archive timing relative to those overrides is not established, and an override alone does not verify that the student is included in the archived enrollment count. Missing CRNs and missing students cannot be matched. The data columns count observed records, not verified complete override coverage; zero observed does not prove no relevant override occurred.

The estimates are not clipped: negative starting enrollment flags contradictory evidence, with estimated free seats withheld. Seven sections have a negative all-used-override estimate across the four semesters. Results remain a retrospective reconstruction and use later data, including Fall test-period data; any experiments using them must be labeled accordingly. Do not claim a live or prospective test, or feed post-decision values into tree inputs as if they were available before the decision.

## Seven-section review

See `other data/seven section override investigation.md` and `other data/seven section override audit.csv`. The investigation confirms that simple subtraction is not sufficient to resolve these seven cases. Retain their review flags.

Student-level evidence for the seven sections is in `other data/seven section student review.csv`. It uses pseudonymous identifiers and keeps later schedules and the supplied Fall request-time timetable separate. Missing schedule evidence remains unknown.

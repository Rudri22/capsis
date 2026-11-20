# What the 22 evidence fields add to the original 34 predictors

These are 22 schema fields, not 22 independent populated new predictors. Comparing their
definitions with the frozen original input list gives one catalogue equivalent, five partial
matches and sixteen concepts without an explicit predictor. Missing from the classifier
does not necessarily mean unavailable or impossible to derive from source data.

| Evidence field | Original predictor coverage | Source audit finding |
|---|---|---|
| graduating_this_term | Missing explicitly | Sparse student statements; no verified graduation status |
| course_required_for_graduation | Missing explicitly | Two matched student claims; no individual degree audit |
| missing_course_delays_graduation | Missing explicitly | No verified individual delay record identified |
| course_required_for_major | Catalogue equivalent: rule_required_for_major | Existing predictor populated on 918/930; individual/cohort applicability remains unverified |
| course_unlocks_later_courses | Missing explicitly | Narrow catalogue-reference feature derived on 647/930; not individual remaining need |
| missing_course_delays_progression | Partial: rule_plan_year_gap, rule_required_for_major | Context exists; actual blocked progression needs completed-course/degree evidence |
| repeating_course | Missing explicitly | Three matched student claims; two prior-enrollment records do not establish mandatory repeat |
| repeat_required_for_progression | Missing explicitly | No verified grade/progression necessity identified |
| prerequisites_met | Partial: error_type and prerequisite/corequisite rule inputs | Reported error and rule counts do not establish completed prerequisites |
| major_restriction_met | Partial: major, error_type | Degree relevance does not establish permitted-major eligibility |
| class_restriction_met | Partial: class_level, error_type, senior-standing rule inputs | Some standing checks exist; full verification absent |
| relevant_exception_approved | Missing explicitly | One matching relevant code/course/requested-CRN override has earlier timestamp under shared-clock assumption; validity/timezone unverified |
| eligibility_verified | Missing explicitly | No explicit dated verification record identified |
| graduation_need_verified | Missing explicitly | No explicit degree-audit verification identified |
| request_is_section_change | Missing explicitly | No structured historical request-purpose/current-section field identified |
| already_registered_in_course | Missing explicitly | Original holding not established by post-resolution enrollment; existing workload count excludes this course |
| equivalent_course_available | Missing explicitly | Credit exclusions do not establish an authorized available equivalent |
| course_budget_available | Missing explicitly | Room/published-seat counts do not establish an authorized expansion pool |
| course_budget_remaining | Missing explicitly | No dated authorization/commitment ledger identified |
| section_allows_additions | Missing explicitly | Capacity-added resolution text is not a pre-decision permission flag |
| schedule_verified | Missing explicitly | Legacy checklist flag meant snapshot found, not timetable verified |
| requires_schedule_change | Partial: clash minutes and alternative-section counts | Candidate-specific reconstructed conflicts do not establish a necessary move plan |

The source audit inspected 11 original development workbooks for 202610/202620, including
request masters/detail sheets, section/student schedules, overrides and room inventory.
202520 cleaned records were available, but its original workbooks were unavailable in the
inspected folder. No 202710 raw workbook or live 202720 response was used for this audit.
Request-level and candidate-level observations must not be confused: an old candidate-row
schedule-change flag varied across options for 293 requests and cannot be copied blindly
into one request-level input.

The four conservative master-sheet claim fields had usable values on 11 requests total,
not eleven confirmed graduating students. Graduation timing was recorded on one request
as a later term; other unknowns are not negatives. Staff/mixed-author resolution cells
remain candidate label-review evidence, not predictors. A note about a course already held
may refer to a different course than the request.

The narrower catalogue input has now been evaluated in a separately predeclared study:
[34-versus-35 results](../catalogue_dependency_20261120/README.md). It showed no reliable
overall improvement. The source audit does not turn the remaining missing facts into data.
The next milestone remains dated evidence and staff adjudication of the main-tree sample.

The full aggregate field guide and original source-header inventory are in the separately
delivered `CAPSIS_Checklist_Source_Audit_20261120.xlsx`. Student rows, raw notes and
private evidence links are excluded from this repository report.

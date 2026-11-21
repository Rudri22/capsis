# Independent staff review: graduation timing need

Use only the masked archived facts attached to each case by the coordinator.
Do not consult the original decision or another reviewer's answers. The packet
includes no original actions, predictions, sampling buckets or source comments.
Recorded major/standing and the 2025-26 catalogue role are context, not verified
remaining requirements. Confirm the applicable curriculum and personal facts.

For course_needed_to_graduate_on_time, use:
- 1: the course satisfies a remaining requirement and missing it in this term
  would delay planned graduation after considering feasible alternatives.
- 0: archived degree/advising evidence establishes graduation can happen on time
  without this course in this term, for example through an identified substitute.
- Blank: the historical remaining requirements, timing, alternatives or cutoff
  are not established. Record the missing evidence in evidence_gaps.

An elective can be necessary. An optional focus-area preference is separate;
E4 standing or a major-wide elective list alone supplies no graduation-need value.
Do not infer a personal focus area from the listed possible areas for the major.

Before a known label, the coordinator must establish and separately freeze the
actual request/batch cutoff from department archives. A later export timestamp
or current recollection does not establish it. Blank cutoff fields mean pending
verification, not permission to guess. Use archived records available at cutoff.

For each case reviewed, set review_status to reviewed, fill reviewer_id and a
timezone-aware reviewed_at, and set historical_outcome_seen to yes or no honestly.
Leave pending cases pending. Unknown after review is different from not reviewed.
For 1/0, cite degree_plan_reference and the archived source_kind/source_reference,
source_as_of, available_at and verified_by. Set degree_plan_applies_to_requested_term
to yes; record planned_graduation_term_at_cutoff as the department's six-digit
ordered term code (for example 202620), with graduation_timeline_reference.
That planned term must not precede the requested term. Describe the remaining
requirement, cite remaining_requirement_reference, and set remaining_requirement_status
to outstanding, satisfied or not_applicable.

For 1: status must be outstanding and requested_course_satisfies_requirement
must be yes; feasible_alternative_available_in_time must
be no, supported by alternative_details and alternative_reference. A recorded
timely substitute contradicts 1. Leave the graduation_without_course_* fields blank.
For 0: give graduation_without_course_reason, explanation and source reference.
Use feasible_alternative with outstanding status and yes for a documented timely
substitute or later completion plan, including alternative details/reference.
That alternative basis also needs requested_course_satisfies_requirement = yes.
Use requirement_already_met with satisfied status, or not_needed_for_degree
with not_applicable status and an explicit no for requested_course_satisfies_requirement;
both use not_applicable for the alternative assessment.
Unknown/unsupported basis stays blank rather than forcing either answer.

Incomplete or contradictory known claims are excluded from eligible agreement
and listed for evidence review, even if both reviewers enter the same value.
The original claims remain in the coordinator's queue; they are not converted
to training labels or counted as reviewed-unknown agreement.
These are structured consistency checks, not authentication of records or an
automatic understanding of every possible contradiction in free text.
Review time can be today; the factual
source must have been available by the historical cutoff.

Use a separate file for each independent reviewer. Do not edit the case/context
columns. When importing into a spreadsheet, keep those columns as text so their
identifiers, numeric spelling and timestamps remain unchanged. Finish and lock
both reviews before discussing disagreements or seeing
outcomes. The coordinator will measure descriptive agreement and request manual
adjudication; agreement does not automatically create a training label.

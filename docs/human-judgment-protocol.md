# Human judgment of model disagreements

Historical agreement and decision quality are separate measurements. A model's
disagreement with a recorded decision does not establish that either choice is
better. Keep the original historical label and prediction unchanged; add a separate
human judgment with its reviewer, evidence and reasons.

## Review unit and evidence

Review one request at the form-close cutoff using a frozen model run. Identify the
run, source revision, semester, prediction fold and pseudonymous request/student.
Use out-of-fold predictions for development requests, not predictions on the same
rows used for fitting. A previously inspected holdout remains retrospective.

Show only evidence available at the cutoff: the request, reported standing and
major, graduation/required-course evidence, timetable, candidate sections, room
constraints and the department's course allowance. Label reconstructed schedules
and occupancy as estimates. Missing evidence stays unknown; it is not a failed
eligibility check or a zero-seat budget.

The current tree predicts a decision type, not a specific alternative section or
new-section timetable. A type-level judgment must not be presented as a verified
placement. Feasibility of an alternative requires a concrete CRN; a new section
requires an approved opening allowance and a feasible room/time/staffing proposal.

## Department's comparison priorities

After the hard constraints are checked, compare complete plans in this order:

1. Valid course access: distinct student/course requests accommodated, not the
   number of rows or section transfers. Examine graduation/progression priorities
   when plans accommodate different students.
2. Section balance: final fill rates under comparable, verified usable limits,
   including initial enrollment and shared rooms; unequal sections need not have
   identical student counts. Judge the entire allocation, not only disagreements.
3. Requested-section satisfaction: compare preferences within the same students
   granted the course by both plans.
4. Disruption: unnecessary timetable changes, moves and new sections.

A lower-priority improvement must not silently compensate for worse course access.
Missing constraints or concrete section assignments defer the corresponding
judgment; a predicted action type is not a verified placement.

## Blind comparison

Display the historical and model alternatives as A and B, with a stable randomized
order per case. Do not expose the source mapping, confidence score, original
decision notes or eventual registration before the reviewer submits. Randomization
and source mapping stay on the server; CSS hiding is not blinding.

Ask the reviewer to propose a preferred action before revealing the two choices,
then assess both. Preserve that initial answer when choices are revealed. For
disagreement-only cases reviewers may infer something about the alternatives, so
include a stratified control sample of agreement cases as well.

## Checklist per alternative: 1 / 0 / unknown

| Check | 1 | 0 | Unknown |
|---|---|---|---|
| Eligibility | Required major, standing, prerequisites and exceptions verified | A verified restriction is violated | Transcript/restriction evidence missing |
| Schedule | Every required meeting fits, or an explicit acceptable change is specified | Unresolved clash | Candidate/time or schedule not verified |
| Course allowance | Fits the remaining department course budget | Exceeds that budget | Budget not recorded |
| Room/shared resources | Fits every required meeting and shared room pool | Exceeds a physical limit | Any required room/occupancy limit unverified |
| Priority | Supports the documented graduation/progression need under the department policy | Violates that policy with evidence | Priority evidence or policy absent |
| Section balance | Preserves an acceptable distribution across sections | Creates an avoidable imbalance | Enrollment or balancing policy unavailable |
| Action justified | The proposed action addresses the request with proportionate changes | Unnecessary rejection, move or new section | A concrete proposal or justification is missing |

Do not collapse hard constraints and soft priorities into an arbitrary score. A
verified hard violation is a reason to reject that alternative; an unknown check
calls for evidence or an insufficient-information verdict.

## Final judgment

Choose A better, B better, equally acceptable, neither acceptable, or insufficient
information. Add at least one reason code and a short evidence-backed explanation.
Allow a third proposal when neither choice is acceptable. Reasons include
eligibility, graduation, progression, schedule fit, course allowance, room/shared
capacity, section balance, unnecessary new section and insufficient evidence.

For a final quality label, require two independent reviewers. A coordinator resolves
different verdicts or important checklist conflicts, with a recorded explanation.
Never silently replace a previous review; preserve revisions and adjudication.

## Reporting

Report model preferred, historical decision preferred, equivalent, neither
acceptable, insufficient evidence and awaiting review separately. Report reviewer
agreement and adjudicated outcomes. Break down results by predicted/recorded action,
semester, year/major and available evidence; protect small groups in shared reports.

The reviewed-disagreement preference rate is not overall accuracy. Do not relabel
all unreviewed cases as correct or add model-preferred cases to the old agreement
percentage. Overall estimates require a documented sample of both agreements and
disagreements, sampling weights and uncertainty that accounts for repeated students.

Human judgments used to change labels or tune the model become development data.
Evaluate the revised model on a separate untouched set or a future semester. A
review does not reserve seats, send offers or approve real student placements.

## Preliminary screening from published aggregates

The standalone command below applies the course-first decomposition to a model
evaluation's aggregate confusion matrices. It does not run training, read student
records, change historical labels or connect to the website.

```text
cd model
python -m capsis_model.priority_review --results PATH/TO/results.json --out outputs/priority_review
```

It reports course-grant disagreements first and action-type disagreements second,
compares requested-section intentions only within the common granted cohort, and
explicitly marks section balance and overall superiority as unestablished. Folds
are reported separately because requests overlap across evaluation protocols.

For PR #49's published `post_review_75_76` cross-fit results (930 labelled requests),
295 action-type disagreements break down into 20 grant/reject disagreements and
275 disagreements between positive action types. Historical grant labels total
900; model grant predictions total 912. The 16 proposed extra grants and 4 proposed
denials require human review before claiming improvement. The evaluator can count
these cases from aggregates but cannot identify them: a matching private
request-level prediction file and cutoff evidence are needed for review cards.

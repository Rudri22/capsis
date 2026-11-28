# CAP-SIS decision tree and allocation results

## Decision prediction

| Stage | Requests | Matched | Accuracy |
| --- | ---: | ---: | ---: |
| Training fit on the first three semesters | 930 | 648 | 69.7% |
| Five-fold development testing | 930 | 630 | 67.7% |
| Frozen tree tested on Fall 2026–2027 | 189 | 119 | 63.0% |
| Fall requests from students absent from training | 81 | 50 | 61.7% |

The Fall requested-section baseline matched 128 of 189 requests (67.7%).
The Fall archive contains 240 requests, of which 51 were outside prediction
scoring. Fall had already been inspected in earlier work. See the
[training receipt](development_results.json), [Fall test](semester_test.md)
and [aggregate evaluation details](evaluation_details.json).

The [moderate pruning trial](pruning_trial.md) used only development
semesters. The original tree remains selected.

## Section allocation

- The broader development switch replay preserved course access for all 59
  cases, moved seven students to their requested section, and improved the
  fill-rate gap in one course. The other 21 course-semester pairs stayed at
  the department's balance.
- The limited Fall switch replay found three cases eligible to evaluate
  out of 45 proposed switches. It selected zero moves under the balance rule.
- The separate Fall roster simulation counted all 240 requests. Both runs
  proposed 33 new placements, preserved 12 existing course seats, and
  sent 195 requests to review. Both gave 12 of the new placements their
  requested section. For the 40 requests with a feasible option in the
  simulation, the department recorded 37 grants and 22 requested-section
  placements. The tree changed four individual assignments and left the
  two simulator arms' section totals identical.
- Among 11 comparable Fall courses, eight had a narrower fill-rate gap, one
  had the same gap, and two had a wider gap (EECE 330 and EECE 455).
  The simulation served fewer requests. It used reconstructed schedules
  and starting enrollment, excluded sections without supported constraints,
  and assumed zero extra seats.

See the [Fall course and section results](fall_course_results.json) for all
34 requested courses, the 30-course capacity-request comparison, and total
enrollment by section.

## Human intervention

The Fall archive recorded seven rejections in the scored cohort. The raw
tree predicted six, with one match. The reviewed advisory results contain
zero automatic denials and two remaining human-intervention cases among
those six predictions. This review is separate from the original accuracy
test and from the full-roster allocation simulation. Request-level files and
the fitted model are stored privately.

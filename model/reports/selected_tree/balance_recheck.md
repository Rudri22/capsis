# Balance guard and retraining check

For each course, the mixed-snapshot benchmark preserves at least the
department's course access and bounds the gap between the highest and lowest
section fill rates by the department's gap. It then maximizes requested-section
matches within those limits. Existing students must keep a seat in the same
course. The optimizer returns an error when the supplied targets and feasible
options cannot be reconciled.

## Historical replay

Of 186 alternate-to-requested training disagreements, 47 had enough data for
the historical section-switch replay. These were placements that had already
given the students course access.

| Scenario | Course access preserved | Requested-section switches | Course-term pairs with a wider fill gap |
| --- | ---: | ---: | ---: |
| Feasibility checks without the department balance constraint | 47 | 11 | 5 |
| Canonical optimizer with the department balance constraint | 47 | 5 | 0 |

The 5 protected switches were in EECE 330 (2), EECE 321L (2), and EECE 380 (1).
The first two courses retained their observed section counts. EECE 380 went
from 31 / 29 to 30 / 30. The replay used historical final enrollments, so it
measures conditional section improvements.

## Controlled retraining

Both trees used the same 34 inputs, the same five student-grouped development
folds, the same depth in each fold, a minimum leaf size of five, seed zero,
and the same 0.70 new-section threshold. The retrained tree assigned 1.5 times
the usual training weight to records where the department gave another section.
The saved full-data challenger used depth four on the same 930 requests.

| Five-fold measure | Original tree | Retrained tree |
| --- | ---: | ---: |
| Exact matches | 630 / 930 (67.7%) | 602 / 930 (64.7%) |
| Correct alternate-section decisions | 65 / 209 (31.1%) | 73 / 209 (34.9%) |
| Alternate misclassified as requested | 137 | 134 |
| Correct requested-section decisions | 459 / 536 (85.6%) | 435 / 536 (81.2%) |
| Granted requests predicted as rejected | 7 | 4 |
| Rejected requests predicted as granted | 16 | 18 |

Keep the original tree selected. The retrained tree recovered eight alternate
decisions but lost 28 exact matches overall. Its higher training score (72.8%
versus 69.7%) did not carry over to the validation folds. The balance constraint
applies independently of either tree. The final semester was left untouched.

## Shallower-tree check

We tested a second change to control overfitting: depth at most three and
at least 15 requests per leaf. Each run used only earlier semesters for
training and excluded students in that run's test semester. All other inputs
and recommendation settings stayed the same.

| Test semester | Original tree | Shallower tree |
| --- | ---: | ---: |
| Fall 2025–2026 | 292 / 463 (63.1%) | 291 / 463 (62.9%) |
| Spring 2025–2026 | 158 / 285 (55.4%) | 146 / 285 (51.2%) |
| Combined | 450 / 748 (60.2%) | 437 / 748 (58.4%) |

Before the run, the promotion rule required the shallower tree to match at
least as many decisions in each semester, improve the total, and make no more
false denial predictions. It made zero false denial predictions in both
semesters, as did the original, but matched 13 fewer decisions overall. The
selected tree and balance constraint remain in place.

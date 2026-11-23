# Moderate pruning trial

We tested standard cost-complexity pruning on the same 34 inputs and the
same 930 development requests. For each fit, we chose the pruning level
from that fit's training data, aiming to keep 75% of the original leaves.
We kept the existing depth, leaf size, and recommendation threshold. The
full-development candidate went from 15 leaves to 11.

| Five-fold result | Original | Moderate pruning |
| --- | ---: | ---: |
| Exact decision matches | 630 / 930 (67.7%) | 627 / 930 (67.4%) |
| Alternate sections correctly predicted | 65 / 209 | 63 / 209 |
| New sections correctly predicted | 92 / 155 | 91 / 155 |
| Recorded rejections correctly predicted | 14 / 30 | 12 / 30 |
| Granted requests predicted as rejected | 7 | 9 |

Chronological development accuracy also declined, from 63.1% to 62.9%
for Fall 2025–2026 and from 55.4% to 54.4% for Spring 2025–2026.
Moderate pruning did not help the rarer classes or pass the improvement
criteria, so we kept the original tree. Fall 2026–2027 was outside the
pruning trial. Rejection predictions remain staff review flags.

[Aggregate comparison and tested pruning levels](pruning_results.json)

## Light pruning follow-up

The follow-up aimed to keep 90% of each tree's leaves using training data.
The full-development fit went from 15 leaves to 14. The same grouped test
folds gained two exact matches, both for newly opened sections.

| Five-fold measure | Original | Light pruning |
| --- | ---: | ---: |
| Overall matches | 630 / 930 (67.7%) | 632 / 930 (68.0%) |
| Alternate sections correctly predicted | 65 / 209 | 65 / 209 |
| New sections correctly predicted | 92 / 155 | 94 / 155 |
| Recorded rejections correctly predicted | 14 / 30 | 14 / 30 |
| Granted requests predicted as rejected | 7 | 7 |

The chronological development results were unchanged: 292 / 463 for Fall
2025–2026 and 158 / 285 for Spring 2025–2026. The small grouped improvement
supports further evaluation as a candidate. The selected tree and Fall
2026–2027 results remain in place.

[Light pruning results and settings](light_pruning_results.json)

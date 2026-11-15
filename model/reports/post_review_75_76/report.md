# Decision trees: one decision per request

Prediction at form close; output = requested section / another section / new section / rejected. Development terms only (the locked test term's rows are dropped on reading). Sections staff opened after the form are removed from the options before any input is computed.

Settings: depths tried [2, 3, 4, 5], at least 5 requests per leaf, weighting none, seed 0, 34 inputs, request-time schedules, department data.

## Read this first

- dev-forward (train Spring 2024-25 + Fall 2025-26 -> test Spring 2025-26): the tree is better than always predicting the most common decision (+13.0 pts, 95% CI +8.1 to +18.8).
- dev-backward (train Fall 2025-26 + Spring 2025-26 -> test Spring 2024-25): the tree is better than always predicting the most common decision (+10.4 pts, 95% CI +4.3 to +16.9).
- Rejected: 30 requests in total; requests labelled "not placed" (possible silent rejections) are not in the training set (train_default, decision 54).
- "Without flagged labels" leaves the flagged requests out of scoring only; the models are still trained on them.
- The 5 folds keep each student's requests on one side.
- When the tree predicts "another section", which section is not chosen yet (the DATA_SPEC rule is not implemented).

## dev-crossfit: 5-fold over every development term

Test requests by decision: requested section 536, another section 209, new section 155, rejected 30.

| Model | Requests | Accuracy | Balanced acc. | Macro F1 | Kappa | MCC | Harder cases | Without flagged labels |
|---|---|---|---|---|---|---|---|---|
| Always the most common decision | 930 | 57.6 | 25.0 | 18.3 | 0.00 | 0.00 | 53.5 | 49.2 |
| Decision tree | 930 | 68.3 | 55.5 | 60.2 | 0.40 | 0.42 | 55.2 | 61.8 |
| Random forest (reference) | 930 | 73.9 | 63.4 | 65.2 | 0.54 | 0.54 | 62.5 | 67.9 |
| Gradient boosting (reference) | 930 | 75.4 | 71.4 | 73.7 | 0.58 | 0.58 | 64.2 | 70.3 |

Decision tree, per decision:

| Decision | Requests | Precision | Recall | F1 |
|---|---|---|---|---|
| requested section | 536 | 70% | 88% | 78% |
| another section | 209 | 44% | 27% | 34% |
| new section | 155 | 88% | 60% | 71% |
| rejected | 30 | 78% | 47% | 58% |

Decision tree, confusion matrix (rows = staff decision, columns = tree):

| | requested section | another section | new section | rejected |
|---|---|---|---|---|
| **requested section** | 471 | 55 | 8 | 2 |
| **another section** | 147 | 57 | 4 | 1 |
| **new section** | 45 | 16 | 93 | 1 |
| **rejected** | 12 | 3 | 1 | 14 |

- Tree vs always the most common decision: +10.6 pts [95% CI +7.8, +13.9, resampling students]
- Tree vs random forest (reference): -5.6 pts [95% CI -8.4, -2.8, resampling students]
- Tree vs gradient boosting (reference): -7.1 pts [95% CI -10.2, -3.7, resampling students]
- Tree accuracy on its own training requests: 72.4 (test: 68.3; a large gap = memorizing)
- Depth chosen per training part: [5, 3, 5, 4, 5]; tree's first split: course_unmet_room, course_unmet_room, course_unmet_room, course_unmet_room, course_unmet_room

## dev-forward: train Spring 2024-25 + Fall 2025-26 -> test Spring 2025-26

Test requests by decision: requested section 158, another section 63, new section 39, rejected 25.

Training requests by decision: requested section 378, another section 146, new section 116, rejected 5.

| Model | Requests | Accuracy | Balanced acc. | Macro F1 | Kappa | MCC | Harder cases | Without flagged labels |
|---|---|---|---|---|---|---|---|---|
| Always the most common decision | 285 | 55.4 | 25.0 | 17.8 | 0.00 | 0.00 | 53.8 | 41.1 |
| Decision tree | 285 | 68.4 | 51.4 | 45.5 | 0.42 | 0.46 | 53.1 | 54.3 |
| Random forest (reference) | 285 | 63.5 | 49.3 | 46.9 | 0.36 | 0.37 | 48.3 | 46.9 |
| Gradient boosting (reference) | 285 | 61.4 | 40.2 | 41.1 | 0.27 | 0.29 | 60.7 | 44.6 |

Decision tree, per decision:

| Decision | Requests | Precision | Recall | F1 |
|---|---|---|---|---|
| requested section | 158 | 69% | 94% | 79% |
| another section | 63 | 47% | 11% | 18% |
| new section | 39 | 74% | 100% | 85% |
| rejected | 25 | 0% | 0% | 0% |

Decision tree, confusion matrix (rows = staff decision, columns = tree):

| | requested section | another section | new section | rejected |
|---|---|---|---|---|
| **requested section** | 149 | 8 | 1 | 0 |
| **another section** | 56 | 7 | 0 | 0 |
| **new section** | 0 | 0 | 39 | 0 |
| **rejected** | 12 | 0 | 13 | 0 |

- Tree vs always the most common decision: +13.0 pts [95% CI +8.1, +18.8, resampling students]
- Tree vs random forest (reference): +4.9 pts [95% CI -0.3, +10.1, resampling students]
- Tree vs gradient boosting (reference): +7.0 pts [95% CI +1.4, +13.5, resampling students]
- Tree accuracy on its own training requests: 69.1 (test: 68.4; a large gap = memorizing)
- Depth chosen per training part: [4]; tree's first split: course_unmet_room

## dev-backward: train Fall 2025-26 + Spring 2025-26 -> test Spring 2024-25

Test requests by decision: requested section 87, another section 38, new section 54, rejected 3.

Training requests by decision: requested section 449, another section 171, new section 101, rejected 27.

| Model | Requests | Accuracy | Balanced acc. | Macro F1 | Kappa | MCC | Harder cases | Without flagged labels |
|---|---|---|---|---|---|---|---|---|
| Always the most common decision | 182 | 47.8 | 25.0 | 16.2 | 0.00 | 0.00 | 39.5 | 22.0 |
| Decision tree | 182 | 58.2 | 35.2 | 31.6 | 0.26 | 0.31 | 44.4 | 44.0 |
| Random forest (reference) | 182 | 53.3 | 34.6 | 34.1 | 0.20 | 0.23 | 44.4 | 35.8 |
| Gradient boosting (reference) | 182 | 47.8 | 31.5 | 26.4 | 0.15 | 0.17 | 49.4 | 28.4 |

Decision tree, per decision:

| Decision | Requests | Precision | Recall | F1 |
|---|---|---|---|---|
| requested section | 87 | 56% | 91% | 69% |
| another section | 38 | 0% | 0% | 0% |
| new section | 54 | 68% | 50% | 57% |
| rejected | 3 | 0% | 0% | 0% |

Decision tree, confusion matrix (rows = staff decision, columns = tree):

| | requested section | another section | new section | rejected |
|---|---|---|---|---|
| **requested section** | 79 | 0 | 8 | 0 |
| **another section** | 33 | 0 | 5 | 0 |
| **new section** | 27 | 0 | 27 | 0 |
| **rejected** | 3 | 0 | 0 | 0 |

- Tree vs always the most common decision: +10.4 pts [95% CI +4.3, +16.9, resampling students]
- Tree vs random forest (reference): +4.9 pts [95% CI -1.6, +10.3, resampling students]
- Tree vs gradient boosting (reference): +10.4 pts [95% CI +2.2, +18.1, resampling students]
- Tree accuracy on its own training requests: 69.5 (test: 58.2; a large gap = memorizing)
- Depth chosen per training part: [3]; tree's first split: course_unmet_room

## One model for both seasons, or one per season

5 random folds grouped by student; combined model vs one model per season, scored on the same test requests. Students who requested in both terms stay on one side. Per-season models do not use term_type (it is constant within a season). Each season has only one term of data, so a per-season model learns that term.

| Test requests | Requests | Model | Accuracy: combined | Accuracy: per season | Balanced acc.: combined | Balanced acc.: per season |
|---|---|---|---|---|---|---|
| Spring 2024-25 | 182 | Always the most common decision | 47.8 | 47.8 | 25.0 | 25.0 |
| Spring 2024-25 | 182 | Decision tree | 62.6 | 74.2 | 50.1 | 53.2 |
| Spring 2024-25 | 182 | Random forest (reference) | 72.5 | 71.4 | 51.5 | 51.5 |
| Fall 2025-26 | 463 | Always the most common decision | 62.9 | 62.9 | 25.0 | 25.0 |
| Fall 2025-26 | 463 | Decision tree | 67.6 | 65.4 | 38.6 | 39.6 |
| Fall 2025-26 | 463 | Random forest (reference) | 75.8 | 75.4 | 52.3 | 52.3 |
| Spring 2025-26 | 285 | Always the most common decision | 55.4 | 55.4 | 25.0 | 25.0 |
| Spring 2025-26 | 285 | Decision tree | 73.0 | 74.0 | 67.0 | 69.2 |
| Spring 2025-26 | 285 | Random forest (reference) | 71.6 | 70.5 | 65.4 | 66.5 |
| All terms | 930 | Always the most common decision | 57.6 | 57.6 | 25.0 | 25.0 |
| All terms | 930 | Decision tree | 68.3 | 69.8 | 55.5 | 60.5 |
| All terms | 930 | Random forest (reference) | 73.9 | 73.1 | 63.4 | 65.4 |

- Spring 2024-25, decision tree: per season minus combined +11.5 pts [95% CI +3.8, +19.0, resampling students]
- Spring 2024-25, random forest (reference): per season minus combined -1.1 pts [95% CI -6.1, +3.3, resampling students]
- Fall 2025-26, decision tree: per season minus combined -2.2 pts [95% CI -6.2, +2.1, resampling students]
- Fall 2025-26, random forest (reference): per season minus combined -0.4 pts [95% CI -2.0, +1.3, resampling students]
- Spring 2025-26, decision tree: per season minus combined +1.1 pts [95% CI -4.9, +6.9, resampling students]
- Spring 2025-26, random forest (reference): per season minus combined -1.1 pts [95% CI -4.2, +2.2, resampling students]
- All terms, decision tree: per season minus combined +1.5 pts [95% CI -1.4, +4.8, resampling students]
- All terms, random forest (reference): per season minus combined -0.8 pts [95% CI -2.4, +1.0, resampling students]
- Depths chosen: combined [5, 3, 5, 4, 5]; per season Spring 2024-25 [4, 4, 4, 5, 4]; Fall 2025-26 [2, 5, 3, 5, 5]; Spring 2025-26 [5, 4, 3, 2, 5]

Harder cases: the student's schedule is known and at least one other listed section is clash-free, so staff had a real choice.

## The tree trained on all development requests (depth 5, 22 leaves)

Each leaf shows the number of training requests per decision, in the order another section, new section, rejected, requested section. A split "<= inf" separates known from missing values: requests with the value missing go to the "> inf" side.

```
|--- course_unmet_room <= 7.50
|   |--- sections_of_course <= 2.50
|   |   |--- asked_section_registered_requesters <= 6.62
|   |   |   |--- asked_room_seats_left_at_open <= 56.50
|   |   |   |   |--- asked_room_seats_left_at_open <= 1.50
|   |   |   |   |   |--- weights: [3.00, 0.00, 0.00, 2.00] class: another section
|   |   |   |   |--- asked_room_seats_left_at_open >  1.50
|   |   |   |   |   |--- weights: [11.00, 0.00, 3.00, 248.00] class: requested section
|   |   |   |--- asked_room_seats_left_at_open >  56.50
|   |   |   |   |--- rule_focus_area <= 0.50
|   |   |   |   |   |--- weights: [3.00, 0.00, 0.00, 18.00] class: requested section
|   |   |   |   |--- rule_focus_area >  0.50
|   |   |   |   |   |--- weights: [11.00, 0.00, 0.00, 5.00] class: another section
|   |   |--- asked_section_registered_requesters >  6.62
|   |   |   |--- n_clash_free_options <= 1.50
|   |   |   |   |--- class_level <= 3.50
|   |   |   |   |   |--- weights: [2.00, 0.00, 10.00, 2.00] class: rejected
|   |   |   |   |--- class_level >  3.50
|   |   |   |   |   |--- weights: [0.00, 0.00, 0.00, 5.00] class: requested section
|   |   |   |--- n_clash_free_options >  1.50
|   |   |   |   |--- weights: [7.00, 0.00, 0.00, 2.00] class: another section
|   |--- sections_of_course >  2.50
|   |   |--- course_total_requests_per_seat <= 0.73
|   |   |   |--- course_level <= 250.00
|   |   |   |   |--- n_clash_free_options <= 2.50
|   |   |   |   |   |--- weights: [1.00, 24.00, 0.00, 0.00] class: new section
|   |   |   |   |--- n_clash_free_options >  2.50
|   |   |   |   |   |--- weights: [8.00, 0.00, 0.00, 8.00] class: another section
|   |   |   |--- course_level >  250.00
|   |   |   |   |--- asked_room_seats_left_at_open <= 9.50
|   |   |   |   |   |--- weights: [83.00, 3.00, 1.00, 60.00] class: another section
|   |   |   |   |--- asked_room_seats_left_at_open >  9.50
|   |   |   |   |   |--- weights: [65.00, 6.00, 3.00, 156.00] class: requested section
|   |   |--- course_total_requests_per_seat >  0.73
|   |   |   |--- asked_section_registered_requesters <= 4.01
|   |   |   |   |--- submit_rank <= 0.51
|   |   |   |   |   |--- weights: [2.00, 19.00, 0.00, 16.00] class: new section
|   |   |   |   |--- submit_rank >  0.51
|   |   |   |   |   |--- weights: [8.00, 4.00, 0.00, 5.00] class: another section
|   |   |   |--- asked_section_registered_requesters >  4.01
|   |   |   |   |--- weights: [0.00, 12.00, 0.00, 0.00] class: new section
|--- course_unmet_room >  7.50
|   |--- asked_room_seats_left_at_open <= 6.50
|   |   |--- asked_fill_rank <= 0.72
|   |   |   |--- major=ECE <= 0.50
|   |   |   |   |--- weights: [3.00, 4.00, 0.00, 0.00] class: new section
|   |   |   |--- major=ECE >  0.50
|   |   |   |   |--- weights: [0.00, 1.00, 0.00, 5.00] class: requested section
|   |   |--- asked_fill_rank >  0.72
|   |   |   |--- n_clash_free_options <= 1.50
|   |   |   |   |--- asked_section_requests_per_seat <= 1.44
|   |   |   |   |   |--- weights: [0.00, 67.00, 0.00, 1.00] class: new section
|   |   |   |   |--- asked_section_requests_per_seat >  1.44
|   |   |   |   |   |--- weights: [0.00, 4.00, 0.00, 1.00] class: new section
|   |   |   |--- n_clash_free_options >  1.50
|   |   |   |   |--- weights: [2.00, 4.00, 0.00, 2.00] class: new section
|   |--- asked_room_seats_left_at_open >  6.50
|   |   |--- class_level <= 3.50
|   |   |   |--- asked_section_requests_per_seat <= 0.29
|   |   |   |   |--- weights: [0.00, 0.00, 9.00, 0.00] class: rejected
|   |   |   |--- asked_section_requests_per_seat >  0.29
|   |   |   |   |--- weights: [0.00, 1.00, 4.00, 0.00] class: rejected
|   |   |--- class_level >  3.50
|   |   |   |--- weights: [0.00, 6.00, 0.00, 0.00] class: new section
```

## Inputs that matter most to the random forest

Accuracy drop on held-out requests (cross-fit test parts, averaged) when one input is shuffled.

| Input | Accuracy drop |
|---|---|
| course_unmet_room | 1.8 pts |
| course_total_requests_per_seat | 1.2 pts |
| asked_room_seats_left_at_open | 0.9 pts |
| course_level | 0.8 pts |
| rule_needs_senior | 0.6 pts |
| asked_free_seats_at_open | 0.3 pts |
| rule_below_standing | 0.3 pts |
| n_submissions | 0.2 pts |
| asked_n_clash_free_alternatives | 0.2 pts |
| class_level | 0.2 pts |
| requests_this_term | 0.2 pts |
| rule_n_prerequisites | 0.2 pts |
| asked_fill_at_open | 0.1 pts |
| asked_clash_minutes | 0.1 pts |
| has_petition | -0.0 pts |

These show which inputs the models use, not what causes staff decisions.

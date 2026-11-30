# Requested-section disagreements: aggregate screening

This report screens saved 34-input out-of-fold development predictions against the saved feature snapshot. It does not establish individual feasibility or claim that model recommendations improve allocations.

## Cohort and groups

All 930 original requests were joined by request ID; matching student pseudonym, term and recorded staff action was checked. Among them, 137 requests have recorded staff action “another section” while the tree predicted “requested section.” In 32 of those 137, both forest and boosting predicted the recorded alternative-section action.

| Group | Requests | 202520 | 202610 | 202620 | Historical labels flagged |
| --- | ---: | ---: | ---: | ---: | ---: |
| Tree requested / staff alternative | 137 | 21 | 77 | 39 | 30 |
| Of these, forest and boosting agree with staff | 32 | 4 | 16 | 12 | 9 |

These are fold-specific predictions, not predictions from the full-development refit. Student-grouped folds keep each student's requests together. Recorded labels are historical outcomes, not adjudicated evidence that the tree's action is wrong.

## Saved-input screening

| Saved feature value | 137-case group | 32-case subset |
| --- | ---: | ---: |
| Requested-section clash minutes: zero | 71 | 18 |
| Requested-section clash minutes: positive | 13 | 4 |
| Requested-section clash minutes: missing | 53 | 10 |
| Requested-section free seats at opening: positive | 68 | 14 |
| Requested-section free seats at opening: zero | 21 | 8 |
| Requested-section free seats at opening: negative | 37 | 6 |
| Requested-section free seats at opening: missing | 11 | 4 |
| Requested-section room seats left: positive | 126 | 28 |
| Requested-section room seats left: missing | 11 | 4 |

Feature counts are separate marginal counts, not intersections. Historical schedule and seat inputs can be reconstructed from final records under the approved retrospective methodology; their provenance and reconstruction assumptions must accompany interpretation. A zero in the clash feature is not proof of complete timetable coverage. Positive free or room seats are not proof of an authorized course budget, eligibility, shared-room availability, or a feasible joint plan. Negative values are retained as recorded and require source interpretation.

## Department review

Ask staff to inspect representative cases with the actual schedule, seat budgets and applicable eligibility/exception information. Record whether each proposed placement is acceptable, infeasible, potentially acceptable with missing evidence, or unresolved, with the reason and date/source references. Do not change the original historical target merely because another allocation is acceptable.

A private workbook contains all 930 model comparisons and a separate sheet for the 137 screening cases. It is not committed here. The aggregate analysis used only the locally integrity-checked original34 backup; no new model fit or allocation solver run occurred.

## Reproduce the aggregate screening

Using the trusted, integrity-verified private backup locally:

```text
python model/scripts/screen_requested_disagreements.py PATH_TO_PRIVATE_BACKUP.zip
```

The script prints aggregate counts only. Keep the ZIP and case-level results private.

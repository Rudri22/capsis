> Experiment history. The selected model is the 11-input decision tree (see `last-and-final-system/SELECTED_MODEL.md`); this documents the 18-input exploration that led there.

# Revised model (18 inputs; first called "20 input model") — experiment, not the selected model

Built on 30 November 2026 from Karen's feature-by-feature instructions for the
first course-aware tree. The selected 11-input model is unchanged. Nothing is
committed or pushed by the runner.

The model was first called the "20 input model" but has **18 inputs**: the selected
11 plus 7 revised inputs. Old features 4 and 8 were removed.

| # | Input | Rule |
| --- | --- | --- |
| 1 | `estimated_openings` | Larger of RESIS extra seats (enrolled − published limit per section, summed per course and semester, from Rudy's RESIS archive) and distinct students with a used `EA_CAP`/`EM_CAP` override. Both numbers are kept in `feature-1-resis-vs-overrides.csv`. |
| 2 | `joker` | "all sections" in the request, any-section wording in the student or department note, or no valid section preference. |
| 3 | `requested_crn_requests` | Other non-joker requests naming the same CRN. |
| 5 | `higher_priority_competitors` | Same-section competitors that are E4 when this student is not, or have equal E4 status and submitted earlier. Clashes ignored. |
| 6 | `unresolved_priority_competitors` | Competitors with unknown class level or missing/equal submission time. |
| 7 | `other_course_jokers` | Other jokers (feature 2 definition) in the same course. |
| 9 | `clash_free_alternatives` | Other sections with no hard failure and no meeting overlap with the student's other courses; overlaps with the requested course are ignored. |

Notes are linked to requests by term, course and form completion time
(`request_notes.py`); staff-added rows without a time are linked by CRN only
when exactly one untimed request matches.

## Reproduce

```powershell
.\.venv\Scripts\python.exe experiments/scripts/run_20_input_model.py --run local-output/final-comparison/original --updated-inputs local-output/course-identity-correction/updated --output local-output/revised-20-input-model-rerun
```

## Result on the same 188 Fall requests (retrospective)

| Measure | Selected 11 | Revised 20 (18 inputs) |
| --- | ---: | ---: |
| Category agreement | 100/188 (53.2%) | 127/188 (67.6%) |
| Course suggestions | 134 | 145 |
| Preferred-section matches | 77 | 108 |
| Requests without suggestion | 54 | 43 |
| Review flags | 56 | 45 |
| Room gap (points, lower is more even) | 19.75 | 18.75 |
| Earlier-term check, 202610 | 55.1% | 51.8% |
| Earlier-term check, 202620 | 61.1% | 61.4% |

Fall predictions are identical whether `estimated_openings` is its real value,
missing or zero, so the Fall gain does not depend on that input. Allocator
section choices among equal optima can differ between SciPy versions; totals
and tree predictions reproduce.

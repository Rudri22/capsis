# Fall 2026–2027 test of the frozen tree

The saved 34-input tree was fitted on 930 requests from Spring 2024–2025,
Fall 2025–2026, and Spring 2025–2026. It was scored on Fall 2026–2027 using the
saved artifact and the same feature-preparation revision. The test did not
change its weights or recommendation settings. Fall 2026–2027 had been
inspected in previous experiments, so this is a retrospective semester test.

| Test cohort | Requests | Exact matches | Exact accuracy | Always predict the requested section |
| --- | ---: | ---: | ---: | ---: |
| All scored requests | 189 | 119 | 63.0% | 128 / 189 (67.7%) |
| Students absent from the training cohort | 81 | 50 | 61.7% | 54 / 81 (66.7%) |
| Students present in the training cohort | 108 | 69 | 63.9% | 74 / 108 (68.5%) |

The same request never appears in both cohorts. Of the 240 archived Fall
requests, 51 were outside scoring: 25 unresolved, 21 not placed, three
alternate placements excluded by the existing feature/option pipeline,
one already registered, and one withdrawn.

| Department decision | Requests | Tree matched |
| --- | ---: | ---: |
| Requested section | 128 | 118 |
| Another section | 46 | 0 |
| New section | 7 | 0 |
| Rejected | 7 | 1 |

The tree agreed with the department on course access for 178 of 189 requests.
It predicted rejection for five grants and predicted a placement for six
recorded rejections. It did not improve exact agreement over the simple
requested-section baseline. This was a prediction test. The E4 preference and
section balance require a separate allocation test with verified decision-time
constraints.

The [aggregate results](semester_results.json) include the confusion matrices
and frozen artifact hash. To reproduce with the private data and saved fit:

```bash
git fetch origin refs/pull/60/head
python model/scripts/score_selected_tree.py --clean /private/clean --resis /private/resis --schedules /private/request_time --cohort /private/request_worklist.csv --fit-dir model/outputs/selected_tree --out model/outputs/fall_2026_27
```

The scorer writes a separate private advisory file. A raw tree rejection appears
as `human_intervention` in that file. Staff use the available evidence to
consider a placement, verify a constraint, or record a final decision. The raw
predictions remain available for model evaluation.

### E4 evidence check after scoring

- For EECE 332, both published sections fit the reconstructed timetable under
  either archived EECE 501 end time. Supplying the recovered count of two
  conflict-free options changes the frozen tree's recommendation from rejection
  to another section. The original form has no exact requested CRN.
- For EECE 503P, the submitted CRN points to EECE 503M. EECE 503P Section 1
  overlaps the reconstructed timetable. Section 2 has no observed conflict.
  AUB Banner identifies PHIL 200A (CRN 12828) as online with no scheduled
  meeting, and AUB's catalogue confirms that the course is self-paced. Seat
  authorization remains for staff review because Section 2 ended above its
  public registration limit.
  [Fall Banner schedule](https://www-banner.aub.edu.lb/catalog/schd_P.htm) ·
  [AUB catalogue](https://connectmc.aub.edu.lb/Registrar/catalogue2026-27/gr/Pages/cce.aspx)

This evidence check took place after evaluation. The original semester score
and saved tree remain the reference for the frozen test.

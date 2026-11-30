# Selected 11-input model vs revised 18-input model — request for department review

Experiment only. The selected 11-input model, `selected_model.json` and the
system are unchanged by this PR. All numbers are retrospective, on the same
930 training and 188 Fall requests, through the same checks and allocator.
No student-level results are included here; the model inputs are in
`last_final_data/18 input model data.xlsx`.

## What the 18-input model is

The selected 11 inputs plus 7 inputs built from the department rules Karen
explained. (A first version had 9 additions; features 4 and 8 were removed, so
the model is 18 inputs, not 20.)

| # | Input | Rule |
| --- | --- | --- |
| 1 | Estimated openings | Larger of RESIS extra seats (enrolled minus published limit per section, summed per course and semester) and distinct students with a used `EA_CAP`/`EM_CAP` override. Both are kept for checking. |
| 2 | Joker | "all sections" in the request, any-section wording in the student or department note, or no valid section preference. |
| 3 | Requests for the same CRN | Other non-joker requests naming this exact CRN. |
| 5 | Competitors known to come first | Same-section competitors who are E4 when this student is not, or equal E4 status and submitted earlier. Clashes ignored. |
| 6 | Competitors with unresolved order | Unknown class level, or missing/equal submission time. |
| 7 | Other jokers in the course | Same definition as input 2. |
| 9 | Clash-free alternatives | Other sections with no hard failure and no overlap with the student's other courses; overlap with the requested course itself is ignored. |

## Results on the 188 Fall requests

| Measure | Selected 11 | Revised 18 |
| --- | ---: | ---: |
| Category agreement with recorded decisions | 100 (53.2%) | 127 (67.6%) |
| Section suggestions | 134 | 145 |
| Requested-section matches | 77 | 108 |
| Requests without a suggestion | 54 | 43 |
| Staff-review flags | 56 | 45 |
| Suggestions with a known clash | 13 | 11 |
| Room imbalance, same 20 courses (points, lower is more even) | 19.75 | 18.75 |

Paired changes: 32 requests gain their requested section and 1 loses it; 16
requests gain a suggestion and 5 lose one.

Per category (recorded / correct): requested section 128 / 76 → 105; another
section 46 / 24 → 22; new section 7 / 0 → 0; rejected 7 / 0 → 0. The gain
comes almost entirely from recognising requested-section cases (recall 59% →
82%).

## Limits

- Always predicting "requested section" scores 128/188 (68.1%), so the 18-input
  model (127) does not beat that simple reference on category agreement.
- Earlier-term checks are mixed: 55.1% → 51.8% on Fall 2025-26, 61.1% → 61.4%
  on Spring 2025-26. The Fall improvement is not confirmed on other semesters.
- Fall has been examined many times; this is development evidence, not a test
  on new requests.
- Neither model recognises new-section or rejected requests (0 of 14).
- Fall predictions are identical when input 1 is blank, so the Fall gain does
  not depend on RESIS/override data.
- Not yet compared against the allocator without the tree under the current
  routing rules. Earlier, the tree-free allocator beat the selected 11-input
  tree (163 vs 153 suggestions).
- Input 1: RESIS and overrides disagree in most courses (overrides higher in 101
  of 145 course-semesters, equal in 9, RESIS higher in 4, RESIS only in 31).
  EECE 442 in Fall 2025-26 shows 101 extra seats in RESIS against 33 overrides.
- The model treats no-preference requests as jokers; the allocator still treats
  only explicit "all sections" requests as jokers.

## Files

`experiments/scripts/request_notes.py`, `input_20_features.py` and
`run_20_input_model.py` hold the exact input definitions and the runner. They
are for review: running them needs the local selected-model, shared-course and
joker-routing changes that are not on this branch yet.

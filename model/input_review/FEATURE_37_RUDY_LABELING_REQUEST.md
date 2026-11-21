# Rudy: label elective support for the student's own focus area

Karen requests your department review of proposed feature 37,
`elective_supports_student_focus_area`, for the same 930 development requests.
Please return the completed case-level review privately and reply on this PR
with results, evidence gaps and your recommended labeling rules.

## Definition and department relevance

Does the requested elective support this particular student's declared or
intended focus area at the time of the request?

Karen previously reported additional preference for E4 students requesting
electives supporting their own focus area, including electives optional for
graduation. Keep graduation priority separate. Label the focus match for all
students; do not bake E4 status into this field or infer a match from standing.
Year remains available in the existing class/annual-graduation inputs.

The existing `rule_focus_area` identifies a major-level catalogue list. It does
not identify an individual student's chosen area. Choosing a course, sharing a
major or having an interest in a topic does not by itself establish the match.

| Value | Required evidence |
| --- | --- |
| 1 | The requested course is an applicable elective, the student's declared/intended focus is recorded, and the statement or applicable course-to-focus evidence supports the match. |
| 0 | Applicable evidence establishes that the requested elective does not support the student's recorded focus. |
| Blank/unknown | Missing focus, uncertain course role, unclear match, conflicting statements or insufficient source context. |

Please distinguish a direct request-linked declaration from an official program
record and document which you accept for this field. If a declaration already
explicitly connects the requested elective to the student's own focus, cite it;
do not invent a separate degree audit. If a catalogue mapping is needed, cite
the correct term/program edition and record individual applicability.

Confirm how the department wants a definitely compulsory course coded for this
elective-only question. Until that rule is documented, leave the value blank
with `applicability=not_applicable` and explain it, rather than inventing a No.
Do not force unknowns into No just to produce a binary value on every request.

## Available worklist and source access

The full 930-request worklist, 152 masked original Notes excerpts, 1,616 source
cell references and source coverage are already committed in
[department_feature36_review](department_feature36_review/README.md).
They are inherited from private PR #60 at commit
`7b8de0d0877a5082b2d790e455ce3601027e5864`. No additional Drive handoff,
feature snapshot or training export is needed to generate this review form.

Run this from the repository root, using any project Python 3.10+ environment:

```powershell
python model/input_review/prepare_feature37_review.py
```

It uses only the standard library and the already-shared CSVs. It checks their
manifest hashes, keeps exactly the same 930 identities and writes:

`model/input_review/outputs/09_feature37_focus_review/feature37_rudy_review.csv`

The output is blank/pending and excludes original actions, automatic suggestions,
feature-36 labels and previous reviewer answers. The source filenames/locations
are recorded in its manifest. Use `original_student_note_ids` and `source_index_ids`
to find excerpts and additional source cells. Preserve all existing project keys.

The source scan has 152 linked original Notes excerpts, all from 202610; some
identify software, RF or networking interests. That does not mean 152 confirmed
focus matches. 305 requests have no linked scanned cells, including the 182
from 202520 whose configured original workbooks were unavailable in Karen's scan.
You may consult genuinely available department archives; otherwise record the gap.
Staff/copy text is indexed but withheld from the packet to avoid exposing final
decisions. Record honestly if consultation exposes an outcome.

## Return requested

For each completed request record:

- Requested course role and source; normalized personal focus area, declaration
  status, source evidence IDs/reference and exact quote.
- Course-to-focus match basis/reference/quote; 1/0/blank, applicability and reason.
- Actual reviewer identity, timezone-aware review date, prior outcome exposure,
  supported source-availability/cutoff metadata and evidence gaps.

Set `review_status=reviewed` only after review. A reviewed unknown must explain
the gap; untouched rows remain pending. Do not invent historical timestamps or
let the claim row authenticate its own cutoff. Content labeling and historical
training eligibility remain separate. No cutoff is supplied by the blank form.

Return `feature37_rudy_review.csv` privately to Karen. Keep your individual
answers separate from Reviewer B until their independent answers are locked.
Please reply on this PR with Yes/No/reviewed-unknown/not-applicable/pending counts,
source coverage, handling of compulsory courses, uncertain interpretations and
the next practical step. This PR does not automatically ingest your return.

## Scope and current local feature context

Karen's current local working export has 36 inputs: the original 34,
`graduating_this_academic_year` and the approved `binary_graduation_need_policy`
(414 Yes, 516 No). The earlier blank individual-timing proposal is no longer
her active input 36. The repository's inherited older feature-36 setup is not
changed by this narrowly scoped request; this worklist does not depend on it.

Feature 37 is proposed, not populated or added to the active model yet. No
student data is newly uploaded here: the task reuses the already-approved
masked packet. Original inputs/targets, private pilot answers and models are
unchanged. No model training or held-out/live-semester scan is requested.

The assistant prepared the review generator and synthetic boundary checks;
no real feature-37 review file, labels or test execution are claimed locally.
Use CI results on the actual PR head for the synthetic checks.

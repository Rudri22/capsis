# Rudy: complete the feature-36 comment labeling review

Requested by Karen, 21 November 2026. This follow-up builds on PR #59 and
[Rudy's instruction](https://github.com/Rudri22/capsis/pull/59#issuecomment-7062717975)
to assess each request on its own evidence and keep unsupported values unknown.

## Requested department work

Please review all 930 development requests for
`course_needed_to_graduate_on_time`. Karen has explicitly confirmed in the
conversation that a request-linked student's graduation-need declaration is
sufficient for the comment-based label. This is Karen's confirmed instruction;
we are asking you to document your department interpretation and label the
individual requests accordingly. The code is a conservative first pass, not
your completed review or approval.

| Value | Comment-based interpretation |
| --- | --- |
| 1 | The request-linked statement establishes graduation need or that missing this course in this term risks delaying graduation. |
| 0 | The statement explicitly establishes that this requested course is not needed for graduation on time. |
| Unknown/blank | No sufficient statement, unclear meaning, conflicting sources, missing source, or ambiguous request linkage. |

Please review unmatched wording, abbreviations, last-opportunity timing and
concentration statements manually. An optional focus-area preference remains
separate from graduation need. Do not infer 0 from silence, E1/E2/E3 standing,
available seats or rejection; do not infer 1 from approval, E4 or catalogue
classification. Do not propagate a pilot answer to similar requests.

## Current executed evidence

Karen ran the v1 scan locally. Its saved report records 930 request rows,
5 Yes, 0 No and 925 unknown. It inspected 11 available configured development
workbooks and retained 2,327 cells/comments, including copies. Cells link to
625 requests; 305 requests have no linked scanned cells. The configured
original workbooks for all 182 requests from 202520 were unavailable.
These figures do not establish complete historical source coverage.

Manual review verified the five positive claims against original master Notes
cells. It also identified a last-fall/annual-offering declaration missed by v1.
The v2 rule and regression recognize a declaration naming the requested course;
the updated real-data run has not been executed at this handoff. A statement
about completing a concentration "in time" remains unknown without clarification
that the timing concerns graduation. Please decide any remaining ambiguous cases
and document the rule used. No individual pilot answers are reproduced here.

## Access before labeling

The full-cohort exports and source comments are private local files; they are
not attached to this PR. The repository's shared 18-case packet is insufficient
for a full-cohort review. Please confirm you have authorized access to the
matching local exports and department sources, or specify a private handoff
channel to Karen. Do not claim the 930-request task is complete without them.

Coordinator prepares a private outcome-free review packet from:

- `outputs/06_graduation_need_comment_labels/request_comment_review.csv`:
  exact existing request/student/course/term keys, initial values and evidence IDs.
- `comment_evidence.csv`: source text and workbook/sheet/cell references.
  Coordinator must separate resolution/outcome material before an independent review.
- `source_scan/coverage.csv` and `source_scan/manifest.json`: missing sources,
  extraction limits and source hashes.

These paths are relative to `model/input_review`. The v2 output may be used
instead once run and identified by its manifest. Do not give Reviewer B
Reviewer A's judgments or the model's suggested values before B's answers are
locked. Existing pilot/private source material must stay in the authorized
private channel. No new full-cohort CSV exception is added to gitignore here.

## Return requested from Rudy

Return a private `feature36_rudy_review.csv` containing exactly one row per
original request, preserving its request_id/student/term_code/course text.
Include the following columns:

`request_id, student, term_code, course, course_needed_to_graduate_on_time,
source_evidence_ids, source_reference, source_quote, labeling_reason,
review_status, reviewer_id, reviewed_at, historical_outcome_seen,
source_available_at, prediction_cutoff, cutoff_reference, cutoff_verified_by,
evidence_gaps`

Use 1/0/blank, status reviewed or pending, and timezone-aware actual review
time. Cite the exact source and explain every known value; for unknowns record
the missing information. Do not invent dates or mark all cases reviewed merely
because the file contains 930 rows. Record outcome exposure honestly. If source
availability or independent historical cutoff is unavailable, leave those
fields blank and flag the timing gap. Establish/freeze cutoffs separately;
the label row must not authenticate its own cutoff.

Please reply on the new PR with overall Yes/No/unknown/pending counts, source
coverage, evidence gaps, any corrected labeling rule and the next practical
step. Return the case-level file privately. The return format is a handoff
specification; this PR does not automatically ingest or validate that returned file.

## Training boundary and reproducibility

The comment-based 36-input file is a review export. Every current claim remains
ineligible for historical training until availability/cutoffs are verified.
The stricter existing evidence validator and separate timing-guarded export
remain unchanged. Original 35 inputs and decision targets are preserved; no
model fitting, evaluation, protected-term scan or allocator change is requested.

Run the documented synthetic checks and v2 scan from a checkout containing the
authorized private frozen inputs. Supply `--raw-root`, `--source-dir` and
`--frozen-run` for the department's local locations if they differ. Defaults
refer to Karen's existing local directory layout.

```powershell
# From the repository's model directory, with the project Python environment active:
python -m pytest tests/test_graduation_comment_rules.py tests/test_department_comment_scan.py -q
if ($LASTEXITCODE -eq 0) {
    python input_review/label_graduation_need_comments.py --out input_review/outputs/06_graduation_need_comment_labels_v2
}
```

Only syntax/import-help checks were run by the assistant. Karen executed the
earlier v1 command. The new v2 tests and full data run have not been executed
locally by the assistant; GitHub CI results must be checked on the actual PR head.

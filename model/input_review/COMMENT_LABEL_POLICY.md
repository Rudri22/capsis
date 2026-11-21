# Comment-based feature-36 review

On 21 November 2026 Karen confirmed in this conversation that request-linked
student declarations of graduation need are sufficient for labeling, and asked
for all 930 requests to be rechecked against department-held comments.
Current policy ID: `request_linked_student_master_notes_v3`.
Version 2 also recognizes the manually located declaration that it is the
student's last fall and the named requested course is offered only in fall.
This is accepted as a declared last opportunity under the same instruction;
the course's actual offering cycle is not independently authenticated here.
Concentration completion "in time" alone remains unknown because the text
does not establish that the timing concerns graduation. A general statement
about being late or wanting to graduate on time also remains unknown unless
the student ties the delay to missing the requested course.
This records Karen's instruction; it does not invent an independent signed
department policy or reclassify all comments as verified staff records.

The previous degree-audit requirements do not apply to interpreting the chosen
declaration-based labels. The requirement that a historical model input be
available before its prediction/decision still applies.

`label_graduation_need_comments.py` scans the configured available development
workbooks again using the existing source mapper, retaining request Notes,
extra/staff columns, native Excel notes and threaded comments. Automatic
suggestions use the original master form Notes linked to the request.
Copies, staff columns and native annotations remain in the evidence audit
for manual review of their authorship and meaning.
The existing scanner may lack a source workbook or be unable to link a cell;
its coverage and warnings are retained, so 930 reviewed rows do not mean 930
requests have complete archived source coverage.

Explicit request-linked need/delay declarations can supply 1. Explicit statements
that graduation on time is possible without the requested course can supply 0.
Missing, ambiguous, conflicting, hypothetical or other-course statements stay
unknown. "Graduate students only" is not a graduation-need statement. Standing,
course lists, original outcomes and Rudy's private pilot answers never supply
values. A date of graduation alone does not necessarily establish course need.

The rules are intentionally narrow text rules. They do not replace human
interpretation of unmatched language. Every matched claim retains the full
source text, source kind, workbook/sheet/cell and rule reason; inspect those
before accepting a release. No labels propagate to another student or request.

The command produces `comment_labeled_36_review.csv`, preserving all original
35 input values and targets and appending comment-based feature-36 values.
`request_comment_review.csv` is an outcome-free per-request review index;
`comment_evidence.csv` retains source text, which may include resolution details.
These files stay in ignored local outputs and must not be shared wholesale with
Reviewer B while their independent answers are pending.

All comment-derived rows currently have training_eligible=no because their
historical availability and independent cutoffs have not been authenticated.
The separate `timing_guarded_review` export retains unknown values under the
existing historical evidence validator. Neither the validators nor historical
cutoff records are bypassed or filled with invented timestamps. No model is
trained or scored. This new source-policy review does not rewrite original
inputs/targets or the protected/live semesters.

Karen runs synthetic rule checks and the actual source scan from her terminal:

```powershell
Set-Location 'C:\Users\user\Documents\Codex\2026-11-15\new-chat-2\work\capsis-data-evidence\model'
& 'C:\Users\user\anaconda3\envs\capsis-gnn\python.exe' -m pytest tests/test_graduation_comment_rules.py tests/test_department_comment_scan.py -q
if ($LASTEXITCODE -eq 0) {
    & 'C:\Users\user\anaconda3\envs\capsis-gnn\python.exe' input_review/label_graduation_need_comments.py
}
```

Existing output directories are not overwritten. The report records actual
Yes/No/unknown counts and missing sources after execution. The assistant has
prepared these files and has not run this real-data scan or these tests.

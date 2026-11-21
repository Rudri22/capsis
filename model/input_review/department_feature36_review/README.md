# Rudy's full feature-36 labeling packet

Karen explicitly authorized sharing the material needed for this task on
21 November 2026. This masked packet is shared in the existing private CAP-SIS
repository for Rudy's department review, as a follow-up to PR #60. No Drive
upload is claimed. Please use the files here rather than waiting for a separate
frozen-feature snapshot: this is the outcome-free-worklist handoff alternative
you requested.

## Start here

1. Download this directory from the PR branch, or pull the branch.
2. Open [request_worklist.csv](request_worklist.csv). It contains all 930 original
   development requests, with blank feature-36 answers and pending review status.
3. For each request, use `original_student_note_ids` to find its masked original
   Notes text in [source_excerpts.csv](source_excerpts.csv). Use `source_index_ids`
   and [source_index.csv](source_index.csv) to locate other original source cells
   in your authorized workbooks if more context is needed.
4. Complete a separate copy named `feature36_rudy_review.csv`. Preserve the
   original request/student/term/course keys, cite source IDs and explain 1/0.
   Record unknowns and missing information explicitly. Read the guide below.
5. Reply on PR #60 with counts, gaps and your conclusion. Return the completed
   case-level file privately to Karen; keep Reviewer A answers separate from
   Reviewer B until B's independent answers are locked. Do not overwrite or
   commit your answers over this blank shared worklist.

## Files and actual coverage

| File | Contents |
| --- | --- |
| request_worklist.csv | 930 exact original request identities, recorded major/year, source IDs, blank review fields |
| source_excerpts.csv | 152 original student Notes excerpts, each linked to its request and original workbook/sheet/cell |
| source_index.csv | 1,616 linked source-cell references; staff/copy text is withheld rather than exposing resolution actions |
| source_coverage.csv | Which configured development workbooks were found or missing |
| independent_cutoff_template.csv | 930 matching identities; cutoff dates, references and verifiers blank |
| manifest.json | Packet/source hashes, exact cohort counts, masking/omission scope and recorded authorization |

The cohort is 182 requests from 202520, 463 from 202610 and 285 from 202620.
There are linked scanned cells for 625 requests and none for 305 requests.
Only 152 requests have a linked original student master Notes excerpt in this
saved scan, all from 202610. The configured original 202520 workbooks were
unavailable. Missing source coverage is not evidence of no graduation need.
Use your authorized archives to fill genuine gaps; otherwise leave unknown.

Copies and staff/resolution annotations remain discoverable by source location,
but their text is not bundled. No final action columns, model predictions,
automatic suggested labels, original 35-input matrix or private pilot answers
are supplied. A student note may itself mention earlier registration or a
department discussion; record any outcome exposure honestly rather than claiming
that a source's content was independently certified blind.

Student self-identification, contact/long-identifier patterns and named
faculty/staff references are masked where detected. An unrelated family-health
detail was removed. Each changed excerpt records the masking type. Course codes,
academic years and substantive need/timing wording are retained. Consult the
original cited source privately if a masking boundary matters for interpretation.

## Labeling guide

Karen confirmed that request-linked student declarations of graduation need
are sufficient for the comment-based label. You are asked to apply and document
your department interpretation, including wording the automatic rules missed.

| Answer | Meaning |
| --- | --- |
| 1 | This request's source connects missing the requested course in this term to delayed graduation or establishes the need to take it to graduate on time. |
| 0 | This request's source explicitly establishes that timely graduation does not require this course in this term. |
| Blank, reviewed with evidence_gaps | Reviewed, but not enough evidence to decide. |
| Blank, pending | You have not yet completed review of this request. |

An optional focus-area preference, catalogue requirement, E4 standing, approval,
rejection or absence of a comment supplies no automatic answer. Assess every
request separately; do not propagate the 18 provisional pilot judgments.
A general wish to graduate on time needs a connection to this particular course.
Explain interpretations of last-opportunity or concentration-timing statements.

For a known label complete `source_evidence_ids`, `source_reference`,
`source_quote` and `labeling_reason`. Every completed review needs
`reviewer_id`, actual timezone-aware `reviewed_at`, `historical_outcome_seen`
(yes/no/unknown) and `review_status=reviewed`. For an unknown, record the gap.
Do not invent review dates, quote masked material as a degree audit, or mark
pending rows as completed merely to report 930 reviews.

## Historical timing remains separate from the content label

No historical prediction cutoffs have been established in this packet. Do not
invent them or use a later file-export time as proof of source availability.
Use the independent cutoff template to record genuine archived request/batch
cutoffs, references and verifiers, then freeze that artifact separately.
Record `source_available_at` when supported. Leave missing fields blank and
explain the timing gap. The claim row cannot verify its own cutoff.

Your content review can proceed while these gaps are recorded. The completed
file is not automatically admitted to historical training. Original 35 inputs,
decision targets, strict evidence checks and the model remain unchanged.
No final holdout/live semester was scanned and no retraining is performed here.

## Optional file integrity check

From this directory, with Python available:

```powershell
python -c "import hashlib,json; from pathlib import Path; m=json.loads(Path('manifest.json').read_text()); assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in m['output_sha256'].items()); print('Packet CSV hashes match')"
```

The source cohort and scan are identified by hashes in the manifest. You do not
need to reconstruct model features or fit a model to review these source-linked
requests. Please confirm receipt and any source access gaps on PR #60.

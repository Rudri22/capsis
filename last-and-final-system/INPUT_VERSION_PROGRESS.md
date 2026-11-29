# Input-version comparison: implementation and remaining evidence gaps

Model-training experiments are documented in `MODEL_TUNING.md`. Nested
student-grouped tuning, chronological training-term selection and a labelled
constant-category allocator comparator were evaluated separately. No fitted
baseline, input schema, label, inference default or staff-review policy was
replaced. Improved training scores did not reliably transfer to Fall; report
the full tradeoffs rather than calling the model weakness solved.

Capacity population bug corrected locally: `replay_capacity.py` retains
noncohort seats, validates section-count conservation, and combines observed
overlapping room meetings. The same frozen trees can be replayed with this
corrected resource population; they do not need retraining for this fix.
Earlier allocation/capacity results are superseded. Existing tree-category
agreement remains a description of those frozen predictions, with the same
historical data limitations. Archive snapshot timing remains unverified.

The four-configuration runner is `run_input_comparison.py`; see
`BRANCH_EXECUTION.md`. It preserves the approved feature schemas, training
cohort, Fall cohort and labels, and records model and intermediate fingerprints.
It runs PR #53 checks without allocating before the trees, then runs the
existing PR #53 allocator on each model's predictions. No generated models,
student-level checks or test results should be committed.

Reconciliation now establishes 928 of 930 source-form matches. Of the initial
24 unresolved requests, 20 have unique, nonempty, exact reconstructed timetable
matches for the same course; one further request is resolved through the
same student's corroborated identity, and one through a unique staff profile.
Two indistinguishable staff records remain ambiguous. They are never assigned
raw identities. All 930 requests remain in the experiment using the approved
reference and unknown source-only fields for the unresolved records. Missing
timetables are never treated as clash-free, including E1 students.

The updated variant recalculates three existing clash-comparison features. A
hard failure excludes a candidate from the clash-free count; an unknown R5
check leaves that candidate unknown. Known clashes remain advisory and can be
allocated at lower priority. Other warnings remain visible and do not certify
full eligibility. Training reconstructions cannot certify request-time clash
status, so their counts and durations remain unknown. Labels and the other 31
approved inputs are unchanged. Candidate enumeration applies the branch's
existing form-only CRN and late-section exclusions and verified term aliases,
and must reproduce every approved training section count before proceeding.

The report compares category agreement, section proposals and agreement,
review reasons, known/unknown proposal clashes, switches, estimated occupancy
and course occupancy spread over a common inventory. These are retrospective
projections; neither label agreement nor estimated balance establishes quality
in a live department. Source identity ambiguity, historical seat reconstruction,
unverified restrictions and timetable completeness remain evidence limitations.

## Previous checkpoint

The branch runs the existing retrospective Fall comparison. The version that
updates tree inputs after preliminary checks has not yet been completed or
evaluated with the current organized data. Do not treat earlier experimental
reports, or differences in predictions after inspecting Fall, as a fresh test.

The first current-data training identity audit linked 906 of 930 training
requests to source forms by the verified mapping. For 24 requests it did not
establish a unique source-form match with that method; this does not mean that
their timetables are missing. Investigate those matches before building the
new training features. The audit can be repeated with:

```powershell
.\.venv\Scripts\python.exe last-and-final-system/audit_training_request_matches.py
```

`audit_precheck_options.py --run <local-fall-run>` counts the current Fall
candidate-check statuses. A warning is not proof of feasibility. Prerequisite
checks are off and clashes are warnings, following the approved policy.

Next: finish and verify the training matches; apply the same checks to the
training and Fall candidate sections; recalculate affected inputs without
assuming unknowns pass; train both 34- and 11-input variants; run each through
the allocator on the same 188 requests; and compare predictions, section
proposals, staff reviews and balance. Do not commit generated results.


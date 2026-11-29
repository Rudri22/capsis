# Input-version comparison: work in progress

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


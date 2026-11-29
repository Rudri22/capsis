# Running the retrospective Fall comparison

From the repository root, with Python 3.12 available:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r last-and-final-system/requirements-reproducible.txt
.\.venv\Scripts\python.exe last-and-final-system/run_fall_replay_from_branch.py --output local-output/fall-run
```

On macOS or Linux, use `python3.12 -m venv .venv` and `.venv/bin/python` instead. Choose a new output directory for each run; the program refuses to overwrite an existing one. The generated models, intermediate files and results stay in that directory. Do not commit generated student-level results.

The command verifies the selected Fall requests against their forms, retrains the two trees on the approved 930-request data, prepares the Fall inputs, runs feasibility checks, obtains each tree's predictions, and produces joint allocator proposals for 188 Fall requests. It uses the three confirmed request corrections and the organized timetable with identified grants removed. Unknown meeting times stay unknown. No student is registered and no section is actually opened.

This reproduces the previous **retrospective comparison**, whose Fall outcomes have already been inspected. The current training command uses the approved 34-input training file as prepared; it does not recalculate those inputs using the preliminary joint-optimizer checks on the 930 training requests. The Fall feature preparation also reproduces the earlier feature calculation rather than recalculating option counts from preliminary checks. Completing and validating those changes is necessary before calling this the final approved pipeline.

The source-table step reads recorded registrations and decisions to reproduce the historical comparison and evaluate results. The seat estimates depend on historical department records and the stated department rule; they are not an independently verified snapshot of every seat at each request time. Some intermediate data includes outcomes. Do not use it as live prediction-time evidence without reviewing how every feature is obtained.

For the data audit only, run `python last-and-final-system/audit_branch_inputs.py`. The branch contains historical course, section, meeting and room tables in `last_final_data/other data/resis source tables.zip`. The audit checks all 188 selected matches using the separately supplied request-file fingerprint and does not export the identity mapping.


# Running the approved tree training from this branch

From the repository root, with Python 3.12 available (the version used for verification):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r last-and-final-system/requirements-reproducible.txt
.\.venv\Scripts\python.exe last-and-final-system/audit_branch_inputs.py
.\.venv\Scripts\python.exe last-and-final-system/train_from_organized.py --output local-output/models
.\.venv\Scripts\python.exe last-and-final-system/prepare_fall_timetables.py --output local-output/fall-timetables
```

On macOS or Linux, use `python3.12 -m venv .venv` and `.venv/bin/python` instead. The output directory must not already exist: choose a new path for each run. This step reads the approved 930-request file, selects tree depth using student-grouped folds, and retrains both the 34-input and 11-input models. It does not use Fall outcomes for training. The files it generates are local outputs; do not commit generated student-level results.

The audit matches the 188 organized Fall requests to their original forms in memory and checks their fingerprint against the separately supplied request file. It does not export the identity mapping. The RESIS archive under `last_final_data/other data/` contains course, section, meeting and room metadata from the historical source snapshot, not student-level data.

The timetable command converts the organized Fall reference into enrollment and meeting tables. It checks the confirmed no-fixed-meeting entries against the separate user-confirmed policy and retains genuinely unknown times as unknown. It does not add decisions back into the timetables.

**Full replay status:** These commands train the trees and prepare the Fall timetables, but they do not run the full system. The optimizer's updated Fall features, clash checks and allocator inputs still need a branch-only generation step and an end-to-end verification. The guarded old replay scripts intentionally refuse to run using stale working files. The approved training CSV already contains prepared inputs; this training command does not rerun the joint optimizer on the 930 requests. Do not describe this as a completed end-to-end optimizer  tree  allocator run.


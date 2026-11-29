# Running the retrospective Fall comparison

Capacity correction: the replay now subtracts only the selected cohort's
recorded seats from archived enrollment and protects all other seats. This is
a conditional retrospective reconstruction, not verified request-time occupancy.
It replaces the incorrect use of an all-override subtraction followed by adding
only selected-cohort proposals. Earlier capacity-based outputs are superseded.
Each run saves a section conservation table, physical room/day/time resources,
and checks that neither its main nor historical-expansion proposals add seats
beyond the recorded remaining room capacity. Overlapping meetings and other
courses sharing the room are included. Original negative estimates stay flagged;
proposed switch releases are not spent before confirmation.

## Four configurations with preliminary input recalculation

After installing the requirements below, run:

```powershell
.\.venv\Scripts\python.exe last-and-final-system/run_input_comparison.py --output local-output/input-comparison
```

Choose a new output directory. This trains original/updated 34-input and
11-input trees independently, using the same student-grouped development folds
and the same 930 training / 188 Fall requests. Model depth selection never uses
Fall labels. The command saves a private HTML report with all four section
proposals, review explanations and common-inventory projected balance measures.
Generated outputs are ignored by Git; do not force-add them.

The updated version recalculates `n_clash_free_options`,
`asked_n_clash_free_alternatives` and `asked_clash_minutes` after pinned PR #53
checks. Every other approved input, identity and outcome stays unchanged.
These are observed clash comparisons among options without hard failures, not
certification of full eligibility: restriction, seat and completeness warnings
remain recorded separately. Prerequisites stay off; clashes stay advisory.
The number of physically listed sections, its time/fill ranks and historical
seat values retain their existing meanings rather than being renamed as
verified feasible sections.

The source reconciliation establishes 928 matches. Two identities remain
ambiguous; all 930 approved rows stay in training. Those two requests use only
their approved reference fields and established request-specific preferences,
with no inferred raw identity, CRN, timestamp, notes or override history.
The local manifest identifies them. Empty timetables never establish identity.
Every training candidate count must equal the approved listed-section count.

The historical checker treats training timetable reconstructions as uncertain,
so they cannot establish request-time clash-free counts or durations. This
material difference in evidence quality from Fall is part of the experiment.
The report must not be presented as a complete source-identity validation or
an independent prospective test. Later records still contribute to existing
static features and allocator estimates. The current allocator's inherited
Fall E4 preference is retained for comparability, alongside Spring E4 priority;
it is not a new policy decision made by this input comparison.

Run focused tests with `python -m pytest last-and-final-system -q` after
installing pytest. The standalone audit is
`python last-and-final-system/audit_training_request_matches.py --reconcile`.

## Original-input reproduction only

From the repository root, with Python 3.12 available:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r last-and-final-system/requirements-reproducible.txt
.\.venv\Scripts\python.exe last-and-final-system/run_fall_replay_from_branch.py --output local-output/fall-run
```

On macOS or Linux, use `python3.12 -m venv .venv` and `.venv/bin/python` instead. Choose a new output directory for each run; the program refuses to overwrite an existing one. The generated models, intermediate files and results stay in that directory. Do not commit generated student-level results.

The command verifies the selected Fall requests against their forms, retrains the two trees on the approved 930-request data, prepares the Fall inputs, runs feasibility checks, obtains each tree's predictions, and produces joint allocator proposals for 188 Fall requests. It uses the three confirmed request corrections and the organized timetable with identified grants removed. Unknown meeting times stay unknown. No student is registered and no section is actually opened.

This command reproduces the previous **retrospective original-input comparison**, whose Fall outcomes have already been inspected. It uses the approved training file as prepared. Use the four-configuration command above for preliminary input recalculation.

The source-table step reads recorded registrations and decisions to reproduce the historical comparison and evaluate results. The seat estimates depend on historical department records and the stated department rule; they are not an independently verified snapshot of every seat at each request time. Some intermediate data includes outcomes. Do not use it as live prediction-time evidence without reviewing how every feature is obtained.

For the data audit only, run `python last-and-final-system/audit_branch_inputs.py`. The branch contains historical course, section, meeting and room tables in `last_final_data/other data/resis source tables.zip`. The audit checks all 188 selected matches using the separately supplied request-file fingerprint and does not export the identity mapping.


# Run the current CAP-SIS system

Use Python 3.12 from the repository root. Preserve the existing source-data
paths. Staff-confirmed request-time availability is recorded in
`INPUT_VERSION_PROGRESS.md`; existing missing fields remain unknown.

## Set up

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r last-and-final-system/requirements-reproducible.txt
.\.venv\Scripts\python.exe -m pip install pytest
```

## Selected 10-input system (one command)

For the selected 10-input model, use:

```powershell
.\.venv\Scripts\python.exe last-and-final-system/run_selected_from_branch.py --output local-output/selected-system-run
```

This prepares shared sources, builds the updated inputs, builds the seven
competition inputs, trains the 10-input model, and runs checks -> tree ->
allocator on the 188 Fall requests. See [SELECTED_MODEL.md](SELECTED_MODEL.md)
for the inputs, recipe and per-step commands. It never registers a student or
opens a section. The commands below retain the historical 34/11 comparison
workflow.

## Historical 34/11 comparison replay

```powershell
.\.venv\Scripts\python.exe last-and-final-system/prepare_inputs.py --output local-output/system-run/original
.\.venv\Scripts\python.exe last-and-final-system/train_from_organized.py --output local-output/system-run/original/models
.\.venv\Scripts\python.exe last-and-final-system/run_prepared_fall.py --run local-output/system-run/original --models local-output/system-run/original/models
```

Choose a new output directory. `prepare_inputs.py` validates source
fingerprints and rebuilds Fall features and clashes (it trains nothing);
`train_from_organized.py` then trains both approved 34/11-input comparison trees
on 930 requests, and `run_prepared_fall.py` produces joint allocator proposals
on the same 188 Fall requests. Fall outcomes were previously examined: this is
retrospective replay, not an untouched test. No student is registered and no
section is opened.

## Optional updated inputs

Using the original run above:

```powershell
.\.venv\Scripts\python.exe last-and-final-system/prepare_updated_inputs.py --run local-output/system-run/original --output local-output/system-run/updated
.\.venv\Scripts\python.exe last-and-final-system/train_from_organized.py --output local-output/system-run/updated/models --updated-inputs local-output/system-run/updated
.\.venv\Scripts\python.exe last-and-final-system/run_prepared_fall.py --run local-output/system-run/original --models local-output/system-run/updated/models --updated-inputs local-output/system-run/updated --results-output local-output/system-run/updated/results
```

On macOS/Linux use `.venv/bin/python`. Outputs refuse to overwrite prior runs.
An updated model must receive the matching verified updated inputs. Passing an
explicit model directory determines which fitted configuration is evaluated;
these comparison commands do not replace the selected updated 10-input model.

## Capacity and policy checks

The selected [tree-extension policy](TREE_EXTENSION.md) checks and reserves fixed
requested recommendations first. Only alternatives and explicit any-section
jokers enter the section allocator; joker permission overrides every original
tree category. The current cohort yields 73 allocator inputs and 134 full-system
suggestions across all 188 requests. See the saved `tree_extension_11.json` for
the complete partition and reservation audit. These totals describe different
stages and must not be added together.

The replay retains noncohort seats and saves `capacity_snapshot.csv`,
`room_resource_inventory.json` and audits for both model schemas. It checks
main proposals and historical-expansion scenarios against recorded remaining
room capacity, including partial meeting overlaps and other room users.
Original negative estimates remain flagged. Switch releases are not spent
before confirmation. Historical archived counts and expansion evidence do not
authorize new seats automatically. See `ALLOCATOR_RULES.md` for policy.

The replay also saves `combined_timetable_34.json` and
`combined_timetable_11.json` for main, expansion and tentative tie plans. New
proposals for the same known student are checked together across every supplied
meeting version. Known clashes remain advisory and reduce priority after access
and E4 academic priority; unknown comparisons stay unknown. A suggestion can
therefore also carry a staff-review flag. Reports distinguish review flags from
requests without any suggestion. The pinned PR #53 engine is unchanged.

## Verification and audits

```powershell
.\.venv\Scripts\python.exe -m pytest last-and-final-system -q
.\.venv\Scripts\python.exe last-and-final-system/audit_branch_inputs.py
.\.venv\Scripts\python.exe last-and-final-system/audit_training_request_matches.py --reconcile
```

The source audit does not export the identity mapping. Generated models,
intermediate files and student-level results stay in ignored `local-output/`.

## Model selection and experiments

Rudy's review page, aggregate results and optional experiment commands are in
[experiments](../experiments/README.md). The four-configuration comparison is
`experiments/scripts/run_input_comparison.py`. System modules do not depend on
that folder, so it can be removed after the final model is selected.

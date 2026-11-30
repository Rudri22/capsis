# CAP-SIS system before model selection

This folder holds the current system: preliminary checks, an approved decision
tree and the pinned PR #53 joint allocator. The final model has not yet been
selected. Experimental analysis and model-selection tools are separated into
[experiments](../experiments/README.md), where Rudy can review their results.

## Run the system

Read [BRANCH_EXECUTION.md](BRANCH_EXECUTION.md) for preparation, training and
replay commands. [ALLOCATOR_RULES.md](ALLOCATOR_RULES.md) records the approved
department policy; [INPUT_VERSION_PROGRESS.md](INPUT_VERSION_PROGRESS.md)
describes supported input preparation and remaining source gaps.

The active portable entry point is `run_fall_replay_from_branch.py`. It rebuilds
the prepared Fall evidence from organized branch inputs and runs both approved
schemas. `train_from_organized.py` trains the 34-input and 11-input models;
`prepare_updated_inputs.py` prepares the optional updated inputs.
`run_prepared_fall.py` accepts an explicit model directory and matching inputs.
`system.py` runs checks, prediction and allocation. Older guarded entry points
remain historical; use the portable commands in the execution guide.

`proposal_timetables.py` checks the combined new suggestions for each known
student. `advisory_clashes.py` uses internal soft resources with the unchanged
PR #53 optimizer to reduce clash priority without making clashes a hard blocker.
Already-held requested sections require review for every tree category.
The tree fixes the requested CRN. The allocator selects a CRN for another-section
recommendations using the same shared seat, room and timetable checks.

## What stays fixed

- PR #53 preliminary checks run before prediction, followed by the joint allocator.
- The approved 34/11 input schemas, labels, 930 training requests and 188 Fall requests remain unchanged.
- Prerequisite checks remain off; known clashes remain advisory and reduce priority.
- E4 priorities and section-specific historical expansion rules follow the policy file.
- Rejection and new-section predictions require staff review. No registration or section opening is executed automatically.
- `replay_capacity.py` protects noncohort seats, conserves archived section counts and checks every modeled overlapping room resource.
- Missing values and unresolved identities remain unknown. No smaller lab groups or inferred identity matches are introduced.

Staff-confirmed request-time data availability was recorded on 30 November
2026. Source data remains in [last_final_data](../last_final_data/README.md).
Generated models and student-level results stay in ignored `local-output/`.

## Independence from experiments

System modules do not import the optional `experiments/` folder. Run system
checks with `python -m pytest last-and-final-system -q`. Run optional experiment
checks with `python -m pytest experiments -q`. Both may be tested together.
After a model is chosen, the selected artifact and preparation/configuration
can be retained while the experiments folder is removed.

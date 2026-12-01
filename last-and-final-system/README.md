# CAP-SIS system: selected 10-input model

This folder holds the whole system: preliminary checks, the selected 10-input
decision tree (7 base + 3 competition inputs) and the pinned PR #53 joint
allocator. Karen selected the 10-input model on 1 December 2026; it is the earlier
11-input model with the post-decision feature `estimated_openings` removed, and
reproduces its Fall results (127/188 category agreement) using only inputs
available before a term's decisions. `run_selected_from_branch.py`
prepares sources, builds the competition inputs, trains the model and runs
checks -> tree -> allocator in one command. Read [the selected model contract](SELECTED_MODEL.md).
The current [tree-extension routing](TREE_EXTENSION.md) sends only another-section
requests and explicit any-section jokers to the section allocator. Fixed
requested recommendations are checked and reserved first. Nonjoker rejection
and new-section categories remain staff-review paths.
Experimental analysis and model-selection tools are separated into
[experiments](../experiments/README.md), where Rudy can review their results.

## Run the system

Read [BRANCH_EXECUTION.md](BRANCH_EXECUTION.md) for preparation, training and
replay commands. [ALLOCATOR_RULES.md](ALLOCATOR_RULES.md) records the approved
department policy; [INPUT_VERSION_PROGRESS.md](INPUT_VERSION_PROGRESS.md)
describes supported input preparation and remaining source gaps.

The selected entry point is `run_selected_from_branch.py`. It prepares inputs,
trains only the updated 10-input model and runs only that tree through the
allocator. `prepare_inputs.py` is the shared input-preparation step: it rebuilds
the Fall evidence (features and clashes) from organized branch inputs and trains
nothing. The historical 34/11 comparison is a separate study: prepare inputs,
then `train_from_organized.py` trains the 34-input and 11-input models and
`run_prepared_fall.py` runs both approved schemas;
`prepare_updated_inputs.py` prepares the optional updated inputs.
`run_prepared_fall.py` accepts an explicit model directory and matching inputs.
`system.py` runs checks, prediction and allocation. Older guarded entry points
remain historical; use the portable commands in the execution guide.

`proposal_timetables.py` checks the combined new suggestions for each known
student. `advisory_clashes.py` uses internal soft resources with the unchanged
PR #53 optimizer to reduce clash priority without making clashes a hard blocker.
Already-held requested sections require review for every tree category. Fixed
requested recommendations reserve capacity first. The section allocator receives
only alternatives and jokers; it cannot move a regular requested recommendation.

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
The selected artifact and preparation/configuration do not depend on experiments.
Keep that optional folder while refinements and their comparisons are still being
reviewed; choosing the model does not require deleting the research history.

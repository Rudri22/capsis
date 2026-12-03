# Shared-capacity retraining

The evaluated candidate is [Shared Capacity 10 v1](../experiments/model-studies/Shared%20Capacity%2010%20v1/README.md).
It is **not deployed**. The current website tree remains selected, with the new
shared physical-capacity allocator and approval validation already active.

The candidate improves grouped training validation but reduces Fall course
offers, increases staff review, and loses department agreement. Its projected
room-fill spread improves by only 0.31 percentage points. The aggregate comparison
and section distributions are saved with the candidate rather than replacing the
selected model or rewriting existing department decisions.

## Reproduce the training comparison

Use the private, verified PR70 checkout with its prepared `website-input-prep`,
`website-updated` and `website-competition` directories under `local-output/`.
Those outputs come from that release's preparation scripts; student-level source
data and generated workbooks are deliberately excluded from Git. The source
checkout must retain its approved `last_final_data/34 input clean data.csv`.

From the repository root on Windows:

```powershell
python -m venv .local/shared-capacity-env
.local/shared-capacity-env/Scripts/python.exe -m pip install -r model/requirements-shared-capacity.txt
.local/shared-capacity-env/Scripts/python.exe model/scripts/retrain_shared_capacity.py --source .local/pr70-source --output .local/shared-capacity-new-run
```

Choose a new output directory each time. The pinned environment reproduces all
188 frozen baseline Fall predictions; an incompatible environment is rejected.
The recipe is fixed before evaluating Fall: depth 5, minimum leaf 5, seed 0,
no class weighting and a 0.70 new-section threshold. No search is tuned on Fall.

The preparation rebuilds three derived capacity fields against explicit shared
room/time resources, including all observed room users. Published limits and
combined requests are grouped across the archived exact-time cross-listings.
Multiple meeting resources constrain each placement. Course availability is an
integer maximum under all shared constraints, not the sum of duplicated CRN
vacancies. Unknown occupancy, uncertain rooms and unequal multiple requested
section values stay unknown. Department decisions and used overrides are not
read by feature rebuilding. The remaining seven inputs, all labels and request
identities are checked for changes before fitting.

Training uses the approved 930 requests from 470 students in three earlier terms.
Five grouped validation folds prevent a student's requests from appearing on
both sides. Fall is evaluated after fitting. The JSON tree is verified against
native inference on all 1,118 rows. A safe JSON artifact and paired Fall inputs
are written alongside the private fitted artifact and per-request evidence.

## Evaluate through the website allocator

Run this against the intended local semester database, using its normal manage
entry point. The local demo has its own `.local/manage-fall-retest.py` wrapper.

```powershell
python web/manage.py evaluate_capacity_model --term 202710 --candidate .local/shared-capacity-new-run/shared_capacity_tree.json --inputs .local/shared-capacity-new-run/fall_model_inputs.json --department-decisions .local/pr70-source/local-output/website-input-prep/sources/clean/decisions.csv --output .local/shared-capacity-new-run/website-comparison
```

This command checks artifact/input pairing, evaluates both trees with the same
current physical ledger, and verifies every proposed section and shared-room
seat constraint. It ignores previous agreements for a fresh comparison. The
command rolls back its database transaction and never changes actual registrations,
department decisions or the selected model. Raw results remain private. Its
`requires_review` result means a candidate merits review under the ordered course-access,
balance, workload and final historical-matching measures; it is not a deployment approval.

The comparison distinguishes new seats, existing-registration confirmations,
unresolved staff reviews, course-grant agreement and exact CRN matches. Section
count distance includes accepted-total differences. Room-fill spread describes
the fullest-to-emptiest limiting physical groups for each course and is averaged
over comparable courses. These metrics do not have the same denominator as older
Model Choice runs made under different timetable and capacity assumptions.

## Data limits and related components

Historical enrollment is post-semester. `min(enrolled, published_limit)` is an
explicit opening-count simulation, retaining underfilled counts. It is not a
verified live snapshot; results remain retrospective development evidence. The
inherited candidate and timetable preparation retains its prior retrospective
assumptions. Live production validation needs a prospective, complete intake and
enrollment snapshot covering every user of each physical room.

The student form still supplies the same request fields. Shared capacity is
derived from department inventory, so this experiment adds no student question
and requires no form HTML, deployment ZIP or demo workbook schema change. The
website already enforces shared physical vacancies independently of which tree
is selected. Retraining never edits the original archive or the previous model.

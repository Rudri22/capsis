# Spring 2026-27 (202720) — prospective allocation

Runs the full CAP-SIS system (10-input tree → catalogue guard → PR#53 joint
optimizer → staff action steps) on Spring 202720 as an unseen term.

Unlike the Fall replay, Spring is **prospective**: there is no confirmed
timetable to reconstruct, so the allocator is driven at the `propose()` level
rather than through `run_system` (which requires a retrospective timetable).

## Pipeline order

1. **`standing_guard.py`** — catalogue guard. With no transcripts available, it
   uses the department's own history: for each course with ≥5 placements it
   takes the lowest class standing ever admitted as a floor, and rejects a
   request only if the student is below it (e.g. an E1 requesting EECE 490).
   Writes `spring_predictions_guarded.csv`.

2. **`run_spring_allocation.py`** — the allocator. Key points:
   - Sections start at their **real current RESIS enrollment**, not empty.
     `occupied = roster count`, `published seats left = cap − occupied`.
   - Full sections are assessed against **physical room size** for capacity
     increases (the department's "full section → look at physical size" rule).
   - R5 time conflicts are **advisory**: only a confirmed clash blocks placement.
   - Writes `spring_allocation.csv`.

3. **`action_steps.py`** — turns each decision into staff-facing steps,
   including the capacity-increase arithmetic. Capacity increases are **spread
   across a course's full sections** (water-filled to keep sections balanced,
   capped at each room's ceiling) rather than maxing one section in one shot.
   Writes `spring_allocation_with_steps.csv` and the capacity plan.

## Self-contained in this branch

The downstream system runs entirely from files committed here — no dependency on
any path outside the repo:

- `model/tree_selected_inputs_final.joblib` — the trained 10-input tree
- `standing_floors.csv` — precomputed standing floors (so the guard needs no
  training pickle at run time)
- `build/clean/` and `build/features/` — the intermediate tables, **pseudonymous**
  (student IDs are hashed), so the pipeline reproduces from here

Verified: `predict_spring → standing_guard → run_spring_allocation → action_steps`
run from this folder with `CAPSIS_ROOT` set to the repo reproduce the committed
outputs exactly (optimizer solves to optimal).

Only the **upstream** regeneration from raw data stays outside the repo:
`convert_resis.py` and `prep_spring_*.py` read the raw RESIS export and the raw
request forms, which are excluded for PII reasons. The committed `build/` tables
are their pseudonymous outputs.

## Configuration

Paths default to this folder. Override with:

- `CAPSIS_ROOT` — repo checkout (default: the repo this folder lives in)
- `CAPSIS_SPRING_BUILD` — build dir (default: `./build`)

## Outputs (in `last_final_data/spring 202720 test/`)

- `spring_allocation.csv` — per-request outcome and allocated CRN
- `spring_allocation_with_steps.csv` — adds the plain-English staff action steps
- `capacity_plan.csv` — consolidated balanced expansion (which sections to grow,
  by how many seats, vs each room's ceiling)
- `Spring 202720 staff decisions + steps.xlsx` — the two-sheet staff workbook

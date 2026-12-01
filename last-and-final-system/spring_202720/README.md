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

## Configuration

Paths default to the workspace layout used for the original run. Override with:

- `CAPSIS_ROOT` — repo checkout (default: the repo this folder lives in)
- `CAPSIS_SPRING_BUILD` — build dir holding the intermediate `clean/` and
  `features/` tables (not committed; regenerated from the raw forms, which are
  excluded for PII reasons)

## Outputs (in `last_final_data/spring 202720 test/`)

- `spring_allocation.csv` — per-request outcome and allocated CRN
- `spring_allocation_with_steps.csv` — adds the plain-English staff action steps
- `capacity_plan.csv` — consolidated balanced expansion (which sections to grow,
  by how many seats, vs each room's ceiling)
- `Spring 202720 staff decisions + steps.xlsx` — the two-sheet staff workbook

# GNN data readiness — 31 October 2026

Checked against the supplied clean CSV schemas, original-file inventory, Resis exports,
and the current model code. This is an availability audit, not a locked-term model evaluation.
All real exports remain private and outside git; retain the existing pseudonyms/private mapping.

| Karen's request | Available now | Still needed from AUB |
|---|---|---|
| Dated add/drop history, 202520/202610/202620/202710 | Final enrollments and final weekly schedules for all four terms. Override activity dates are not registration dates. | Registration events with timestamps and an initial state, or dated form-opening registration snapshots plus the form-opening timestamps. |
| Request-time enrolled/capacity | Published capacities and final enrollment; historical free seats are reconstructed. | Dated occupancy/capacity snapshots. Add/drop history can reconstruct occupancy only with complete coverage or an initial baseline. |
| Staff policy | Catalogue rules, configurable R1–R12 engine, experimental policy preferences. Seat cap 9 and previous-term section budget are estimates. | Hard/waivable restrictions, actual seat/room caps, new-section prerequisites, staff priority order. |
| Rooms/instructors | Departmental section meetings, room capacity inventory, instructors' teaching bookings; private handoff exports prepared. | Confirmed availability outside known teaching bookings, other departments' bookings and non-teaching constraints. An empty departmental slot is not confirmed campus availability. |
| Completed courses | No completed-course/pass-fail history in the supplied exports. | Student pseudonym, course, completion term, passed; no grades. |
| Decision reasons | Staff status/decoded decisions and override codes: partial, post-decision label evidence only. | Explicit reasons keyed by request_id, where recorded. Proxy evidence must not be presented as staff-authored causal reasons. |
| Completed 202710 decisions | Present as an in-progress/provisional term. | Final dated export and confirmation of completeness. Current rows cannot establish a fourth completed evaluation term. |

`scripts/audit_gnn_inputs.py` prepares a local schema audit, known room/instructor bookings,
partial decision evidence, seven header-only intake templates and `REQUEST_TO_AUB.md`.
The draft has not been sent. Nothing in the audit fabricates missing university records.

```powershell
python scripts/audit_gnn_inputs.py --clean <private-clean-folder> --resis <private-resis-folder> --out <private-handoff-folder>
```

## Synthetic data delivered

The existing `src.synthetic` augmentation now produces **3,200 training requests**, an increase
of exactly 2,000, plus its unchanged separate 300-request validation split. Seeded original rows
are preserved. This remains the existing opt-in augmentation path.

The additional `src.synthetic_terms` suite addresses the richer schedule requirements:

- 10 pretraining terms and 3 separate held-out synthetic evaluation terms, 600 requests each.
- 7,800 requests, 31,200 candidate rows, term-varying background demand/capacities.
- New-section labels in every training and evaluation term.
- Four registered courses per student, with complete non-overlapping weekly meetings.
- Dated add/drop examples; replay reproduces opening schedules and occupancy snapshots.
- Request-time seat snapshots and synthetic room/instructor teaching slots.
- Raw real-compatible option fields and a computed `features.csv` containing all 43 features
  used by `feature_set("transfer", catalogue=True)` (also all 38 default full features).
- Disjoint request/student/section IDs across terms and evaluation splits; synthetic provenance
  on every table. Three explicit synthetic-only folds are exposed through `term_folds()`.

```powershell
# Run from model/; generated CSVs stay ignored and local.
python -m src.synthetic_terms --out data/synthetic/terms --seed 42
```

The suite is **additional** to the 3,200-request legacy set, not silently substituted into
existing experiments. It is for pretraining and synthetic stress checks only. Synthetic
labels describe independent requests, not jointly feasible allocations; opening schedules
are static during the request window. Synthetic NEW labels represent an action, not a
confirmed new room/instructor allocation. Scenarios do not establish real departmental policy,
completed courses, staff reasons, or completed 202710 decisions.

The GNN can consume the synthetic schedules explicitly:

```python
import pandas as pd
from src.graph import Encoder, build_graph
from src.synthetic_terms import TRAIN_TERMS, term_folds

options = pd.read_csv("data/synthetic/terms/options.csv", keep_default_na=False)
registrations = pd.read_csv("data/synthetic/terms/enrollment_meetings.csv")
# Numeric empty cells on NEW must become NaN when loading exported CSVs.
from src.data import NUMERIC
for col in NUMERIC:
    options[col] = pd.to_numeric(options[col], errors="coerce")
training = options[options.term_code.isin(TRAIN_TERMS)].copy()
encoder = Encoder().fit(training)  # never fit on held-out synthetic terms
for train_terms, evaluation_terms in term_folds():
    evaluation = options[options.term_code.isin(evaluation_terms)]
    graph = build_graph(evaluation, encoder, registrations=registrations)
```

`build_graph(..., registrations=...)` adds student→registered-section edges and reverse
edges, including background students, so schedules are graph structure rather than only CSVs.
This adapter accepts explicitly tagged synthetic schedules only. Real final schedules remain
excluded from GNN inputs. A future real request-time adapter must establish temporal provenance.

Existing final-schedule-minus-requested-course clash checks remain simulation inputs for
historical evaluation, with their existing limitations; they are not a source of request-time
registration edges. No final real-term evaluation or policy-metric change was made here.

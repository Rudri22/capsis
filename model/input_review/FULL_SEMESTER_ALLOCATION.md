# PR 55: full-semester validation preparation

Rudy's task is recorded at:
https://github.com/Rudri22/capsis/pull/55#issuecomment-7067510384

First check the evidence. The current historical schedule copies explicitly say
they are partial reconstructions; the RESIS README says old terms show final
enrollment. Neither establishes a verified starting snapshot. The initial strict
allocation adapter supports new-course requests only, not complete holdings and
transfers. No full-semester allocation result can yet be certified from those files.

From `model/`, Karen runs:

```powershell
& 'C:\Users\user\anaconda3\envs\capsis-gnn\python.exe' -m pytest tests/test_allocation_readiness.py -q
if ($LASTEXITCODE -eq 0) {
    & 'C:\Users\user\anaconda3\envs\capsis-gnn\python.exe' input_review/prepare_allocation_readiness.py
}
```

The command verifies the existing evidence tables against their saved manifest
and checks that the corresponding historical source hashes still match. It
summarizes only the three development terms, preserving all recorded requests
outside the frozen classifier cohort. It records the exact additional department
evidence needed and pins an existing chronological full34 model bundle by hash.
It never deserializes that bundle, fits a model, generates scores, calls a solver
or evaluates a final holdout. The synthetic tests were prepared, not executed by
the assistant; syntax and import/help were checked.

Output: `input_review/outputs/14_full_semester_readiness/`.

- `report.md`: aggregate cohort counts, evidence gaps and pending comparison.
- `readiness.json`: aggregate, machine-readable readiness status.
- `private_request_scope.csv`: full observed development request keys and frozen
  cohort membership; keep private.
- `pinned_model.json`: local artifact path/hash; keep private.
- `manifest.json`: input/output hashes.

This is a readiness report, not an allocator or evidence verifier. It deliberately
cannot promote historical reconstructions to verified facts. Missing solver
metrics remain N/A rather than zero. If source hashes changed, reconcile them
before producing another report. Never overwrite the saved studies or manifests.

## Next step after reading the report

Share aggregate gaps on PR 55 and request the listed archived department records
for Spring 2025-26 (202620), or another development semester with better evidence.
The observed source pool is not automatically a department-certified complete
intake. Keep all case records private; do not silently drop requests outside the
930-row classifier study to claim full-semester coverage.

Before allocation, agree on a complete roster and cutoff; reconcile department
outcomes separately; obtain verified schedules/holdings, starting occupancy,
effective limits, restrictions/exceptions, recorded priorities and explicit
course budgets. Pin the unchanged 34-input tree, check its training membership
against the full agreed roster, and obtain all 34 request-time inputs. An audited
adapter must support actual holdings, transfers and authorized proposals. Define
the score mapping explicitly: four-action probabilities do not independently
identify probabilities for individual alternative sections.

Only then run the canonical optimizer twice on identical feasible choices, with
and without the fixed tree score as a later tie-break. Report department and both
optimizer arms for course access, per-course fill-rate gap, requested-section
matches, review queue, exclusions, per-course access/balance losses, feasibility,
solver bounds and optimality. Unplaced requests require staff review, not an
automatic denial. No retraining or final-holdout scoring is part of this task.

The committed aggregate report preserves output 14 as generated. Afterwards, the
helper's JSON writer was changed from an assigned lambda to an ordinary function
for lint compliance, with no intended behavior change. The aggregate provenance
records both the run-time and shared-helper hashes; no old manifest was edited.
Ruff passed for the shared helper and its tests. CI validation of the shared
commit is separate from the completed local readiness report.

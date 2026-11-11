# PR #46 review

Reviewed head: `c3330d4b9f37ba09cd5b48617d830599da857aa8`
Base: `e137f59b8d659cfffb99f468e1a87f5e836daea2`
PR: https://github.com/Rudri22/capsis/pull/46
Date: 2 November 2026

## Findings

### P1: Require explicit synthetic provenance before attaching schedule edges

`model/capsis_model/gnn.py`, `build_feature_graph`, lines 108-110:
`registrations.get("data_source", pd.Series(dtype=str)).eq("synthetic").all()`
returns True for an empty fallback Series. Consequently a normal, non-empty registration
table with `term_code`, `student`, `crn` and no `data_source` is accepted, creating
registered edges. A synthetic-only guard must reject a missing provenance column and
must reject real option rows as well. The older `src.graph.build_graph` performs these
checks; the new scorer's separate builder does not. A reproduction with one untagged
registration created one registered edge without raising an exception.

### P2: Support or reject the default full categorical feature set explicitly

`model/capsis_model/gnn.py`, `FeatureEncoder.transform`, lines 76-78:
`VOCAB` contains major, error_type and term_type but omits course and days.
The default full feature set includes both. `np.column_stack([])` raises
`ValueError: need at least one array to concatenate`, so `--gnn scratch` with the
default feature flags cannot encode a frame. The existing tests use transfer features
and miss this case. Encode the supported categories or validate/restrict the feature
configuration with an actionable error before starting an evaluation.

## Checks

- GitHub CI run 41472071356 succeeded at the reviewed head: model environment/pipeline
  and model tests, lint, PostgreSQL web tests, Docker/browser workflow checks.
- The two findings were independently reproduced locally using tiny fabricated tables,
  without reading student data or evaluating the locked term.
- Ruff passed for the changed GNN, synthetic suite, and related test files.
- Separate schedule-copy pipeline: 72 tests passed; source hashes were verified unchanged.
- Without --gnn, scorer settings match the base commit for both full and transfer
  feature configurations. This is a configuration check, not a new real-data evaluation.

The full local model suite was stopped after slow execution; full-suite coverage above
comes from CI. Five focused GNN tests also passed locally before the slow ensemble
test was interrupted; the seven-test local focused suite was not completed.
No live research metrics were rerun. Passing existing tests does not cover the two
reproduced failures. This review does not approve or merge the pull request.

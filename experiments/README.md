# Earlier experiments and historical work

**The final selected work is in [final/](../final/README.md).**
This folder preserves prior studies, alternatives, superseded allocation policies
and old fitted artifacts. Their numbers describe their recorded versions and are
not the final website results. Nothing here overrides the final release manifest.

- `model-studies/`: original/updated 11- and 34-input studies, the shared-capacity
  retraining candidate, earlier full-pipeline and balance-first Fall results.
- `model-artifacts/`: the older unused `selected_10_tree-pre-pr70.json`; it is not
  loaded by the website. The selected tree is `web/workflow/model_artifacts/pr70_tree.json`.
- `documentation/`: preserved documentation that described earlier experiments.
- `reports/`: superseded evidence snapshots, retained with their original contents.
- [Branch history](branches.json): original names and commit IDs of prior work.

Earlier source branches and PRs remain historical references, not competing final
releases. The former `last-and-final` upstream branch is explicitly an experiment
archive; its frozen tree was incorporated into the final website with the later
classification-preserving adapter and shared physical-capacity policy.

Some historical modeling code remains in `model/` for imports, provenance and
regression tests. That does not make the old GNN, CatBoost, 11/34-input studies or
balance-first category-departure policy the deployed model. Historical payloads
are preserved, not rewritten to claim the final system produced their results.

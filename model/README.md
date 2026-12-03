# Model and evaluation tools

The final selected model is the **frozen 10-input decision tree plus downstream
allocator** in the website. The [final release guide](../final/README.md) identifies
the authoritative artifact, policy, Fall results and baseline comparison.

- Inference artifact: `web/workflow/model_artifacts/pr70_tree.json`.
- Fitted model SHA-256: `6145dfbcc06f988e9af6a37c3e5d97b539b4f4381aeba0973667b032d031b462`.
- Active adapter: `web/workflow/pr70.py`.
- Model verification environment: `requirements-selected-release.txt`.
- Current baseline preparation: `scripts/prepare_predictor_baselines.py`.
- Current baseline results: `final/results/baselines/` from the repository root.

The selected tree has not been refitted or replaced. The allocator assigns a
section within the prediction category; it is not a standalone predictor.
New-section/rejection predictions and unresolved evidence go to department staff.

## Earlier experiments

GNN/GraphSAGE, CatBoost, original/updated 11/34-input studies and the shared-capacity
retraining candidate are historical experiments, not deployed final models.
Their source remains where needed for imports, provenance and regression tests.
The [experiment archive](../experiments/README.md) preserves earlier reports; the
[old GNN README](../experiments/documentation/model-readme-gnn.md) is historical.
Its setup instructions do not describe the final website model.

Use the [root setup guide](../README.md#run-it-locally) for the application and
[private reproduction route](../docs/reviewer-reproduction.txt) for Fall verification.
Never commit student-level inputs, predictions, identity mappings or secrets.

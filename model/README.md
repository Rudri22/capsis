# CAP-SIS decision tree

> **Which model is the selected one?** This folder holds the earlier
> **34-input research tree** — the full-feature lineage the project started
> from. The model finally selected for the system is the reduced
> **11-input decision tree** (7 base + 4 competition inputs), which reproduces
> the 34-input tree's results on the exact inputs it actually splits on. For
> the selected model and the end-to-end system, see
> [`last-and-final-system/SELECTED_MODEL.md`](../last-and-final-system/SELECTED_MODEL.md).
> The files here document the research and evaluation that led to that choice.
>
> **Shared model library — do not move or duplicate.** This folder is a live
> dependency of the selected system, not an archive. The system imports the
> `capsis_model` package from here (via `last-and-final-system/conftest.py`,
> which adds `../model` to the path) to build the model's base inputs —
> `capsis_model.trees.request_table`, plus `capsis_model.feasibility` and
> `capsis_model.schedules` for clash and eligibility signals. The system also
> reads [`released/selected_tree.json`](released/selected_tree.json) as its
> input contract: `model_selection.py`, `predict_stage.py` and
> `prepare_fall_tree_inputs.py` validate the selected inputs against the
> approved tree's columns. Predictions themselves run on the system's own
> fitted artifact (`tree_selected_inputs_final.joblib`), not on the 34-input
> tree here. Moving this folder or vendoring a second copy would break input
> preparation and the input-validation gate.

The 34-input decision tree predicts the department's decision type for one
request. The allocation engine separately checks seats, eligibility and section
balance.

## Active work

- The [selected tree and development review](reports/selected_tree/README.md)
  document the preserved five-fold evaluation, the fit on all 930 development
  requests, and the mismatch review.
- See [model data](DATA_README.md), [cleaning rules](DATA_CLEANING.md) and the
  [department labeling guide](labeling/README.md).
- See [allocation policy](ALLOCATION_POLICY.md) and the
  [full-semester pilot](input_review/FULL_SEMESTER_ALLOCATION.md).
- For data collection and the 53-column schedule workbook, see the
  [student form and ML handoff](../docs/ml-inputs.md).

Install `requirements.txt` in a Python 3.11 or 3.12 environment and run
`python -m pytest tests` from this directory. For the shared web and model
environment, see the [repository setup](../README.md#shared-windows-development-environment).

Store pseudonymized exports and trained artifacts in private storage. Fall
2026–2027 is outside development and has already been inspected. Any new
score on that semester is retrospective.

Historical comparison tools remain available in `capsis_model/`.
The retired graph neural network code and its separate environment are in
[archive/gnn](../archive/gnn/README.md).

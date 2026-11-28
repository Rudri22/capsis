# CAP-SIS decision tree

The active research model is the **34-input decision tree**. It predicts the
department's decision type for one request. The allocation engine separately
checks seats, eligibility and section balance.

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

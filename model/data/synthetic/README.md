# Synthetic CAP-SIS graph data

The synthetic dataset is generated deterministically by `model/src/synthetic.py`.
It contains no real student records and never reads the confidential clean-data folder.

## GNN-oriented structure

The generator creates shared graph structure instead of mostly independent request rows:

- 3,200 synthetic training requests (12,800 candidate-option rows)
- 300 separate synthetic validation/stress requests
- 300 training students and 100 validation students
- repeated students making several requests
- 12 shared courses
- 3 stable sections per course and synthetic term
- repeated section nodes shared by many requests
- capacity-pressure scenarios
- timetable conflicts
- senior-priority cases
- alternative-section placements
- new-section placements
- rejected requests

Every row is tagged `data_source=synthetic` and carries a `synthetic_split`.
Synthetic IDs start with `SYN-GNN-`, and synthetic terms start with `SYN-`.

The synthetic validation split is only for debugging, graph checks, and stress testing.
It is not the real test set. Final model performance must still be measured only on the
locked real term `202620`.

Synthetic augmentation is opt-in. Compare real-only and real+synthetic training on the
same real validation/test data before claiming that the augmentation improves performance.

Optional CSV export for inspection:

```bash
python -c "from src.synthetic import write_csv; write_csv('data/synthetic/export')"
```

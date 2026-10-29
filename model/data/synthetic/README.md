# Synthetic CAP-SIS training data

These files are fully synthetic and contain no real student records.

- `synthetic_requests.csv`: 300 artificial requests.
- `synthetic_options.csv`: four options per request (1,200 option rows).
- `synthetic_split=train`: 240 requests for optional training augmentation.
- `synthetic_split=validation`: 60 requests for synthetic-only stress/validation checks.
- Every row is tagged `data_source=synthetic`.
- Request and student IDs start with `SYN-`.
- Synthetic term codes start with `SYN-`.

The synthetic validation split is **not** the real test set. It is only for debugging,
pipeline checks, edge cases, and stress tests. Real model performance must still be
measured on the locked real term `202620`, and synthetic rows are forbidden from that path.

Synthetic augmentation is off by default. Enable it explicitly when preparing a training
set so real-only and real+synthetic experiments can be compared cleanly.

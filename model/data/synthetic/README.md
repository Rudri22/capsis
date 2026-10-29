# Synthetic CAP-SIS training data

These files are fully synthetic and contain no real student records.

- `synthetic_requests.csv`: 300 artificial requests.
- `synthetic_options.csv`: four options per request (1,200 option rows).
- Every row is tagged `data_source=synthetic`.
- Request and student IDs start with `SYN-`.
- Synthetic term codes start with `SYN-`.
- This data is for training augmentation and stress-testing only.
- It must never be used as part of the locked real test term (202620) or reported as real performance.

The generator is deterministic so the same synthetic set can be reproduced exactly.

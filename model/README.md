# CAP-SIS placement model

Predicts which candidate section (or a new section) a section request ends in, then decides
for the whole term at once under seat limits.

- **Rule baseline:** the department's rules alone (`RuleBaseline` in `capsis_model/scorers.py`).
- **Learned model:** gradient-boosted trees (CatBoost, or scikit-learn if CatBoost is missing),
  with and without engineered graph features (counts of related requests, students and sections).
- **Decision:** feasibility rules (R1–R12) remove impossible options; an integer program picks one
  action per request within the seat limits.

The graph neural network (GraphSAGE) is no longer pursued: graph features added only +0.5 to +3
points over plain gradient boosting, too little to justify a GNN. Its code is kept, untested, in
[`../archive/gnn/`](../archive/gnn/README.md).

## Set up

From the repository root (Python 3.11 or 3.12):

```powershell
.\setup_test_env.ps1 -Python "C:\path\to\python.exe" -CleanDir "C:\path\to\clean"
```

```bash
CAPSIS_CLEAN_DIR="/path/to/clean" bash setup_test_env.sh      # Linux/macOS
```

This installs `requirements.txt`, then runs the pipeline, model and web tests. The default
environment is `$env:USERPROFILE\capsis-env`, outside OneDrive.

## Data

Put the CAP-SIS clean tables (output of `pipeline/`) in `data/clean/`:
`requests.csv`, `decisions.csv`, `options.csv`, `sections.csv`, `meetings.csv`
(plus the post-decision `enrollments.csv`, `enrollment_meetings.csv` and `overrides.csv`).

Alternatively set `CAPSIS_CLEAN_DIR` to the existing clean folder, or pass `-CleanDir`
to the Windows setup script. This avoids copying confidential data into the checkout.
Use the pipeline's `S-` pseudonyms unchanged; do not re-hash them or use a placeholder salt.

`data/` and every CSV are git-ignored. Never commit student data.

- `options.csv` is the training table: one row per request x candidate section, with features and `label`.
- `train_default == True` is the pipeline's default label set; `capsis_model/data.py` loads it.
- Enrollments and overrides are post-decision. Use them for labels and clash checks only, never as model features.
- `202620` is the locked final test term. Never use it for setup evaluation, fitting or tuning.

## Running the model

`capsis_model/` contains the rule and gradient-boosting scoring, evaluation and SciPy optimizer.
See [BASELINE.md](BASELINE.md) for the baseline's design and historical results.
The pipeline is in `../pipeline/`. Tests use synthetic examples and do not read student data.

```powershell
.\scripts\dev.ps1 pipeline-tests  # from the repository root
.\scripts\dev.ps1 model-tests
.\scripts\dev.ps1 web-tests
```

For development evaluation only, from `model/`:

```powershell
python -m capsis_model evaluate --clean "$env:CAPSIS_CLEAN_DIR" --out outputs/development
```

Do not add `--final` until all modelling choices are frozen and the team authorizes the final run.

## Layout

| Path | What |
|---|---|
| `capsis_model/` | Scorers, features, evaluation, optimizer, department policy, metrics, report. |
| `capsis_model/feasibility/` | Feasibility rules engine R1–R12 (below). |
| `rules/` | Catalogue rules parsed from the 2025-26 catalogue. |
| `tests/` | Model tests on fabricated data (no student data). |
| `data/clean/` | Input CSVs (not in git). |
| `outputs/` | Results (not in git). |

## Feasibility rules engine (SCRUM-50)

`capsis_model/feasibility/` implements the twelve rules of `feasibility_rules.md` (SCRUM-13):
one function per rule, run in the spec's order (R1, R2, R11, R4, R3, R12, R5, R6, R7, R8, R9, R10).
It is plain Python over small dataclasses (no pandas, no Django), so the option generator, the
evaluation and later the web app can all call the same code.

```python
from capsis_model.feasibility import check, Request, Student, Section, Meeting
results = check(request, section, term)   # list[RuleResult]: rule, status, mode, detail, missing
[r for r in results if r.status == "FAIL"] # every failure names its rule

from capsis_model.feasibility.tables import Checker
checker = Checker.from_clean("../clean")   # builds inputs from the pipeline's clean tables
checker.check("<request_id>", "21215")     # an option id: a CRN or "NEW"
metrics.violations(chosen, free, max_added, rules=checker)["V_acad"]
```

| Status | Meaning |
|---|---|
| `PASS` | the rule holds |
| `FAIL` | a **hard** rule is broken: the option is discarded |
| `WARN` | a **warn** rule is broken (`violated=True`), or the rule could not decide and `missing` names the data it needs |
| `SKIP` | the rule is `off`, or does not apply to the option type |

- **Config:** `capsis_model/feasibility/feasibility.yaml` sets each rule to `hard`, `warn` or `off`,
  plus limits (extra seats, swaps per student), override codes, aliases and placeholder instructors.
  Pass another file to `load_config(path)`.
- **Missing data:** R3, R4, R6, R7, R10 and R12 run in `warn` until the department supplies the
  tables (SCRUM-13 Q1–Q10). A rule never passes silently for lack of data. It reports `WARN`
  and names what is missing.
- **V_acad** counts chosen options that break R1, R2, R3, R4 or R12, whatever the mode, and reports
  how many could not be fully checked (`V_acad_unchecked`), so a zero is never overstated.
- **Leakage guards** (`tables.Checker`): `enrollment_post_decision` is never read (seats at
  request time must be passed as `request_time_seats`); final schedules are used for clash checks
  only, with the requested course removed, and R2 is reported as unchecked; an override counts
  only if granted before the request.
- Tests: `python -m pytest tests/test_feasibility.py` (the SCRUM-13 pass and fail example for
  every rule, plus cross-listed, lab and recitation cases).

# CAP-SIS placement model

## Guarded reruns

Use `python scripts/guarded_rerun.py --clean data/clean --preflight-only` before
training. See [LEAKAGE_GUARDS.md](LEAKAGE_GUARDS.md) for the three-field form-only
profile, input/fold checks and source assumptions. `trees` defaults to that profile.
Older reconstruction examples below require `--input-policy historical` for
`trees`, or `--allow-reconstructed-inputs` for `evaluate`; they are historical
experiments and do not establish leakage-free prediction-time inputs.

## Development improvement study

See [EXPERIMENT_PLAN.md](EXPERIMENT_PLAN.md) for the fixed four-profile experiment
and [the measured report](reports/improvement_20261119/report.md) for the completed
19 November study. Course identity improves student-grouped historical action
recognition; forward-semester and unseen-course results do not support promotion.
The legacy website default is unchanged. Real allocation-plan selection remains
pending verified request-time evidence.

The next step is the [one-semester staff review](STAFF_REVIEW.md). Its preparation
tool creates a private Excel packet from the frozen predictions and evidence
audit, with prioritized disagreements, agreement controls and the full comparison
scope. It performs no fitting, relabelling or automatic staff adjudication.
The primary audit uses `scripts/prepare_main_tree_review.py` on the original
68.3% full-feature tree's saved predictions. The restricted-model packet remains
a separate diagnostic reference. Saved historical targets and current source
labels are preserved separately where they differ; old input lineage and missing
per-fold explanations are not reconstructed or certified by this audit.

From `model/`, with private inputs and a completed default guarded training run:

```powershell
python scripts/improve_model.py --clean data/clean --baseline outputs/guarded/BASELINE/training --out outputs/improvement/NEW_RUN
python scripts/analyse_improvement.py --clean data/clean --study outputs/improvement/NEW_RUN --public-out reports/NEW_REPORT
python scripts/build_meeting_brief.py --results reports/NEW_REPORT/results.json --out outputs/improvement/NEW_RUN/meeting/brief.pdf
```

The two reporting scripts describe the frozen 19 November cohort and findings;
revise their narrative for a different study rather than reusing those claims.
Use fresh output paths. `--reuse-ablation PATH` on `improve_model.py` accepts only
completed profiles after checking checksums, inputs, settings and fold membership.
The default three-field guarded runner remains unchanged. The new study adds
form-derived profiles only by explicit opt-in, with inner student-grouped profile
and parameter selection, seeds 0/7/42, flagged-training sensitivity and separate
course-transfer evaluation. All request-level outputs and review templates are
private and ignored; only aggregate reports and hashes belong in Git.


For the current Google student form, department inputs and preserved 53-column
schedule Excel format, see the [student form and ML handoff](../docs/ml-inputs.md).

Predicts which candidate section (or a new section) a section request ends in.

- **Main model:** a heterogeneous graph neural network (GraphSAGE, PyTorch Geometric).
- **Baseline:** gradient-boosted trees (CatBoost, in `capsis_model/`) on the same rows, to show the graph adds value.

## Set up

Needs [Anaconda or Miniconda](https://docs.anaconda.com/miniconda/). From this folder:

```bash
conda env create -f environment.yml
conda activate capsis-gnn
python scripts/check_env.py
```

The environment installs the CUDA 12.4 build of PyTorch. Without an NVIDIA GPU, change the
`--extra-index-url` in `environment.yml` to `https://download.pytorch.org/whl/cpu` before creating it.

For a shared Windows environment with the web app, pipeline, CatBoost baseline and CPU GNN,
run from the repository root (Python 3.11 or 3.12):

```powershell
.\setup_test_env.ps1 -Gnn -Python "C:\path\to\python.exe" -CleanDir "C:\path\to\clean"
.\scripts\dev.ps1 gnn-check
```

The default environment is `$env:USERPROFILE\capsis-env`, outside OneDrive. Pass
`-TorchBuild cu124` for CUDA instead of CPU. The toy GNN and solver checks work on CPU;
CUDA is optional. Notebooks remain optional and are included in the Conda environment.
The check script returns a nonzero exit code on failure.

For Linux/macOS, from the repository root:

```bash
CAPSIS_GNN=1 CAPSIS_CLEAN_DIR="/path/to/clean" bash setup_test_env.sh
```

The Conda and pip dependency lists pin the same scientific/GNN versions. CI runs a
tool-only smoke check with `python model/scripts/check_env.py --skip-data`; local setup
checks the data filenames too, without reading their contents or evaluating the final term.

## Data

Put the CAP-SIS clean tables (output of `pipeline/`) in `data/clean/`:
`requests.csv`, `decisions.csv`, `options.csv`, `sections.csv`, `meetings.csv`
(plus the post-decision `enrollments.csv`, `enrollment_meetings.csv` and `overrides.csv`).

Alternatively set `CAPSIS_CLEAN_DIR` to the existing clean folder, or pass `-CleanDir`
to the Windows setup script. This avoids copying confidential data into the checkout.
Use the pipeline's `S-` pseudonyms unchanged; do not re-hash them or use a placeholder salt.

`data/` and every CSV are git-ignored. Never commit student data.

What the data contains and what it shows (requests, options, decisions, data quality):
[DATA_README.md](DATA_README.md). The audit of every input is in [DATA_SPEC.md](DATA_SPEC.md).
Cleaning decisions so far: [DATA_CLEANING.md](DATA_CLEANING.md). The department's checklist
labels for past requests: [labeling/README.md](labeling/README.md).

- `options.csv` is the training table: one row per request x candidate section, with features and `label`.
- `train_default == True` is the pipeline's default label set; `src/data.py` extends it (below).
- Enrollments and overrides are post-decision. Use them for labels and clash checks; they are never in the
  default feature set. Opt-in only: `--schedules` (request-time schedule copies) and `--department` (seats at
  form opening and earlier overrides, via the department's final-minus-granted rule of 2 November 2026),
  pending the professor's confirmation. Do not report a `--department` result as a headline number until then.
- Locked test terms (since 15 Nov 2026, `DATA_CLEANING.md` decisions 58, 65-68):
  - Decision trees (`capsis_model`): `202710` (Fall 2026-27) is the locked test term; development uses 202520, 202610 and 202620. Fall 2026-27 has been inspected: one blind result (`outputs/final_v2`, after a labelling fix to the first run `outputs/final`) and one non-blind re-run (`outputs/final_v3_retest`). Any further run on it is retrospective validation, not a blind test; the next blind test is the next term. The `--final` overwrite guard only protects one output folder, not the term.
  - The GNN loader (`src/config.py`) still lists `202620` as its locked term, but 202620 is now development data for the trees, so it is no longer an untouched holdout for any model.

## Labelled data (`src/data.py`)

One loader for the GNN (and any scorer that wants the same rows):

```python
from src import config, data
lab = data.load_labelled([*config.DEV_TERMS, config.TEST_TERM])
dev = lab.subset(config.DEV_TERMS)           # src/config.py: 202520 + 202610 (202620 is tree development data)
X, y = dev.options[data.FEATURES], dev.options.label
```

`python -m src.data` prints every split. `lab.options` has one row per request x option
(each section of the course, `NEW` = open a new section, `OTHER` = send to another course),
34 request-time features and `label`. `lab.requests` has one row per request with its
`outcome`, `target_crn`, `label_source` and `label_confidence`.

Beyond `train_default`, five rules in `src/config.py` decide the labels. Each can be switched off:

| Switch | Rule | Requests (all terms) |
|---|---|---|
| `DROP_NO_EVIDENCE` | Remove requests with no staff decision, no final schedule and no override | 36 removed |
| `NOT_PLACED_AS_REJECTED` | No staff decision and the final schedule lacks the course: not placed (all options 0) | 117 |
| `ALREADY_REGISTERED_FROM_SCHEDULE` | Staff wrote "already registered": the one section the schedule shows | 84 |
| `OTHER_COURSE_OPTION` | Student sent to a different course (EECE 641 -> 798K): `OTHER` option = 1 | 9 |
| `MERGE_CROSS_LISTED` | Twin codes of one class (EECE 493 sec 2 = EECE 693 sec 1) count as one CRN | 12 |

Filled-in labels carry `label_source` `schedule_not_placed` or `schedule_already_registered`
and confidence `low`, so results can be reported with and without them. With every rule on:
1,340 labelled requests; dev 771 (64 rejected), locked test 356 (62 rejected).
The splits follow SCRUM-10: leave-one-term-out over the dev terms (`data.term_folds()`),
stratified student-grouped inner folds (`data.student_folds()`) and outcome weights capped at 10x
(`data.class_weights()`).

## Synthetic training augmentation

A deterministic synthetic generator lives in `src/synthetic.py` with documentation in
`data/synthetic/`. It contains no real student records and every generated row is tagged
with `data_source=synthetic`. The generator deliberately reuses students, courses and
section nodes so the GNN gets meaningful graph connectivity for message passing.

- 3,200 requests are generated as `synthetic_split=train` for optional GNN augmentation.
- 300 separate requests are generated as `synthetic_split=validation` for synthetic-only stress checks.

For the additional 13-term schedule-aware suite (10 training + 3 evaluation terms, 600 requests
each), run `python -m src.synthetic_terms --out data/synthetic/terms`. It includes full synthetic
weekly schedules, dated registration events, seat snapshots and all 43 transfer/catalogue
features. See [GNN data readiness](GNN_DATA_READINESS.md) for usage and the remaining AUB inputs.
- Synthetic augmentation is off by default.
- Synthetic data is forbidden from the locked real test terms (`202710` for the trees; see above).

Example:

```python
from src import config, data

real = data.load_labelled([*config.DEV_TERMS, config.TEST_TERM])

# Main development training set: real only
train_real = data.training_data(real, config.DEV_TERMS, include_synthetic=False)

# Optional augmentation experiment: real + 3,200 graph-connected synthetic requests
train_augmented = data.training_data(real, config.DEV_TERMS, include_synthetic=True)

# Synthetic-only stress validation; never report this as real model performance
synthetic_validation = data.load_synthetic_training("validation")

# Locked real test remains real-only
test = real.subset([config.TEST_TERM])
```

For every experiment, report whether training was `real-only` or `real+synthetic`.
Compare both configurations on the same real validation/test data so any gain from synthetic
augmentation is measurable rather than hidden.

## Existing baseline and pipeline

Website and research now call the [same allocation engine](../docs/shared-optimizer.md).
The research optimizer modules adapt tables and generate options; they no longer
implement independent solvers. Historical baseline metrics predate this change.

`capsis_model/` contains the existing rule/CatBoost scoring, evaluation and SciPy optimizer.
It sits alongside the GNN scaffold in `src/`; a trained GNN is not implemented yet.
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

## Decision trees (one decision per request)

The interpretable model, following the decisions in [DATA_SPEC.md](DATA_SPEC.md) section 5:
prediction at form close, one row per request, output = requested section / another section /
new section / rejected. `capsis_model/trees.py` builds the request table (the form, the course and
the requested section's inputs) and compares four models on the same inputs: always the most
common decision, one small CART tree (depth picked by grouped cross-validation on the training
part, at least 15 requests per leaf), and a random forest and gradient boosting as accuracy
references. Development terms only: the locked test term's rows are dropped right after reading
and never used. The options are the sections listed at form close: sections staff opened after
the form (`data.staff_opened_sections`: the section of a new-section decision that no student
asked for) are removed before any input is computed.

```powershell
python -m capsis_model trees --clean data/clean --resis data/resis --schedules data/request_time --department --out outputs/trees/run1
```

It writes `report.md` (accuracy, balanced accuracy, macro F1, harder cases where the student had
another clash-free section, and results without the flagged labels, on the cross-fit, forward and
backward folds, with a "Read this first" section on what the numbers do not show),
`tree_rules.txt` (the tree trained on all development requests, as rules), `results.json` and
`predictions.csv`. Intervals resample students; input importance is measured on held-out
requests. Inputs will be revised once the new request form is final.

## Layout

| Path | What |
|---|---|
| `src/config.py` | Paths, train/test terms, label rules, hyperparameters. Every module imports from here. |
| `src/data.py` | Labelled requests and options, features, term and student folds, class weights. |
| `scripts/check_env.py` | Checks libraries, GPU, a toy hetero GNN, PuLP and the data files. |
| `data/clean/` | Input CSVs (not in git). |
| `data/processed/`, `outputs/` | Built graphs, models and results (not in git). |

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

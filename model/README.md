# CAP-SIS placement model

Predicts which candidate section (or a new section) a section request ends in.

- **Main model:** a heterogeneous graph neural network (GraphSAGE, PyTorch Geometric).
- **Baseline:** gradient-boosted trees (LightGBM / XGBoost) on the same rows, to show the graph adds value.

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

- `options.csv` is the training table: one row per request x candidate section, with features and `label`.
- Train on requests with `train_default == True`.
- Enrollments and overrides are post-decision. Use them for labels and clash checks only, never as model features.
- `202620` is the locked final test term. Never use it for setup evaluation, fitting or tuning.

## Existing baseline and pipeline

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

## Layout

| Path | What |
|---|---|
| `src/config.py` | Paths, train/test terms, hyperparameters. Every module imports from here. |
| `scripts/check_env.py` | Checks libraries, GPU, a toy hetero GNN, PuLP and the data files. |
| `data/clean/` | Input CSVs (not in git). |
| `data/processed/`, `outputs/` | Built graphs, models and results (not in git). |

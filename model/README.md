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

## Data

Put the CAP-SIS clean tables (output of `pipeline/`) in `data/clean/`:
`requests.csv`, `decisions.csv`, `options.csv`, `sections.csv`, `meetings.csv`
(plus the post-decision `enrollments.csv`, `enrollment_meetings.csv` and `overrides.csv`).

`data/` and every CSV are git-ignored. Never commit student data.

- `options.csv` is the training table: one row per request x candidate section, with features and `label`.
- Train on requests with `train_default == True`.
- Enrollments and overrides are post-decision. Use them for labels and clash checks only, never as model features.

## Layout

| Path | What |
|---|---|
| `src/config.py` | Paths, train/test terms, hyperparameters. Every module imports from here. |
| `scripts/check_env.py` | Checks libraries, GPU, a toy hetero GNN, PuLP and the data files. |
| `data/clean/` | Input CSVs (not in git). |
| `data/processed/`, `outputs/` | Built graphs, models and results (not in git). |

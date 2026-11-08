# Archived: the graph neural network (GNN)

**Status: not pursued (decided 8 November 2026).** Kept only for reference. Nothing here is
installed by the setup scripts, run by CI, linted or imported by the working model.

## Why it was dropped

The GNN was meant to beat gradient boosting by learning from the relations between requests,
students and sections. Before building it, we tested whether those relations carry signal by
adding engineered graph features to gradient boosting (`gb_graph` vs `gb_no_graph`):

| Development fold | Gain from graph features |
|---|---|
| Cross-fit | +0.5 points |
| Forward (Spring 2024-25 → Fall 2025-26) | +3.0 points |
| Backward (Fall 2025-26 → Spring 2024-25) | +0.6 points |

With so little relational signal, and only two development terms of real data, a GNN would add
cost and risk without a realistic gain. The professor advised the same. The working model is the
rule baseline plus gradient boosting, the feasibility rules and the optimizer in
[`../../model/`](../../model/README.md). The engineered graph features stay there; only the GNN goes.

## What is here

Paths mirror where each file lived under `model/` before archiving (git history is preserved, so
`git log --follow archive/gnn/model/src/graph.py` shows the full history).

| Path | What it was |
|---|---|
| `model/src/graph.py` | Builds the heterogeneous graph (requests, students, sections) for PyTorch Geometric. |
| `model/src/data.py`, `model/src/config.py` | The GNN's labelled-data loader, label rules, folds and hyperparameters. |
| `model/src/synthetic.py`, `model/src/synthetic_terms.py` | Synthetic data generators for GNN pre-training (no real student data). |
| `model/tests/test_graph.py`, `test_synthetic_*.py` | Tests for the above. |
| `model/scripts/check_env.py`, `audit_gnn_inputs.py` | GNN environment check and input audit. |
| `model/STAGE2_PROTOCOL.md` | The pre-registered GNN vs gradient boosting protocol. |
| `model/GNN_DATA_READINESS.md`, `model/data/synthetic/README.md` | Data readiness notes for the GNN. |
| `model/environment.yml`, `model/requirements-gnn.txt` | Conda/pip environment with PyTorch and PyTorch Geometric. |

The GNN training code itself was never merged. It is on the branch
`feature/karen/gnn-training` (PR #46), also saved as the branch `archive/gnn-training` so it
survives if the PR branch is deleted.

## If it is ever revived

1. Move the files back to their old paths under `model/` (`git mv archive/gnn/model/... model/...`).
2. Restore `requirements-gnn.txt` in CI and the `-Gnn` option in `setup_test_env.ps1`/`.sh`
   (see the commit that created this folder).
3. Check out the branch `archive/gnn-training` for the training code.
4. Note: `src/data.py` has its own label rules (e.g. treating "not placed" as rejected) that
   differ from `capsis_model/data.py`; reconcile them before comparing results.

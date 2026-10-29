"""Day 1, Task 1: verify that every tool works and the data is in place.

Run from the project folder:   python scripts/check_env.py
Every line should end in OK. Fix the first FAIL before moving on.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # lets us import src/

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--skip-data", action="store_true", help="Check tools without private CSVs (CI)")
args = parser.parse_args()
results = []


def check(name, fn):
    try:
        detail = fn()
        results.append(True)
        print(f"[ OK ] {name}" + (f"  ({detail})" if detail else ""))
    except Exception as e:  # show the error, keep checking the rest
        results.append(False)
        print(f"[FAIL] {name}: {type(e).__name__}: {e}")


# 1. Python version
def py():
    v = sys.version_info
    assert (3, 10) <= (v.major, v.minor) <= (3, 12), f"found {v.major}.{v.minor}; use 3.11"
    return f"{v.major}.{v.minor}.{v.micro}"


check("Python 3.10-3.12", py)

# 2. Core libraries
for mod in [
    "numpy",
    "pandas",
    "scipy",
    "sklearn",
    "networkx",
    "matplotlib",
    "pulp",
    "torch",
    "torch_geometric",
    "lightgbm",
    "xgboost",
    "catboost",
    "pyarrow",
    "openpyxl",
    "cryptography",
]:
    check(f"import {mod}", lambda m=mod: __import__(m).__version__)


# 3. PyTorch does real work
def torch_math():
    import torch

    x = torch.randn(3, 4, requires_grad=True)
    (x**2).sum().backward()
    assert x.grad is not None
    return "autograd works, CUDA=" + str(torch.cuda.is_available())


check("PyTorch autograd", torch_math)


# 4. A tiny heterogeneous GraphSAGE forward pass: the exact pattern we use on Day 2
def pyg_hetero():
    import torch
    import torch_geometric.transforms as T
    from torch_geometric.data import HeteroData
    from torch_geometric.nn import SAGEConv, to_hetero

    g = HeteroData()
    g["student"].x = torch.randn(4, 3)
    g["section"].x = torch.randn(5, 6)
    g["student", "requested", "section"].edge_index = torch.tensor([[0, 1, 2, 3], [0, 0, 1, 4]])
    g = T.ToUndirected()(g)  # adds section -> student edges

    class Enc(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.c1 = SAGEConv((-1, -1), 8)
            self.c2 = SAGEConv((-1, -1), 8)

        # to_hetero finds the edge input by its name, so it must be "edge_index"
        def forward(self, x, edge_index):
            return self.c2(self.c1(x, edge_index).relu(), edge_index)

    model = to_hetero(Enc(), g.metadata(), aggr="sum")
    out = model(g.x_dict, g.edge_index_dict)
    return f"student {tuple(out['student'].shape)}, section {tuple(out['section'].shape)}"


check("PyG heterogeneous GraphSAGE", pyg_hetero)


# 5. PuLP solves a tiny integer program (the Step 3 optimizer)
def pulp_solve():
    import pulp

    prob = pulp.LpProblem("t", pulp.LpMaximize)
    x = pulp.LpVariable("x", cat="Binary")
    y = pulp.LpVariable("y", cat="Binary")
    prob += 2 * x + 3 * y
    prob += x + y <= 1
    prob.solve(pulp.PULP_CBC_CMD(msg=False))
    assert pulp.value(y) == 1
    return "CBC solver found the optimum"


check("PuLP + CBC", pulp_solve)


# 6. Data files are in place
def data_files():
    from src import config

    missing = [
        name for key, name in config.CLEAN_FILES.items() if not config.clean_path(key).exists()
    ]
    assert not missing, "missing: " + ", ".join(missing)
    return f"{len(config.CLEAN_FILES)} clean CSVs found"


if args.skip_data:
    print("[SKIP] Clean data (tool-only check)")
else:
    check("Clean data files", data_files)

print()
print(
    "All checks passed. Ready for Task 2."
    if all(results)
    else f"{results.count(False)} check(s) failed. Fix the first FAIL above."
)
sys.exit(0 if all(results) else 1)

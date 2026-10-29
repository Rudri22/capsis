"""pytest tests (also runnable with: python tests/test_model.py)."""

import numpy as np
import pandas as pd

from capsis_model import metrics as M
from capsis_model.features import FEATURES, LEAKAGE_COLS
from capsis_model.optimizer import OptimizerConfig, solve


def _spec_example():
    # SCRUM-10 worked example: A, B, C request section 1 (1 free seat); D's only option is reject.
    true = pd.Series({"A": "101", "B": "102", "C": "REJECT", "D": "REJECT"})
    pred = pd.Series({"A": "101", "B": "102", "C": "102", "D": "REJECT"})
    req = {"A": "101", "B": "101", "C": "101", "D": "201"}
    tcls = pd.Series({k: M.choice_class(v, req[k]) for k, v in true.items()})
    return true, pred, tcls


def test_spec_worked_example():
    true, pred, tcls = _spec_example()
    viol = pd.Series(0, index=true.index)
    assert M.resolution_rate(pred, viol).mean() == 0.75
    assert M.agreement(pred, true).mean() == 0.75
    pc = M.per_class_agreement(pred, true, tcls)
    assert (
        pc["placed_requested"] == 100 and pc["placed_alternative"] == 100 and pc["rejected"] == 50
    )
    assert round(pc["macro"], 1) == 83.3


def test_choice_classes():
    assert M.choice_class("NEW", "101") == "placed_new_section"
    assert M.choice_class("REJECT", "101") == "rejected"
    assert M.choice_class("101", "101") == "placed_requested"
    assert M.choice_class("102", "101") == "placed_alternative"


def test_no_leakage_columns_in_features():
    assert not (set(FEATURES) & LEAKAGE_COLS)


def test_bootstrap_and_mcnemar():
    a = np.array([1, 0, 1, 0, 1, 0, 1, 0])
    b = np.ones(8, int)
    ci = M.paired_bootstrap(a, b, n=500)
    assert ci["diff"] == 50 and ci["lo"] > 0
    assert M.mcnemar(a, b)["model_only"] == 4


def test_optimizer_respects_seats_and_clashes():
    f = pd.DataFrame(
        {
            "request_id": ["A", "A", "B", "B", "C", "C"],
            "option_id": ["101", "102", "101", "102", "101", "102"],
            "course": ["X"] * 6,
            "clash_minutes": [0, 0, 0, 30, 0, 0],
        }
    )
    free = pd.Series({101: 1.0, 102: 1.0})
    cfg = OptimizerConfig(max_added_seats=0)
    sol = solve(f, np.array([0.9, 0.1, 0.8, 0.95, 0.7, 0.6]), free, cfg)
    ch = sol[sol["chosen"] == 1]
    assert ch["request_id"].is_unique and len(ch) == 2  # 2 seats, 3 requests
    assert not ((ch["request_id"] == "B") & (ch["option_id"] == "102")).any()  # clash forbidden
    v = M.violations(sol, free, 0)
    assert v["V_cap"] == 0 and v["V_time"] == 0


if __name__ == "__main__":
    import sys

    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("PASS", name)
            except AssertionError as e:
                fails += 1
                print("FAIL", name, e)
    sys.exit(fails)

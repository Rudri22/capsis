"""Uncertainty and pooling checks for the development report."""

import importlib
from pathlib import Path

import pandas as pd
import pytest


@pytest.fixture
def analysis(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("analyse_improvement")


def test_paired_interval_resamples_students_and_refuses_duplicate_rows(analysis):
    a = pd.DataFrame(
        {
            "request_id": ["a", "b", "c"],
            "student": ["s1", "s1", "s2"],
            "decision": ["rejected"] * 3,
            "tree": ["requested section"] * 3,
        }
    )
    b = a.copy()
    b["tree"] = "rejected"
    result = analysis.paired_student_interval(a, b, "tree", "tree", repetitions=50)
    assert result["students"] == 2 and result["requests"] == 3
    assert result["delta_accuracy_pp"] == 100
    assert result["conditional_95pct_student_bootstrap_pp"] == [100, 100]
    with pytest.raises(ValueError, match="one matching row"):
        analysis.paired_student_interval(pd.concat([a, a.iloc[[0]]]), b, "tree", "tree")
    b.loc[0, "student"] = "changed"
    with pytest.raises(ValueError, match="targets or students"):
        analysis.paired_student_interval(a, b, "tree", "tree")


def test_pools_crossfit_but_keeps_each_forward_term_separate(analysis):
    def evaluation(n):
        return {
            "models": {
                "tree": {"confusion": [[n, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]}
            }
        }

    result = analysis.summaries(
        {
            "evaluations": {
                "student-crossfit:1": evaluation(3),
                "student-crossfit:2": evaluation(7),
                "forward-term:202610": evaluation(8),
                "forward-term:202620": evaluation(9),
            }
        }
    )
    assert {r["evaluation"]: r["requests"] for r in result} == {
        "student-crossfit": 10,
        "forward-term:202610": 8,
        "forward-term:202620": 9,
    }

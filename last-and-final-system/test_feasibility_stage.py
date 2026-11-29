from dataclasses import dataclass

import pytest

from feasibility_stage import check_options


@dataclass
class Rule:
    rule: str
    status: str


class Checker:
    def __init__(self):
        self._requests = {"r1": {"term_code": 202710}}
        self.calls = []

    def check(self, request, option, stop_on_fail):
        self.calls.append((request, option, stop_on_fail))
        return [Rule("R5", "WARN"), Rule("R6", "FAIL")]


def test_warnings_and_failures_are_reported_without_a_placement():
    checker = Checker()
    result = check_options(checker, 202710, [("r1", "123")])
    assert result[0]["has_warnings"] and result[0]["hard_failure"]
    assert result[0]["rules"] == [{"rule": "R5", "status": "WARN"},
                                   {"rule": "R6", "status": "FAIL"}]
    assert checker.calls == [("r1", "123", False)]


def test_rejects_cross_semester_and_duplicate_options():
    checker = Checker()
    with pytest.raises(ValueError, match="different semester"):
        check_options(checker, 202620, [("r1", "123")])
    with pytest.raises(ValueError, match="Duplicate"):
        check_options(checker, 202710, [("r1", "123"), ("r1", "123")])
    assert checker.calls == []

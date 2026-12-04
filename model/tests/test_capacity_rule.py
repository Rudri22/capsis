import pytest

from capsis_model.capacity_rule import capacity_rule


@pytest.mark.parametrize("asked,alternatives,unmet,expected", [
    (1, 3, 10, "requested section"),
    (0, 2, 10, "another section"),
    (-1, 1, -5, "another section"),
    (0, 0, 1, "new section"),
    (0, 0, 0, "rejected"),
    (None, 2, 1, "requested section"),
    (float("nan"), 2, 1, "requested section"),
    (0, None, 0, "new section"),
    (0, 0, None, "new section"),
])
def test_capacity_rule_keeps_unknowns_distinct_from_verified_full(
    asked, alternatives, unmet, expected,
):
    assert capacity_rule({"asked_room_seats_left_at_open": asked,
                          "clash_free_alternatives": alternatives,
                          "course_unmet_room": unmet}) == expected

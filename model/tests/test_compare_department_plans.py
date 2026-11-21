import pytest

from capsis_model.compare_department_plans import compare_plans


def snapshot():
    return {
        "term_code": "demo",
        "evidence_status": "synthetic",
        "evidence_reference": "Illustrative comparison",
        "complete_section_inventory": True,
        "sections": [
            {"crn": "A", "course": "X", "usable_capacity": 10, "starting_enrollment": 5},
            {"crn": "B", "course": "X", "usable_capacity": 10, "starting_enrollment": 5},
        ],
        "requests": [
            {"request_id": "1", "student": "s1", "course": "X", "held_crn": None, "requested_crn": "A"},
            {"request_id": "2", "student": "s2", "course": "X", "held_crn": None, "requested_crn": "A"},
        ],
        "department": {"opened_sections": [], "final_sections": {"1": "A", "2": "B"}},
        "model": {"opened_sections": [], "final_sections": {"1": "A", "2": "A"}},
    }


def test_more_requested_sections_cannot_hide_worse_balance():
    course = compare_plans(snapshot())["courses"][0]
    assert course["access_change"] == 0
    assert course["department"]["fill_gap_pp"] == 0
    assert course["model"]["fill_gap_pp"] == 20
    assert course["requested_section_change"] == 1
    assert course["verdict"] == "falls_short"


def test_different_assignments_can_meet_the_department_target():
    data = snapshot()
    data["model"]["final_sections"] = {"1": "B", "2": "A"}
    course = compare_plans(data)["courses"][0]
    assert course["fill_gap_change_pp"] == 0
    assert course["access_change"] == 0
    assert course["verdict"] == "meets_access_and_applicable_balance_targets"


def test_access_loss_fails_even_with_a_better_balance_gap():
    data = snapshot()
    data["department"]["final_sections"] = {"1": "A", "2": "A"}
    data["model"]["final_sections"] = {"1": "A", "2": None}
    course = compare_plans(data)["courses"][0]
    assert course["fill_gap_change_pp"] == -10
    assert course["access_change"] == -1
    assert course["verdict"] == "falls_short"


def test_transfer_releases_old_seat_and_retains_course_access():
    data = snapshot()
    data["requests"][0]["held_crn"] = "A"
    data["model"]["final_sections"] = {"1": "B", "2": "B"}
    course = compare_plans(data)["courses"][0]
    assert course["access_change"] == 0
    assert course["model"]["new_access"] == 1
    assert course["model"]["lost_access"] == 0
    assert [s["final_enrollment"] for s in course["model"]["sections"]] == [4, 7]


def test_single_active_section_is_not_compared_as_a_zero_gap():
    data = snapshot()
    data["sections"][1].update(starting_enrollment=0, initially_open=False)
    data["department"]["final_sections"]["2"] = "A"
    data["model"].update(opened_sections=["B"], final_sections={"1": "A", "2": "B"})
    course = compare_plans(data)["courses"][0]
    assert course["department"]["fill_gap_pp"] is None
    assert course["model"]["fill_gap_pp"] == 50
    assert course["balance_check"] == "not_comparable"
    assert course["verdict"] == "needs_review"


@pytest.mark.parametrize("change, error", [
    (lambda d: d.update(evidence_status="reconstructed"), "verified request-time"),
    (lambda d: d["model"]["final_sections"].pop("2"), "exactly the same requests"),
    (lambda d: d["sections"][0].update(usable_capacity=6), "usable section capacity"),
    (lambda d: d["requests"][1].update(student="s1"), "Duplicate student/course"),
])
def test_unsupported_inputs_are_rejected(change, error):
    data = snapshot()
    change(data)
    with pytest.raises(ValueError, match=error):
        compare_plans(data)

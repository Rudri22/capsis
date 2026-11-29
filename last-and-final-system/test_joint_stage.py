from joint_stage import Resource, propose


def request(rid, prediction="requested section", level="E4", elective=False):
    return {"request_id": rid, "term_code": 202710, "semester_type": "spring",
            "class_level": level, "technical_elective": elective,
            "requested_crn": "100", "prediction": prediction}


def option(rid, clash=False):
    return {"request_id": rid, "term_code": 202710, "crn": "100", "hard_failure": False,
            "section_resource": "sec", "room_resources": ["room"], "clash": clash}


def test_clash_is_advisory_but_lowers_priority():
    resources = {"sec": Resource(remaining=1), "room": Resource(remaining=1)}
    result = propose(202710, [request("a"), request("b")],
                     [option("a", True), option("b", False)], resources, resource_term_code=202710)
    assert [o["request_id"] for o in result["proposals"]] == ["b"]


def test_elective_does_not_break_e4_tie_and_staff_review_is_flagged():
    resources = {"sec": Resource(remaining=1), "room": Resource(remaining=1)}
    result = propose(202710, [request("a", elective=True), request("b")],
                     [option("a"), option("b")], resources, resource_term_code=202710)
    assert not result["proposals"]
    assert len(result["pending_tie_proposals"]) == 1
    assert result["rerun_after_tie_decision"]
    assert result["priority_ties"][0]["request_ids"] == ["a", "b"]


def test_new_and_rejected_decisions_are_not_allocated():
    result = propose(202710, [request("a", "new section"), request("b", "rejected")], [], {}, resource_term_code=202710)
    assert not result["proposals"]
    assert "staff" in result["staff_review"]["a"].lower()
    assert "staff" in result["staff_review"]["b"].lower()


def test_inventory_from_other_semester_is_rejected():
    import pytest
    with pytest.raises(ValueError, match="inventory"):
        propose(202710, [request("a")], [option("a")],
                {"sec": Resource(remaining=1), "room": Resource(remaining=1)}, resource_term_code=202620)


def test_joint_expansion_is_provisional_and_respects_room():
    resources={'section:100':Resource(remaining=0,balance_group='EECE 123',occupied=20,capacity=20),
               'room':Resource(remaining=1)}
    rows=[dict(option(rid),section_resource='section:100') for rid in ('a','b')]
    result=propose(202710,[request('a'),request('b')],rows,resources,resource_term_code=202710,
                   historical_course_limits={'EECE 123':2})
    assert not result['proposals']
    scenario=result['historical_expansion_scenario']
    assert scenario['staff_approval_required']
    assert len(scenario['proposals'])==1
    assert scenario['additional_seats_by_section']['section:100']==1

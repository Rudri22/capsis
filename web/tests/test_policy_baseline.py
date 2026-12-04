import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from workflow.policy_baseline import route


def request(rid, crn="1", **extra):
    return {"request_id": rid, "requested_crns": [crn], "any_section": False,
            "semester_type": "fall", "class_level": "E3", "technical_elective": None,
            "submitted_at": "2026-01-01T08:00:00Z", **extra}


def section(crn, occupied=9, capacity=10, remaining=1):
    return {"section:" + crn: {"occupied": occupied, "capacity": capacity,
                              "remaining": remaining}}


def option(rid, crn, pools=(), **extra):
    return {"request_id": rid, "crn": crn, "section_resource": "section:" + crn,
            "room_resources": list(pools), "hard_failure": False, "clash": False, **extra}


def test_current_space_and_balance_choose_alternative_without_opening_features():
    payload = {"requests": [request("a")],
               "options": [option("a", "1"), option("a", "2")],
               "resources": {**section("1"), **section("2", occupied=1)}}
    before = deepcopy(payload)
    result = route(payload)
    assert result["predictions"] == {"a": "another section"}
    assert result["provisional_witness"] == {"a": "2"}
    assert payload == before


def test_preferred_section_breaks_equal_fill_tie():
    payload = {"requests": [request("a", "2")],
               "options": [option("a", "1"), option("a", "2")],
               "resources": {**section("1"), **section("2")}}
    assert route(payload)["provisional_witness"] == {"a": "2"}


def test_shared_room_reservation_prevents_double_spend():
    payload = {"requests": [request("a"), request("b", "2")],
               "options": [option("a", "1", ["shared"]), option("b", "2", ["shared"])],
               "resources": {**section("1"), **section("2"), "shared": {"remaining": 1}}}
    result = route(payload)
    assert len(result["provisional_witness"]) == 1
    assert result["predictions"]["b"] == "new section"


def test_new_course_pair_conflict_uses_same_resource_mechanism():
    payload = {"requests": [request("a"), request("b", "2")],
               "options": [option("a", "1", ["conflict"]), option("b", "2", ["conflict"])],
               "resources": {**section("1"), **section("2"), "conflict": {"remaining": 1}}}
    assert len(route(payload)["provisional_witness"]) == 1


@pytest.mark.parametrize("field,value", [("hard_failure", True), ("clash", True)])
def test_hard_failure_or_clash_is_never_a_choice(field, value):
    payload = {"requests": [request("a")], "options": [option("a", "1", **{field: value})],
               "resources": section("1")}
    assert route(payload)["predictions"] == {"a": "new section"}


def test_unknown_capacity_is_held_and_equal_time_planning_is_reproducible():
    payload = {"requests": [request("b"), request("a")],
               "options": [option("b", "1"), option("a", "1")],
               "resources": section("1", remaining=None)}
    assert not route(payload)["provisional_witness"]
    payload["resources"]["section:1"]["remaining"] = 1
    first = route(payload)
    payload["requests"].reverse()
    payload["options"].reverse()
    assert route(payload) == first


def test_common_priority_precedes_oldest_submission_then_oldest_breaks_tie():
    payload = {"requests": [request("a"), request("b", class_level="E4",
                submitted_at="2026-01-02T08:00:00Z")],
               "options": [option("a", "1"), option("b", "1")],
               "resources": section("1")}
    assert route(payload)["provisional_witness"] == {"b": "1"}
    payload["requests"][1]["class_level"] = "E3"
    assert route(payload)["provisional_witness"] == {"a": "1"}


def test_any_section_permission_preserves_requested_route_and_no_model_is_read():
    payload = {"requests": [request("a", any_section=True, prediction="rejected")],
               "options": [option("a", "2")], "resources": section("2"),
               "fall_outcomes": {"a": "rejected"}, "tree_nodes": "must not be read"}
    assert route(payload)["predictions"] == {"a": "requested section"}


def test_missing_resource_evidence_refuses_instead_of_inventing_capacity():
    payload = {"requests": [request("a")], "options": [option("a", "1", ["missing"])],
               "resources": section("1")}
    with pytest.raises(ValueError, match="resource"):
        route(payload)


@pytest.mark.parametrize("requested_only", [False, True])
def test_standalone_assignment_never_executes_allocator_or_tree(monkeypatch, requested_only):
    from workflow import demo_tree, pr70
    from workflow.management.commands.audit_predictor_baselines import policy_baseline

    def forbidden(*args, **kwargs):
        raise AssertionError("A real solver or learned prediction must never run")

    payload = {"requests": [request("7")], "options": [option("7", "1")],
               "resources": section("1")}

    def prepare_inventory(*args, **kwargs):
        assert demo_tree.explain({}) == ("new section", [])
        _, checks = demo_tree.explain({})
        checks.append({"label": "guard on only this request"})
        assert demo_tree.explain({}) == ("new section", [])
        response = pr70.subprocess.run(["must-be-intercepted"], input=json.dumps(payload))
        assert json.loads(response.stdout)["proposals"] == []
        return {"recommendations": {"7": "new section"},
                "tree_predictions": {"7": "new section"},
                "allocations": {"7": {"section_id": None, "review": ""}}}

    monkeypatch.setattr(pr70, "build", prepare_inventory)
    monkeypatch.setattr(pr70.subprocess, "run", forbidden)
    monkeypatch.setattr(demo_tree, "explain", forbidden)
    term = SimpleNamespace(sections=SimpleNamespace(all=lambda: [
        SimpleNamespace(crn="1", pk=99)]))
    mapping, recipe, result = policy_baseline(
        term, {"ref": SimpleNamespace(pk=7)}, {}, {}, {}, {}, requested_only=requested_only)
    assert mapping == {"ref": "requested section"}
    assert result["allocations"]["7"] == {"section_id": 99, "review": ""}
    assert recipe["allocator_invocations"] == 0
    assert recipe["uses_tree_features_or_predictions"] is False
    assert result["optimizer_diagnostics"] == {"optimal": None, "allocator_invocations": 0}

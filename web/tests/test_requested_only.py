from workflow.requested_only import route


def request(rid, preferred, **extra):
    return {"request_id": rid, "requested_crns": preferred, "any_section": False,
            "submitted_at": "2026-01-01T08:00:00Z", **extra}


def option(rid, crn, **extra):
    return {"request_id": rid, "crn": crn, "section_resource": crn,
            "room_resources": ["shared"], "hard_failure": False, "clash": False, **extra}


def test_requested_only_never_uses_available_unrequested_section():
    payload = {"requests": [request("a", ["1"])],
               "options": [option("a", "1"), option("a", "2")],
               "resources": {"1": {"remaining": 0}, "2": {"remaining": 20},
                             "shared": {"remaining": 20}}}
    assert route(payload)["provisional_witness"] == {}
    assert route(payload)["predictions"] == {"a": "new section"}


def test_only_explicitly_requested_crns_are_choices_unless_any_section_is_yes():
    payload = {"requests": [request("a", ["1", "2"])],
               "options": [option("a", "1"), option("a", "2")],
               "resources": {"1": {"remaining": None}, "2": {"remaining": 1},
                             "shared": {"remaining": 1}}}
    assert route(payload)["provisional_witness"] == {"a": "2"}
    payload["requests"][0]["requested_crns"] = []
    assert route(payload)["provisional_witness"] == {}
    payload["requests"][0]["any_section"] = True
    assert route(payload)["provisional_witness"] == {"a": "2"}


def test_oldest_first_consumes_shared_seat_once_without_class_or_balance_score():
    payload = {"requests": [request("a", ["1"], class_level="E4",
                            submitted_at="2026-01-02T08:00:00Z"),
                            request("b", ["2"], class_level="E1")],
               "options": [option("a", "1"), option("b", "2")],
               "resources": {"1": {"remaining": 1}, "2": {"remaining": 1},
                             "shared": {"remaining": 1}}}
    assert route(payload)["provisional_witness"] == {"b": "2"}


def test_clashing_requested_section_stays_unresolved_even_if_capacity_exists():
    payload = {"requests": [request("a", ["1"])],
               "options": [option("a", "1", clash=True)],
               "resources": {"1": {"remaining": 1}, "shared": {"remaining": 1}}}
    assert not route(payload)["provisional_witness"]


def test_equal_or_missing_timestamps_only_have_reproducible_planning_order():
    payload = {"requests": [request("b", ["1"], submitted_at=None),
                            request("a", ["1"], submitted_at=None)],
               "options": [option("b", "1"), option("a", "1")],
               "resources": {"1": {"remaining": 1}, "shared": {"remaining": 1}}}
    first = route(payload)
    payload["requests"].reverse()
    payload["options"].reverse()
    assert route(payload) == first

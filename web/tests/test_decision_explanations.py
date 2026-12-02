import pytest

from workflow import decision_explanations as explanations


def split_on(field):
    return {"nodes": [
        {"feature": field, "threshold": 7.5, "missing_goes_left": True,
         "left": 1, "right": 2},
        {"recommendation": "requested section"}, {"recommendation": "another section"},
    ]}


@pytest.mark.parametrize("field,value,expected", [
    ("course_unmet_room", -60, "exceeded course request demand by 60 seats"),
    ("course_unmet_room", 12, "requests exceeded available room space by 12 seats"),
    ("asked_room_seats_left_at_open", -6, "6 seats over room capacity"),
    ("requested_crn_requests", 5, "5 other requests"),
    ("clash_free_alternatives", 3, "Request-time data listed 3 alternative sections"),
    ("course_total_requests_per_seat", .25, "25% of its combined published seat count"),
])
def test_tree_factors_use_concrete_facts_without_exposing_thresholds(field, value, expected):
    factors = explanations.model_factors({field: value}, split_on(field))
    assert len(factors) == 1
    assert expected in factors[0]
    assert "7.5" not in factors[0]


def test_unknown_factor_is_not_described_as_zero_or_available_space():
    factors = explanations.model_factors(
        {"asked_room_seats_left_at_open": None}, split_on("asked_room_seats_left_at_open")
    )
    assert "not recorded" in factors[0]
    assert "0 room seats" not in factors[0]


def test_saved_demo_estimate_is_not_presented_as_verified_opening_day_counts():
    factors = explanations.model_factors(
        {"asked_room_seats_left_at_open": 26}, split_on("asked_room_seats_left_at_open"),
        saved_demo=True,
    )
    assert "saved estimate" in factors[0]
    assert "at form opening" not in factors[0]


@pytest.mark.django_db
def test_live_registration_takes_precedence_over_an_old_allocator_warning(a_request):
    run = {"allocations": {str(a_request.pk): {
        "review": "Same-priority competition with missing or identical submission times: "
                  "staff must decide.",
    }}}
    result = explanations.placement_status(a_request, run, [a_request.requested_section], False)
    assert "uploaded timetable" in result["title"]
    assert "adding a seat" in result["action"]
    assert "priority" not in result["message"]
    assert not result["warning"]


@pytest.mark.django_db
def test_tie_explanation_does_not_invent_missing_timestamps(a_request):
    run = {"allocations": {str(a_request.pk): {
        "review": "Same-priority competition with missing or identical submission times: "
                  "staff must decide.",
    }}, "priority_ties": [{
        "request_ids": [str(a_request.pk), "other"],
        "resource": "section:" + a_request.requested_section.crn,
        "remaining": 1, "missing_timestamps": 0, "repeated_timestamps": 0,
    }]}
    result = explanations.placement_status(a_request, run, [], False)
    assert "2 equally ranked requests competed for 1 remaining seat" in result["message"]
    assert "no usable submission time" not in result["message"]
    assert "identical submission" not in result["message"]
    assert "Verify submission order" in result["action"]


@pytest.mark.django_db
def test_selected_section_checks_explain_pending_conflicts_and_available_seats(a_request, sections):
    chosen, pending = sections
    pending.days = chosen.days
    pending.start_minute = chosen.start_minute
    pending.end_minute = chosen.end_minute
    result = explanations.section_check(
        a_request, chosen, [], [pending], False, {chosen.pk: {"available": 2}}
    )
    assert any("Time conflict with pending allocation" in fact for fact in result["facts"])
    assert any("2 additional seats" in fact for fact in result["facts"])
    assert not any("No time conflict" in fact for fact in result["facts"])


@pytest.mark.django_db
@pytest.mark.parametrize("agreed", [True, False])
def test_saved_department_decision_replaces_stale_allocator_warning(a_request, agreed):
    result = explanations.placement_status(a_request, {"allocations": {str(a_request.pk): {
        "review": "Same-priority competition", "section_id": None,
    }}}, [], False, review={"agreed": agreed})
    assert not result["warning"]
    assert "priority" not in result["title"].lower()
    assert ("pending registration" if agreed else "disagreed") in result["title"]


@pytest.mark.django_db
def test_current_shared_seat_explanation_includes_other_course_agreements(a_request):
    from tests.test_physical_capacity import crosslisted
    from workflow.physical_capacity import ledger, spend

    first, second = crosslisted(a_request.term, 8)
    balances, _ = spend(ledger(a_request.term), {first.pk: 1, second.pk: 2})
    result = explanations.section_check(a_request, first, [], [], False, balances)
    assert any("4 additional seats available: 40 physical places − 33 enrolled − 3 agreed places"
               in fact for fact in result["facts"])
    assert any("EECE 690" in fact for fact in result["facts"])


@pytest.mark.django_db
def test_unverified_shared_room_does_not_claim_a_verified_zero_seat_limit(a_request):
    result = explanations.section_check(a_request, a_request.requested_section, [], [], False, {
        a_request.requested_section_id: {"available": 0, "seat_check": {
            "capacity": None, "enrolled": None, "agreed": 0, "available": 0,
        }},
    })
    assert any("needs verification" in fact for fact in result["facts"])
    assert not any("under the verified limits" in fact for fact in result["facts"])

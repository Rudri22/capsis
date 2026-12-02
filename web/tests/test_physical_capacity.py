"""Shared cross-listed seats use combined occupancy, including public vacancies."""

from datetime import date

import pytest

from core.models import Course, Request, Section, Student
from tests import test_workflow
from workflow import demo_tree, services, setup_data
from workflow.models import Meeting, ReviewFacts, SeatHeadroom
from workflow.physical_capacity import ledger, spend
from workflow.setup_models import SemesterRoom

capacity_workflow = test_workflow.ready

pytestmark = pytest.mark.django_db


def crosslisted(term, graduate_enrolled=10, codes=("EECE 490", "EECE 690")):
    SemesterRoom.objects.create(term=term, room="Shared 101", capacity=40, status="confirmed")
    sections = []
    for code, public, enrolled, crn in (
        (codes[0], 25, 25, "10101"), (codes[1], 10, graduate_enrolled, "10102")
    ):
        course, _ = Course.objects.get_or_create(code=code, defaults={"level": 400})
        section = Section.objects.create(
            term=term, course=course, crn=crn, number="1", capacity=public,
            room_capacity=40, room="Shared 101", days="M", start_minute=540, end_minute=590,
        )
        SeatHeadroom.objects.create(
            section=section, term_name=term.name, crn=crn, course_label=code,
            public_capacity=public, enrolled=enrolled, room="Shared 101", room_capacity=40,
            seats_left=0, request_count=0, captured_on=date(2026, 1, 1), source_digest="test",
        )
        sections.append(section)
    setup_data.refresh_resources(term)
    return sections


@pytest.mark.parametrize(("graduate_enrolled", "available"), [(10, 5), (8, 7), (20, 0)])
def test_live_and_replay_include_shared_published_vacancies(term, graduate_enrolled, available):
    first, second = crosslisted(term, graduate_enrolled)
    live = services.seat_balances(term)
    assert live[first.pk]["available"] == live[second.pk]["available"] == available
    replay, _ = demo_tree.section_balances(term, {}, {})
    expected = 5 if graduate_enrolled > 10 else available
    assert replay[first.pk]["available"] == replay[second.pk]["available"] == expected
    assert services.assignable_capacity(term, [first, second], live) == available


def test_approvals_in_either_course_spend_one_shared_seat_and_withdrawal_restores_it(term):
    first, second = crosslisted(term, 8)
    facts = ledger(term)
    balances, _ = spend(facts, {first.pk: 1, second.pk: 2})
    assert balances[first.pk]["available"] == balances[second.pk]["available"] == 4
    assert balances[first.pk]["starting_enrolled"] == 25
    assert balances[second.pk]["starting_enrolled"] == 8
    restored, _ = spend(facts, {first.pk: 1, second.pk: 1})
    assert restored[first.pk]["available"] == restored[second.pk]["available"] == 5


def test_same_room_at_another_time_does_not_share_seats(term):
    first, second = crosslisted(term, 8)
    second.start_minute, second.end_minute = 600, 650
    second.save()
    setup_data.refresh_resources(term)
    facts = ledger(term)
    balances, _ = spend(facts, {first.pk: 1})
    assert balances[first.pk]["available"] == 14
    assert balances[second.pk]["available"] == 32


def test_unverified_room_cannot_supply_shared_seats(term):
    first, second = crosslisted(term, 8)
    term.setup_rooms.update(status="uncertain")
    setup_data.refresh_resources(term)
    balances = services.seat_balances(term)
    assert balances[first.pk]["available"] == balances[second.pk]["available"] == 0


def test_tightest_lab_limits_only_the_section_using_that_lab(term):
    first, second = crosslisted(term, 8)
    SemesterRoom.objects.create(term=term, room="Lab 202", capacity=9, status="confirmed")
    Meeting.objects.create(section=second, room="Shared 101", days="M",
                           start_minute=540, end_minute=590)
    Meeting.objects.create(section=second, room="Lab 202", days="T",
                           start_minute=540, end_minute=590)
    setup_data.refresh_resources(term)
    facts = ledger(term)
    assert facts[first.pk]["starting_available"] == 7
    assert facts[second.pk]["starting_available"] == 1
    balances, _ = spend(facts, {second.pk: 1})
    assert balances[first.pk]["available"] == 6
    assert balances[second.pk]["available"] == 0


def test_solver_and_department_approval_share_the_same_physical_balance(
    capacity_workflow, admin_user
):
    row = capacity_workflow
    first, second = crosslisted(row.term, 8)
    row.requested_section = first
    row.save()
    graduate = Student.objects.create(pseudonym="S-graduate", major="ECE", class_level=5)
    request = Request.objects.create(
        term=row.term, course=second.course, student=graduate, requested_section=second,
        error_type="capacity", submitted_at=row.submitted_at,
    )
    ReviewFacts.objects.create(request=request, eligibility_verified=True, eligible=True,
                               evidence="Verified synthetic eligibility")
    plan = services.generate(row.term, admin_user)
    assert plan.items.exclude(section=None).count() == 2
    services.approve(plan, admin_user)
    balances = services.seat_balances(row.term)
    assert balances[first.pk]["available"] == balances[second.pk]["available"] == 5
    assert balances[first.pk]["approved"] == balances[second.pk]["approved"] == 1
    assert balances[first.pk]["reserve_used"] == balances[second.pk]["reserve_used"] == 2
    services.reject(plan.items.get(request=request), admin_user, "Synthetic withdrawal")
    balances = services.seat_balances(row.term)
    assert balances[first.pk]["available"] == balances[second.pk]["available"] == 6


@pytest.mark.parametrize("codes", [
    ("EECE 410", "EECE 610"), ("EECE 503P", "EECE 798S"), ("EECE 460", "EECE 660"),
])
def test_capacity_rule_is_generic_for_every_crosslisted_course_pair(term, codes):
    first, second = crosslisted(term, 8, codes=codes)
    balances, _ = spend(ledger(term), {first.pk: 2, second.pk: 1})
    assert balances[first.pk]["available"] == balances[second.pk]["available"] == 4

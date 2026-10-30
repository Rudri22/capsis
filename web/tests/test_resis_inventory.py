"""Full inventory identity, shared budgets, and exact meeting-resource checks."""

import csv
from datetime import date

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse

from core.models import Request, Student
from tests import test_workflow
from workflow import services
from workflow.models import CourseSeatBudget, Meeting, ReviewFacts, SeatHeadroom

inventory_setup = test_workflow.ready

pytestmark = pytest.mark.django_db


def bundle(tmp_path, request):
    first, second = list(request.term.sections.all())
    code = request.term.code
    rows = []
    for section, course, enrolled, limit, room, size, left in (
        (first, first.course.code, 21, 20, "A", 50, 9),
        (second, "EECE 690", 20, 18, "B", 20, 0),
    ):
        rows.append(
            dict(
                semester=request.term.name,
                term_code=code,
                crn=section.crn,
                course=course,
                section=section.number,
                title="Synthetic cross-list",
                enrolled=str(enrolled),
                public_limit=str(limit),
                extra_seats_given_historical=str(max(0, enrolled - limit)),
                capacity_requests="1",
                tightest_room=room,
                tightest_room_capacity=str(size),
                seats_left_physical=str(left),
                shared_with_crns=second.crn if section == first else first.crn,
                flags="",
            )
        )
    meetings = []
    for section in (first, second):
        meetings.append(
            dict(
                term_code=code,
                crn=section.crn,
                days="MWF",
                start_24="09:00",
                end_24="09:50",
                meeting_type="Lecture",
                room="A",
                room_capacity="50",
                room_capacity_status="confirmed",
                sharing_group_id=code + "-G1",
                group_enrolled="41",
                seats_left_in_room="9",
            )
        )
    meetings.append(
        dict(
            term_code=code,
            crn=second.crn,
            days="TR",
            start_24="10:00",
            end_24="10:50",
            meeting_type="Lab",
            room="B",
            room_capacity="20",
            room_capacity_status="confirmed",
            sharing_group_id="",
            group_enrolled="20",
            seats_left_in_room="0",
        )
    )
    tables = {
        "sections": rows,
        "meetings": meetings,
        "rooms": [dict(room="A", capacity="50")],
        "sharing_groups": [
            dict(
                term_code=code,
                sharing_group_id=code + "-G1",
                exact_same_time="yes",
                crns=first.crn + " " + second.crn,
                room="A",
                room_capacity="50",
                total_enrolled="41",
                seats_left="9",
            )
        ],
        "unmatched_request_crns": [],
    }
    for name, records in tables.items():
        with (tmp_path / (name + ".csv")).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]) if records else ["crn"])
            writer.writeheader()
            writer.writerows(records)
    return first, second


def test_full_inventory_import_is_atomic_repeatable_and_preserves_manual_budget(
    inventory_setup, tmp_path, client, admin_user
):
    ready = inventory_setup
    first, second = bundle(tmp_path, ready)
    original = second.course_id
    CourseSeatBudget.objects.filter(term=ready.term).update(from_history=True)
    call_command("import_resis_inventory", str(tmp_path))
    second.refresh_from_db()
    assert second.course_id == original
    call_command("import_resis_inventory", str(tmp_path), apply=True)
    second.refresh_from_db()
    assert second.course.code == "EECE 690"
    assert Meeting.objects.filter(section=second).count() == 2
    assert services.reserve_budget(first) == 9
    assert services.reserve_budget(second) == 0  # lab is full even though lecture has room
    assert set(services.budget_family(ready.term, ready.course_id)) == {
        first.course_id,
        second.course_id,
    }
    assert services.course_budget(ready.term, ready.course_id) == 3
    call_command("import_resis_inventory", str(tmp_path), apply=True)
    assert SeatHeadroom.objects.filter(section__term=ready.term).count() == 2
    assert Meeting.objects.filter(section__term=ready.term).count() == 3
    client.force_login(admin_user)
    response = client.post(
        reverse("workflow:course_budget") + f"?term={ready.term_id}",
        {"course": ready.course_id, "seats": "12"},
    )
    assert response.status_code == 302
    assert services.course_budget(ready.term, second.course_id) == 12
    call_command("import_resis_inventory", str(tmp_path), apply=True)
    assert services.course_budget(ready.term, ready.course_id) == 12
    path = tmp_path / "sharing_groups.csv"
    path.write_text(path.read_text().replace(",41,9", ",41,8"), encoding="utf-8")
    with pytest.raises(CommandError):
        call_command("import_resis_inventory", str(tmp_path), apply=True)
    assert services.course_budget(ready.term, ready.course_id) == 12


def test_distinct_meetings_in_same_room_are_not_one_pool(inventory_setup, admin_user):
    ready = inventory_setup
    sections = list(ready.term.sections.all())
    for i, section in enumerate(sections):
        SeatHeadroom.objects.create(
            section=section,
            term_name=ready.term.name,
            crn=section.crn,
            course_label=str(section),
            request_count=1,
            enrolled=44,
            public_capacity=40,
            room="A",
            room_capacity=60,
            seats_left=1,
            note="",
            source_digest="a" * 64,
            captured_on=date(2026, 10, 30),
            resources=[{"key": f"G{i}", "left": 1, "status": "confirmed", "room": "A"}],
        )
    CourseSeatBudget.objects.filter(term=ready.term).update(seats=2)
    second = Request.objects.create(
        term=ready.term,
        course=ready.course,
        student=Student.objects.create(
            pseudonym="S-inventory002", major="ECE", class_code="E3", class_level=3
        ),
        requested_section=sections[1],
        error_type="capacity",
        submitted_at=ready.submitted_at,
    )
    ReviewFacts.objects.create(
        request=second, eligibility_verified=True, eligible=True, evidence="Synthetic"
    )
    plan = services.generate(ready.term, admin_user)
    assert plan.items.exclude(section=None).count() == 2
    balances = services.seat_balances(ready.term)
    assert services.assignable_capacity(ready.term, sections, balances, 2) == 2
    source = sections[1].headroom
    source.resources = [{"key": "G0", "left": 1, "status": "confirmed", "room": "A"}]
    source.save()
    # Refresh source relation caches after editing the snapshot.
    sections = list(ready.term.sections.select_related("headroom"))
    balances = services.seat_balances(ready.term)
    assert services.assignable_capacity(ready.term, sections, balances, 2) == 1
    plan = services.generate(ready.term, admin_user)
    assert plan.items.exclude(section=None).count() == 1
    plan.items.update(section=sections[0], outcome="accepted")
    assert any("shared room" in e for values in services.revalidate(plan).values() for e in values)

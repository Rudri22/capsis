"""The offline comparator must obey the same shared-seat and timetable boundaries."""

import pytest

from core.models import Request, Student
from tests.test_physical_capacity import crosslisted
from workflow import manual_baseline

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("policy", manual_baseline.POLICIES)
@pytest.mark.parametrize("room_confirmed", [True, False])
def test_rule_never_overspends_crosslisted_room(term, policy, room_confirmed):
    first, second = crosslisted(term)
    if not room_confirmed:
        term.setup_rooms.update(status="uncertain")
    roster = {}
    for index in range(7):
        student = Student.objects.create(pseudonym=f"RULE-{index}", class_level=6, major="ECE")
        section = first if index % 2 else second
        roster[str(index)] = Request.objects.create(
            term=term, course=section.course, student=student, requested_section=section,
            error_type="capacity",
        )
    result = manual_baseline.build(term, roster, policy=policy)
    offered = sum(item["section_id"] is not None for item in result["allocations"].values())
    assert offered == (5 if room_confirmed else 0)
    assert not Student.current_sections.through.objects.exists()
    assert not term.requests.filter(granted_section__isnull=False).exists()


@pytest.mark.parametrize("policy", manual_baseline.POLICIES)
def test_rule_does_not_offer_same_student_two_overlapping_courses(term, policy):
    first, second = crosslisted(term, 8)
    student = Student.objects.create(pseudonym="RULE-MULTI", class_level=6, major="ECE")
    roster = {str(index): Request.objects.create(
        term=term, course=section.course, student=student, requested_section=section,
        error_type="capacity",
    ) for index, section in enumerate((first, second))}
    result = manual_baseline.build(term, roster, policy=policy)
    assert sum(item["section_id"] is not None for item in result["allocations"].values()) == 1
    assert not student.current_sections.exists()

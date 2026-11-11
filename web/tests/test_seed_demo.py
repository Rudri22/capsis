import re
from collections import Counter
from datetime import timedelta
from io import StringIO

import pytest
from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.test import Client
from django.urls import reverse

from accounts.roles import ADMIN, STAFF
from core.management.commands._demo_terms import TERMS
from core.models import Course, Request, Section, Student, Term

pytestmark = pytest.mark.django_db


def seed(*args):
    out = StringIO()
    call_command("seed_demo", *args, stdout=out)
    return out.getvalue()


def timetable(code):
    return {s[0]: (course, s) for course, *_, sections in TERMS[code]["courses"] for s in sections}


def test_seed_demo_copies_the_real_timetable():
    seed()
    term = Term.objects.get(code="202620", is_active=True)
    assert term.name == "Spring 2025-2026"

    # Every course and section of the real Spring 2025-2026 timetable, nothing else.
    real = timetable("202620")
    sections = Section.objects.filter(term=term).select_related("course")
    assert {s.crn for s in sections} == set(real)
    assert Course.objects.count() == len(TERMS["202620"]["courses"])
    for section in sections:
        course, (crn, number, days, start, end, room, cap, room_cap, _) = real[section.crn]
        assert section.course.code == course
        assert (section.days, section.start_minute, section.end_minute) == (days, start, end)
        assert section.room == room and section.capacity == (cap or section.capacity)
        assert section.capacity <= section.room_capacity
        assert re.fullmatch(r"Demo Instructor \d+|Staff", section.instructor)  # never a name

    sizes = Counter(s.course.code for s in sections)
    assert sizes["EECE 321L"] == 13 and sizes["EECE 230"] == 11 and sizes["EECE 210"] == 8
    assert sum(n <= 2 for n in sizes.values()) > len(sizes) / 2  # most electives run 1-2
    assert Course.objects.get(code="EECE 490").cross_listed_as == "EECE 690"
    assert Course.objects.filter(is_lab=True).count() >= 8

    students = Student.objects.all()
    assert students.count() == 200
    assert set(students.values_list("major", flat=True)) == {"CCE", "ECE", "CSE"}
    classes = Counter(students.values_list("class_code", flat=True))
    assert set(classes) == {"E1", "E2", "E3", "E4", "GR", "PhD"}
    assert 0 < classes["GR"] < 20
    for student in students.prefetch_related("current_sections"):
        assert re.fullmatch(r"S-[0-9a-f]{6}demo", student.pseudonym)
        schedule = list(student.current_sections.all())
        assert schedule
        assert not any(a.overlaps(b) for i, a in enumerate(schedule) for b in schedule[i + 1 :])


def test_request_mix_and_timestamps():
    seed()
    requests = Request.objects.select_related("requested_section", "student")
    assert requests.count() == 300
    mix = Counter(requests.values_list("error_type", flat=True))
    # 87% capacity; the rest splits like the department data (class > prereq > major).
    assert mix == {"capacity": 261, "class": 28, "prereq": 9, "major": 2}

    times = sorted(requests.values_list("submitted_at", flat=True))
    opened = times[0].astimezone()
    assert (opened.year, opened.month, opened.day, opened.hour) == (2025, 11, 13, 11)
    assert times[-1] - times[0] <= timedelta(days=7)
    assert sum(t - times[0] < timedelta(days=1) for t in times) > 150  # the opening-day rush
    assert requests.filter(requested_section=None).count() < 30  # students name a CRN
    petitions = Counter(requests.filter(has_petition=True).values_list("error_type", flat=True))
    assert petitions["prereq"] > petitions["class"] + petitions["major"]
    senders = Counter(requests.values_list("student_id", flat=True))
    assert sum(n == 1 for n in senders.values()) > len(senders) / 2  # most send one request
    for r in requests:
        assert r.status == Request.Status.PENDING
        assert r.requested_section is None or r.requested_section.course_id == r.course_id
        assert not r.student.current_sections.filter(course_id=r.course_id).exists()


def test_demo_users_get_roles_and_the_printed_password():
    out = seed("--requests", "30")
    password = re.search(r"password: (\S+)", out)[1]
    staff, admin = User.objects.get(username="staff1"), User.objects.get(username="admin1")
    assert list(staff.groups.values_list("name", flat=True)) == [STAFF]
    assert list(admin.groups.values_list("name", flat=True)) == [ADMIN]
    assert staff.check_password(password) and admin.check_password(password)

    client = Client()
    assert client.login(username="staff1", password=password)
    queue = client.get(reverse("review:queue"))
    assert queue.status_code == 200
    assert Request.objects.first().student.pseudonym in queue.content.decode()
    overview = client.get(reverse("core:home"), {"term": Term.objects.get(code="202620").pk})
    assert overview.context["term"].code == "202620"
    assert overview.context["total"] == overview.context["pending"] == 30


def test_repeat_run_needs_reset_and_reset_replaces_data():
    seed("--requests", "40")
    first = list(Request.objects.values_list("student__pseudonym", "course__code"))
    with pytest.raises(CommandError, match="--reset"):
        seed("--requests", "40")
    assert Request.objects.count() == 40

    seed("--reset", "--requests", "40")
    assert Request.objects.count() == 40
    assert Student.objects.count() == 200
    assert Section.objects.count() == len(timetable("202620"))
    # The same seed reproduces the same demo, so teammates see identical data.
    assert list(Request.objects.values_list("student__pseudonym", "course__code")) == first


def test_fall_term_uses_its_own_timetable():
    out = seed("--term", "202710")
    assert "Fall 2026-2027 (202710)" in out
    term = Term.objects.get(code="202710", is_active=True)
    sections = Section.objects.filter(term=term)
    assert {s.crn for s in sections} == set(timetable("202710"))
    sizes = Counter(sections.values_list("course__code", flat=True))
    assert sizes["EECE 210"] == 14 and sizes["EECE 435L"] == 5 and sizes["EECE 310L"] == 9
    assert "EECE 321L" not in sizes  # a Spring lab

    requests = Request.objects.filter(term=term)
    first = requests.order_by("submitted_at").first().submitted_at.astimezone()
    assert (first.year, first.month, first.day, first.hour) == (2026, 4, 29, 8)
    top = Counter(requests.values_list("course__code", flat=True)).most_common(6)
    assert {"EECE 455", "EECE 435L", "EECE 490"} & {code for code, _ in top}
    # Students have moved up a year by Fall.
    assert Student.objects.filter(class_code="E1").count() < 10


@pytest.mark.parametrize("code", ["202520", "202610"])
def test_every_real_term_can_be_seeded(code):
    seed("--term", code, "--requests", "100")
    assert Section.objects.filter(term__code=code).count() == len(timetable(code))
    assert Request.objects.filter(term__code=code).count() == 100


def test_rejects_bad_arguments():
    for code in ("2026", "202630", "202810"):  # not one of the four real semesters
        with pytest.raises(CommandError, match="real terms"):
            seed("--term", code)
    with pytest.raises(CommandError, match="--requests"):
        seed("--requests", "0")
    assert not Term.objects.exists()


def test_existing_user_credentials_and_roles_are_never_overwritten():
    from django.contrib.auth.models import Group

    existing = User.objects.create_user("staff1", password="keep-this-existing-password")
    original_group = Group.objects.create(name="Existing custom role")
    existing.groups.add(original_group)
    before_hash = existing.password
    out = seed("--requests", "30")
    existing.refresh_from_db()
    assert existing.password == before_hash
    assert not existing.is_staff
    assert list(existing.groups.values_list("name", flat=True)) == [original_group.name]
    assert "Created demo users admin1 (Admin)" in out
    assert "staff1 (Staff), password:" not in out

    admin = User.objects.get(username="admin1")
    admin_hash = admin.password
    out = seed("--reset", "--requests", "30")
    existing.refresh_from_db()
    admin.refresh_from_db()
    assert existing.password == before_hash and admin.password == admin_hash
    assert "password:" not in out

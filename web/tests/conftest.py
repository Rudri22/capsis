from datetime import UTC, datetime

import pytest
from django.contrib.auth.models import Group, User

from accounts.roles import ADMIN, STAFF
from core.models import Course, Request, Section, Student, Term


@pytest.fixture
def term(db):
    return Term.objects.create(
        code="202620", name="Spring 2025-2026", term_type="spring", is_active=True
    )


@pytest.fixture
def course(db):
    return Course.objects.create(code="EECE 490", title="Machine Learning", level=400)


@pytest.fixture
def sections(term, course):
    common = {"term": term, "course": course, "capacity": 35}
    return [
        Section.objects.create(
            crn="21301", number="1", days="MWF",
            start_minute=9 * 60, end_minute=9 * 60 + 50, room_capacity=40, **common,
        ),
        Section.objects.create(
            crn="21302", number="2", days="TR",
            start_minute=11 * 60, end_minute=12 * 60 + 15, room_capacity=35, **common,
        ),
    ]


@pytest.fixture
def student(db):
    return Student.objects.create(
        pseudonym="S-0000demo", major="CCE", class_code="E3", class_level=3
    )


@pytest.fixture
def a_request(term, course, sections, student):
    return Request.objects.create(
        term=term,
        student=student,
        course=course,
        requested_section=sections[0],
        error_type="capacity",
        submitted_at=datetime(2025, 11, 20, tzinfo=UTC),
    )


def _user(name, role):
    user = User.objects.create_user(name, password="pass-1234-word")
    user.groups.add(Group.objects.get(name=role))
    return user


@pytest.fixture
def staff_user(db):
    return _user("staff1", STAFF)


@pytest.fixture
def admin_user(db):
    return _user("admin1", ADMIN)

import csv
import io
from datetime import time
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import Client
from django.urls import reverse
from openpyxl import Workbook

from core.imports import HEADERS, course_code, minutes, read_file, save_import, validate
from core.models import Course, Request, Section, Student
from core.upload_views import PREVIEW_KEY

pytestmark = pytest.mark.django_db
URL = reverse("core:upload")
SECTION = [
    "202620",
    " eece\u00a0430 ",
    "29901",
    "1",
    "m w f",
    "930",
    "10:20 AM",
    "30",
    "35",
    "Demo Instructor",
]
REQUEST = [
    "S-1234demo",
    "cce",
    "jr",
    "eece430",
    "29901",
    "Capacity",
    "yes",
    "2026-10-22T09:00:00+03:00",
]


def file(kind, rows, extension="csv"):
    if extension == "xlsx":
        book = Workbook()
        book.active.append(HEADERS[kind])
        for row in rows:
            book.active.append(row)
        output = io.BytesIO()
        book.save(output)
        book.close()
        data = output.getvalue()
    else:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(HEADERS[kind])
        writer.writerows(rows)
        data = output.getvalue().encode("utf-8-sig")
    return SimpleUploadedFile(f"demo.{extension}", data)


def preview(client, term, kind="sections", rows=None, extension="csv"):
    return client.post(
        URL, {"term": term.pk, "kind": kind, "file": file(kind, rows or [SECTION], extension)}
    )


def confirm(client):
    return client.post(URL, {"action": "confirm", "token": client.session[PREVIEW_KEY]["token"]})


@pytest.mark.parametrize("extension", ["csv", "xlsx"])
def test_sections_requests_preview_then_commit(client, admin_user, term, extension):
    client.force_login(admin_user)
    response = preview(client, term, extension=extension)
    assert response.status_code == 200
    assert response.context["can_save"]
    assert b"Nothing has been saved yet" in response.content
    assert not Section.objects.exists()
    assert not Course.objects.exists()
    assert confirm(client).status_code == 302
    section = Section.objects.get()
    assert section.course.code == "EECE 430"
    assert section.course.level == 400
    assert (section.days, section.start_minute, section.end_minute) == ("MWF", 570, 620)
    assert preview(client, term, "requests", [REQUEST], extension).context["can_save"]
    assert not Student.objects.exists()
    assert confirm(client).status_code == 302
    saved = Request.objects.get()
    # JR is the second engineering year, the same mapping as the student form (SO = E1).
    assert saved.student.class_code == "E2" and saved.student.class_level == 2
    assert saved.student.major == "CCE"
    assert saved.requested_section == section and saved.has_petition
    assert saved.status == "pending"


@pytest.mark.parametrize("kind", ["sections", "requests"])
@pytest.mark.parametrize("extension", ["csv", "xlsx"])
def test_downloaded_templates_import(client, admin_user, term, kind, extension):
    client.force_login(admin_user)
    if kind == "requests":
        save_import(read_file(file("sections", [SECTION]), "sections"), "sections", term)
    url = reverse("core:upload_template", args=[kind, extension])
    response = client.get(url, {"term": term.pk})
    assert response.status_code == 200
    source = SimpleUploadedFile(f"template.{extension}", response.content)
    response = client.post(URL, {"term": term.pk, "kind": kind, "file": source})
    assert response.context["can_save"]
    assert confirm(client).status_code == 302


def test_every_bad_row_is_reported_and_nothing_saved(client, admin_user, term):
    client.force_login(admin_user)
    bad = SECTION.copy()
    bad[5:9] = ["oops", "08:00", "-3", "many"]
    other = SECTION.copy()
    other[0:3] = ["wrong", "unknown", "29902"]
    response = preview(client, term, rows=[SECTION, bad, other])
    rows = response.context["rows"]
    assert len(rows) == 3 and rows[1]["errors"] and rows[2]["errors"]
    assert not response.context["can_save"]
    assert PREVIEW_KEY not in client.session
    assert not Section.objects.exists()
    assert client.post(URL, {"action": "confirm", "token": "fake"}).status_code == 400


def test_confirm_revalidates_stale_preview_and_rolls_back(client, admin_user, term):
    client.force_login(admin_user)
    preview(client, term)
    save_import(read_file(file("sections", [SECTION]), "sections"), "sections", term)
    response = confirm(client)
    assert response.status_code == 400
    assert b"Already exists" in response.content
    assert Section.objects.count() == 1


def test_integrity_error_rolls_back_entire_import(client, admin_user, term):
    client.force_login(admin_user)
    second = SECTION.copy()
    second[2] = "29902"
    preview(client, term, rows=[SECTION, second])
    original = Section.objects.create
    calls = 0

    def create(**kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise IntegrityError("concurrent insert")
        return original(**kwargs)

    with patch("core.imports.Section.objects.create", side_effect=create):
        assert confirm(client).status_code == 400
    assert not Section.objects.exists() and not Course.objects.exists()


def test_preview_is_session_bound_expiring_and_single_use(client, admin_user, term):
    client.force_login(admin_user)
    preview(client, term)
    token = client.session[PREVIEW_KEY]["token"]
    other = Client()
    other.force_login(admin_user)
    assert other.post(URL, {"action": "confirm", "token": token}).status_code == 400
    assert client.post(URL, {"action": "confirm", "token": "wrong"}).status_code == 400
    with patch(
        "core.upload_views.time.time", return_value=client.session[PREVIEW_KEY]["created"] + 901
    ):
        assert confirm(client).status_code == 400
    assert not Section.objects.exists()
    assert confirm(client).status_code == 302
    assert client.post(URL, {"action": "confirm", "token": token}).status_code == 400


def test_staff_anonymous_and_csrf_cannot_upload(client, staff_user, admin_user, term):
    assert client.get(URL).status_code == 302
    client.force_login(staff_user)
    assert client.get(URL).status_code == 403
    assert preview(client, term).status_code == 403
    assert client.get(reverse("core:upload_template", args=["sections", "csv"])).status_code == 403
    secure = Client(enforce_csrf_checks=True)
    secure.force_login(admin_user)
    assert preview(secure, term).status_code == 403
    assert not Section.objects.exists()


@pytest.mark.parametrize(
    "field,value",
    [(0, "202312345"), (1, ""), (2, "E9"), (4, "wrong"), (5, "unknown"), (6, "maybe"), (7, "bad")],
)
def test_request_field_errors(term, field, value):
    save_import(read_file(file("sections", [SECTION]), "sections"), "sections", term)
    bad = REQUEST.copy()
    bad[field] = value
    rows = validate(read_file(file("requests", [bad]), "requests"), "requests", term)
    assert rows[0]["errors"]
    assert not Request.objects.exists()


def test_repeat_requests_keep_latest_and_existing_decisions_survive(term):
    save_import(read_file(file("sections", [SECTION]), "sections"), "sections", term)
    earlier = REQUEST.copy()
    earlier[-1] = "2026-10-21T09:00:00+03:00"
    source = read_file(file("requests", [earlier, REQUEST, earlier]), "requests")
    rows, count = save_import(source, "requests", term)
    assert count == 1
    assert [r["include"] for r in rows] == [False, True, False]
    saved = Request.objects.get()
    saved.status = "approved"
    saved.save()
    assert save_import(source, "requests", term)[1] == 0
    saved.refresh_from_db()
    assert saved.status == "approved"


def test_conflicting_student_profile_rejected(term):
    save_import(read_file(file("sections", [SECTION]), "sections"), "sections", term)
    Student.objects.create(pseudonym=REQUEST[0], major="ME", class_code="E1", class_level=1)
    rows, count = save_import(read_file(file("requests", [REQUEST]), "requests"), "requests", term)
    assert count == 0 and rows[0]["errors"]


@pytest.mark.parametrize(
    "value,expected",
    [("9:30", 570), ("930", 570), ("1400", 840), ("2:15 PM", 855), ("TBA", None), ("", None)],
)
def test_time_formats(value, expected):
    assert minutes(value) == expected


def test_excel_time_and_unknown_capacities(term):
    row = SECTION.copy()
    row[5:9] = [time(9, 30), time(10, 20), "TBA", ""]
    rows, count = save_import(
        read_file(file("sections", [row], "xlsx"), "sections"), "sections", term
    )
    assert count == 1 and not rows[0]["errors"]
    assert Section.objects.get().capacity is None
    assert Section.objects.get().room_capacity is None


def test_cross_listed_codes():
    assert course_code("eece 412/612") == ("EECE 412", "EECE 612")
    assert course_code("EECE798K / MECH798M") == ("EECE 798K", "MECH 798M")


@pytest.mark.parametrize(
    "upload",
    [
        SimpleUploadedFile("empty.csv", b""),
        SimpleUploadedFile("bad.csv", b"name,student_id\nDemo,123\n"),
        SimpleUploadedFile("bad.xlsx", b"not a zip"),
        SimpleUploadedFile("old.xls", b"old format"),
        SimpleUploadedFile("big.csv", b"x" * (2 * 1024 * 1024 + 1)),
    ],
)
def test_bad_files_are_form_errors(upload):
    with pytest.raises(ValidationError):
        read_file(upload, "sections")


def test_row_limit_and_formulas(term):
    with pytest.raises(ValidationError, match="1,000"):
        read_file(file("sections", [SECTION] * 1001), "sections")
    row = SECTION.copy()
    row[9] = '=HYPERLINK("https://example.com")'
    rows = validate(read_file(file("sections", [row], "xlsx"), "sections"), "sections", term)
    assert any("Formulas" in message for message in rows[0]["errors"])

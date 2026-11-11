"""Department exports are joined on term+student ID+CRN, never across semesters."""

import csv
import io
import uuid
from datetime import timedelta
from zipfile import ZipFile

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from core.models import Course
from workflow import department_schedules as schedules
from workflow.google_client import digest
from workflow.google_forms import load_copy
from workflow.google_intake import parse_copy
from workflow.google_intake_models import GoogleIntakeConnection, GoogleIntakeResponse
from workflow.intake_defaults import default_schema
from workflow.models import Semester
from workflow.resis_models import ResisSnapshot
from workflow.schedule_models import DepartmentSchedule
from workflow.schedule_training import HEADERS, training_rows
from workflow.services import known_time, overlaps
from workflow.setup_forms import StudentRequestForm
from workflow.setup_models import SemesterSetup

from .test_semester_setup import prepare

pytestmark = pytest.mark.django_db


def test_numeric_course_codes_tolerate_excel_losing_leading_zeros():
    assert schedules.course_identity("EXCH 062") == schedules.course_identity("EXCH 62")
    assert schedules.course_identity("EXPR 0000") == schedules.course_identity("EXPR 0")
    assert schedules.course_identity("EECE 210A") != schedules.course_identity("EECE 210B")
    assert schedules.course_identity("MATH 201") != schedules.course_identity("EECE 201")


@pytest.fixture
def department(term):
    Semester.objects.create(term=term, forms_open=False)
    SemesterSetup.objects.create(
        term=term,
        published=True,
        intake_provider="google_app",
        request_types=["capacity"],
        form_schema=default_schema(),
    )
    prepare(term)
    courses = [
        {
            "crn": "12345",
            "course": "EECE 310",
            "title": "Course",
            "number": "1",
            "meetings": [{"days": "MWF", "start": 540, "end": 590, "room": "A 101"}],
        },
        {
            "crn": "99999",
            "course": "MATH 201",
            "title": "Calculus",
            "number": "2",
            "meetings": [
                {"days": "MWF", "start": 540, "end": 590, "room": "M 1"},
                {"days": "T", "start": 600, "end": 650, "room": "M 2"},
            ],
        },
    ]
    ResisSnapshot.objects.create(
        term=term,
        source_updated_at=timezone.now(),
        digest=digest(courses),
        courses=courses,
        applied=True,
    )
    return term


def source(term, rows):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        ["TERM_CODE", "ID", "CRN", "MAJR_CODE1", "CLAS_CODE", "REGISTRATION_STATUS_CODE"]
    )
    for sid, crn, status in rows:
        writer.writerow([term.code, sid, crn, "ECMP", "JR", status])
    return out.getvalue().encode()


def report(term):
    return schedules.preview(
        source(
            term,
            [
                ("202500001", "99999", "RW"),
                ("202500001", "99999", "RE"),
                ("202500001", "12345", "WW"),
            ],
        ),
        "department.csv",
        term,
    )


@pytest.mark.parametrize("row", ["202620,202500001", "202620,202500001,12345,extra"])
def test_registration_csv_rejects_missing_or_extra_cells(row):
    with pytest.raises(ValidationError, match="every column"):
        schedules.read_rows(f"TERM_CODE,ID,CRN\n{row}\n".encode(), "bad.csv")
    # An explicitly blank CRN is a deliberate no-registration row, not a missing cell.
    assert len(schedules.read_rows(b"TERM_CODE,ID,CRN\n202620,202500001,\n", "empty.csv")) == 1


def test_malformed_excel_metadata_is_a_validation_error():
    out = io.BytesIO()
    with ZipFile(out, "w") as archive:
        archive.writestr("not-a-workbook.txt", "No Excel metadata")
    with pytest.raises(ValidationError, match="Could not read"):
        schedules.read_rows(out.getvalue(), "broken.xlsx")


def test_replaying_replaced_import_does_not_claim_old_schedules_are_current(department, admin_user):
    original = report(department)
    schedules.apply(original, department, admin_user, timezone.now())
    newer = schedules.preview(
        source(department, [("202500001", "12345", "RE")]), "new.csv", department
    )
    schedules.apply(newer, department, admin_user, timezone.now())
    with pytest.raises(ValidationError, match="earlier import has been replaced"):
        schedules.apply(original, department, admin_user, timezone.now())
    assert DepartmentSchedule.objects.get().crns == ["12345"]


def test_deduplicate_and_exclude_withdrawals_and_resolve_non_eece_meetings(department, admin_user):
    preview = report(department)
    assert preview["issue_count"] == 0
    assert (preview["duplicates"], preview["excluded"], preview["registrations"]) == (1, 1, 1)
    assert "202500001" not in str(preview["records"])
    batch, created = schedules.apply(preview, department, admin_user, timezone.now())
    assert created and not schedules.apply(preview, department, admin_user, timezone.now())[1]
    row = batch.schedules.get()
    sections = schedules.resolved_sections(row)
    assert sections[0].course.code == "MATH 201" and len(sections[0].meetings.all()) == 2
    assert overlaps(department.sections.get(), sections[0])
    assert not Course.objects.filter(code="MATH 201").exists()


def test_semester_mismatch_and_unknown_crns_block_import(department, admin_user):
    raw = source(department, [("202500001", "44444", "RW")])
    preview = schedules.preview(
        raw.replace(department.code.encode(), b"209910"), "x.csv", department
    )
    assert any("semester" in issue.lower() for issue in preview["issues"])
    assert preview["issue_count"] == 1
    same_term = schedules.preview(raw, "x.csv", department)
    assert any("44444" in issue for issue in same_term["issues"])
    with pytest.raises(ValidationError):
        schedules.apply(preview, department, admin_user, timezone.now())
    assert not DepartmentSchedule.objects.exists()


def test_no_fixed_meetings_need_confirmation_and_stale_resis_blocks_import(
    department, admin_user, client
):
    preview = report(department)
    old = department.resis_snapshots.first()
    courses = [{**r, "meetings": []} for r in old.courses]
    ResisSnapshot.objects.create(
        term=department,
        source_updated_at=timezone.now(),
        digest=digest(courses),
        courses=courses,
        applied=True,
    )
    with pytest.raises(ValidationError):
        schedules.apply(preview, department, admin_user, timezone.now())
    review = schedules.preview(
        source(department, [("202500001", "99999", "RE")]), "x.csv", department
    )
    assert review["issue_count"] == 0
    assert review["timing_reviews"] == [{"crn": "99999", "course": "MATH 201", "section": "2"}]
    with pytest.raises(ValidationError, match="no fixed meeting time"):
        schedules.apply(review, department, admin_user, timezone.now())
    with pytest.raises(ValidationError):
        schedules.apply(review, department, admin_user, timezone.now(), ["12345", "99999"])
    batch, _ = schedules.apply(review, department, admin_user, timezone.now(), ["99999"])
    section = schedules.resolved_sections(batch.schedules.get())[0]
    assert known_time(section)
    assert not overlaps(department.sections.get(), section)
    from workflow.views import schedule_rows

    assert schedule_rows([section])[0]["time"] == "No fixed meeting time"
    client.force_login(admin_user)
    registration = client.get(
        reverse("workflow:department_schedule_export", args=[department.pk])
    ).json()[0]["registrations"][0]
    assert registration["no_fixed_time"] and registration["meetings"] == []
    assert registration["course"] == "MATH 201"
    response = client.post(
        reverse("workflow:department_schedules", args=[department.pk]),
        {"action": "lookup", "student_id": "202500001"},
    )
    assert b"No fixed meeting time" in response.content


def test_malformed_scheduled_meetings_still_block_import(department, admin_user):
    snapshot = department.resis_snapshots.first()
    snapshot.courses[1]["meetings"][0]["end"] = 500
    snapshot.save()
    review = report(department)
    assert review["issue_count"] and not review["timing_reviews"]
    with pytest.raises(ValidationError):
        schedules.apply(review, department, admin_user, timezone.now(), ["99999"])


def test_cannot_import_while_requests_open(department, admin_user):
    department.workflow.forms_open = True
    department.workflow.save()
    with pytest.raises(ValidationError, match="Close requests"):
        schedules.apply(report(department), department, admin_user, timezone.now())


def test_form_omits_schedule_and_google_copy_joins_department_id_without_an_account(
    department, admin_user
):
    form = StudentRequestForm(term=department, setup=department.setup)
    assert not schedules.SCHEDULE_FIELDS.intersection(form.fields)
    schedules.apply(report(department), department, admin_user, timezone.now())
    connection = GoogleIntakeConnection.objects.create(
        term=department, opened_at=timezone.now() - timedelta(hours=1)
    )
    answers = {
        "student_id": "202500001",
        "major": "CCE",
        "year_level": "JR",
        "course": str(department.sections.get().course_id),
        "requested_section": str(department.sections.get().pk),
        "request_purpose": "capacity",
        "error_type": "capacity",
        "repeat_status": "first_time",
        "required_this_term": "yes",
        "graduation_term": "this_term",
        "confirmation": "yes",
    }
    payload = {"answers": answers}
    copy = GoogleIntakeResponse.objects.create(
        connection=connection,
        response_id=str(uuid.uuid4()),
        digest=digest(payload),
        payload=payload,
        submitted_at=timezone.now(),
        respondent_email="student@mail.aub.edu",
        email_verified=True,
        definition={"schema": department.setup.form_schema, "request_types": ["capacity"]},
    )
    assert load_copy(
        copy,
        response_model=GoogleIntakeResponse,
        answer_parser=parse_copy,
        identity_resolver=schedules.identity_for,
    )
    copy.refresh_from_db()
    assert copy.request.submission.user is None
    assert DepartmentSchedule.objects.get().student_id == copy.request.student_id
    assert schedules.student_sections(copy.request.student, department)[0].course.code == "MATH 201"
    from workflow.services import _generate_locked, revalidate

    plan = _generate_locked(department, admin_user)
    item = plan.items.get()
    assert item.section_id is None  # A MATH clash blocks an EECE placement.
    item.section = department.sections.get()
    item.outcome = "accepted"
    item.save()
    assert any("MATH 201" in error for error in revalidate(plan)[item.pk])


def test_upload_and_export_are_staff_only_and_export_uses_pseudonyms(
    department, admin_user, staff_user, client
):
    url = reverse("workflow:department_schedules", args=[department.pk])
    assert client.get(url).status_code == 302
    client.force_login(staff_user)
    assert client.get(url).status_code == 403
    client.force_login(admin_user)
    schedules.apply(report(department), department, admin_user, timezone.now())
    response = client.get(reverse("workflow:department_schedule_export", args=[department.pk]))
    assert response.status_code == 200 and b"202500001" not in response.content
    assert response.json()[0]["registrations"][0]["crn"] == "99999"
    response = client.post(url, {"action": "lookup", "student_id": "202500001"})
    assert response.status_code == 200 and b"MATH 201" in response.content
    assert "09:00–09:50" in response.content.decode()


def test_training_export_matches_registrar_schema_and_preserves_all_meeting_groups(
    department, admin_user, client
):
    from openpyxl import load_workbook

    raw = source(department, [("202500001", "99999", "RE"), ("202500001", "99999", "RE")])
    preview = schedules.preview(raw, "input.csv", department)
    schedules.apply(preview, department, admin_user, timezone.now())
    url = reverse("workflow:department_schedule_training", args=[department.pk])
    assert client.post(url).status_code == 302
    client.force_login(admin_user)
    response = client.post(url, {"file": SimpleUploadedFile("input.csv", raw)})
    assert response.status_code == 200 and "no-store" in response["Cache-Control"]
    book = load_workbook(io.BytesIO(response.content), read_only=True, data_only=True)
    assert book.sheetnames == ["Sheet1_Query"]
    rows = list(book.active.values)
    assert len(rows) == 2 and list(rows[0]) == HEADERS and len(HEADERS) == 53
    row = dict(zip(HEADERS, rows[1], strict=True))
    assert row["ID"] == "202500001" and row["CLASS"] == "JR" and row["MAJOR"] == "ECMP"
    assert row["TERM_CODE_KEY"] == department.code and row["CRN_KEY"] == "99999"
    assert row["SUBJ_CODE"] == "MATH" and row["CRSE_NUMBER"] == "201"
    assert row["DEPT_CODE"] is None  # Not supplied; never infer department from subject.
    assert (row["BEGIN_TIME1"], row["END_TIME1"]) == (900, 950)
    assert [row[f"{day}_IND1"] for day in ("MONDAY", "WEDNESDAY", "FRIDAY")] == ["M", "W", "F"]
    assert (row["BEGIN_TIME2"], row["END_TIME2"], row["TUESDAY_IND2"]) == (1000, 1050, "T")
    assert all(row[f"BEGIN_TIME{k}"] is None for k in range(3, 6))
    # The exported format can be accepted again without header remapping by the department.
    assert schedules.preview(response.content, "roundtrip.xlsx", department)["issue_count"] == 0
    assert "202500001" not in str(DepartmentSchedule.objects.get().profile)
    book.close()
    selected = DepartmentSchedule.objects.get()
    page = client.get(
        reverse("workflow:department_schedules", args=[department.pk]), {"schedule": selected.pk}
    )
    assert b"department-timetable-data" in page.content and b"MATH 201" in page.content


def test_training_export_rejects_changed_sources_and_more_than_five_meetings(
    department, admin_user
):
    raw = source(department, [("202500001", "99999", "RE")])
    with pytest.raises(ValidationError, match="Import this file"):
        training_rows(raw, "x.csv", department)
    snapshot = department.resis_snapshots.first()
    snapshot.courses[1]["meetings"] *= 3
    snapshot.save()
    schedules.apply(
        schedules.preview(raw, "x.csv", department), department, admin_user, timezone.now()
    )
    with pytest.raises(ValidationError, match="more than five"):
        training_rows(raw, "x.csv", department)


def test_training_export_preserves_confirmed_untimed_courses(department, admin_user):
    snapshot = department.resis_snapshots.first()
    snapshot.courses[1]["meetings"] = []
    snapshot.save()
    raw = source(department, [("202500001", "99999", "RE")])
    schedules.apply(
        schedules.preview(raw, "x.csv", department),
        department,
        admin_user,
        timezone.now(),
        ["99999"],
    )
    row = training_rows(raw, "x.csv", department)[0]
    assert row[4] == "99999" and all(value is None for value in row[8:])

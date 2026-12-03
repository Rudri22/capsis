"""Completed review exports include actual choices and literal department notes."""

import io

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from core.models import Course, Request, Student
from core.reporting_models import ExportLog
from workflow import demo_tree
from workflow.setup_models import StudentSubmission

pytestmark = pytest.mark.django_db


@pytest.fixture
def export_case(a_request, sections, monkeypatch, client, admin_user):
    a_request.requested_section = None
    a_request.save()
    StudentSubmission.objects.create(request=a_request, answers=[{
        "id": "preferred_sections", "value": [section.pk for section in sections],
    }])
    other = Request.objects.create(
        term=a_request.term, course=a_request.course,
        student=Student.objects.create(pseudonym="Z-export", major="ECE", class_level=4),
        requested_section=sections[0], error_type="capacity",
    )
    records = {
        a_request.pk: {"agreed": True, "section_id": sections[1].pk, "reason": "=2+2"},
        other.pk: {"agreed": False, "reason": "No verified place available"},
    }
    monkeypatch.setattr(demo_tree, "results", lambda term: {
        str(a_request.pk): "requested section", str(other.pk): "requested section",
    })
    monkeypatch.setattr(demo_tree, "review_records", lambda term: records)
    client.force_login(admin_user)
    return a_request, other, records


def test_completed_export_preserves_preferences_actual_choice_and_department_note(
    client, export_case, sections,
):
    row, other, _ = export_case
    response = client.get(reverse("workflow:review_decisions_export"), {
        "term": row.term_id, "course": row.course.code, "q": "hide all rows", "page": "99",
    })
    assert response.status_code == 200
    assert "EECE-490-Department-decisions.xlsx" in response["Content-Disposition"]
    book = load_workbook(io.BytesIO(response.content))
    sheet = book.active
    assert sheet.max_row == 3
    first, rejected = list(sheet.iter_rows(min_row=2))
    assert first[0].value == row.student.pseudonym
    assert first[4].value == "Section 1\nSection 2"
    assert first[5].value == f"{sections[0].crn}\n{sections[1].crn}"
    assert first[6].value == "Accepted"
    assert first[7].value == "Section 2"
    assert first[8].value == sections[1].crn
    assert first[9].value == "=2+2" and first[9].data_type == "s"
    assert rejected[6].value == "Rejected"
    assert rejected[7].value is rejected[8].value is None
    assert rejected[9].value == "No verified place available"
    assert sheet.freeze_panes == "E2" and sheet.auto_filter.ref == "A1:K3"
    assert sheet["J1"].fill.fgColor.rgb.endswith("820037")
    assert ExportLog.objects.get().row_count == 2
    row.refresh_from_db()
    other.refresh_from_db()
    assert row.granted_section_id is other.granted_section_id is None


def test_partial_review_cannot_be_exported(client, export_case):
    row, other, records = export_case
    records.pop(other.pk)
    response = client.get(reverse("workflow:review_decisions_export"), {"term": row.term_id})
    assert response.status_code == 409
    assert not ExportLog.objects.exists()


def test_all_course_export_requires_every_course_and_rejects_other_semester(client, export_case):
    row, _, _ = export_case
    Request.objects.create(term=row.term, course=Course.objects.create(code="EECE 330", level=300),
                           student=row.student, error_type="capacity")
    route = reverse("workflow:review_decisions_export")
    assert client.get(route, {"term": row.term_id}).status_code == 409
    assert client.get(route, {"term": row.term_id, "course": row.course.code}).status_code == 200
    assert client.get(route, {"term": row.term_id, "course": "NONEXISTENT"}).status_code == 409


def test_agreed_request_without_a_real_given_section_is_not_complete(client, export_case):
    row, _, records = export_case
    records[row.pk]["section_id"] = 999999
    assert client.get(reverse("workflow:review_decisions_export"), {
        "term": row.term_id,
    }).status_code == 409


def test_completed_button_updates_in_table_fragment(client, export_case):
    row, other, records = export_case
    route = reverse("workflow:requests")
    params = {"term": row.term_id, "course": row.course.code}
    complete = client.get(route, params, HTTP_HX_TARGET="capacity-results")
    assert b"Download course decisions" in complete.content
    records.pop(other.pk)
    pending = client.get(route, params, HTTP_HX_TARGET="capacity-results")
    assert b"Download course decisions" not in pending.content

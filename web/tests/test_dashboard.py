import csv
import io
from datetime import datetime
from unittest.mock import patch

import pytest
from django.contrib import admin
from django.urls import reverse
from openpyxl import load_workbook

from core.models import Decision, Request, Term
from core.reporting import EXPORT_COLUMNS
from core.reporting_models import ExportLog

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("user_fixture", ["staff_user", "admin_user"])
def test_semester_selection_precedes_dashboard(client, request, user_fixture, a_request):
    user = request.getfixturevalue(user_fixture)
    a_request.term.is_active = True
    a_request.term.save(update_fields=["is_active"])
    client.force_login(user)
    response = client.get(reverse("core:home"))
    html = response.content.decode()
    assert response.status_code == 200
    assert "Select a Semester" in html and "American University of Beirut" in html
    assert 'name="term" required' in html and 'value="" selected disabled' in html
    assert "Main navigation" not in html
    assert "Generate suggestions" not in html and 'id="chart-course"' not in html
    assert "total" not in response.context
    chosen = client.get(reverse("core:overview"), {"term": a_request.term_id})
    assert chosen.context["total"] == 1
    assert b"Change semester" in chosen.content


def test_semester_selection_without_available_terms(client, staff_user):
    client.force_login(staff_user)
    html = client.get(reverse("core:home")).content.decode()
    assert "No semesters are available yet." in html
    assert 'id="semester"' not in html
    assert "<span>Continue</span>" not in html
    assert "No requests yet" not in html


def test_dashboard_term_filter_and_aggregate_charts(client, staff_user, a_request):
    other = Term.objects.create(code="209910", name="Other synthetic term", term_type="fall")
    Request.objects.create(
        term=other,
        course=a_request.course,
        student=a_request.student,
        error_type="prereq",
        submitted_at=a_request.submitted_at,
    )
    a_request.submitted_at = datetime.fromisoformat("2026-10-22T22:30:00+00:00")
    a_request.save(update_fields=["submitted_at"])
    client.force_login(staff_user)
    response = client.get(reverse("core:overview"), {"term": a_request.term_id})
    assert response.status_code == 200
    assert response.context["total"] == response.context["pending"] == 1
    charts = response.context["chart_data"]
    assert charts["courses"] == {"labels": ["EECE 490"], "values": [1]}
    assert charts["errors"] == {"labels": ["Capacity"], "values": [1]}
    assert charts["status"]["labels"] == ["2026-10-23"]  # Beirut submission day
    assert charts["status"]["series"][0]["values"] == [1]
    html = response.content.decode()
    assert all(f'id="chart-{kind}"' in html for kind in ("course", "error", "status"))
    assert a_request.student.pseudonym not in html
    assert f"term={a_request.term_id}&amp;format=csv" in html
    filtered = client.get(reverse("core:home"), {"term": other.pk})
    assert filtered.context["chart_data"]["errors"]["labels"] == ["Pre-requisite / test score"]
    assert filtered.context["total"] == 1


def test_empty_dashboard_and_empty_exports(client, admin_user, term):
    client.force_login(admin_user)
    response = client.get(reverse("core:home"), {"term": term.pk})
    assert response.context["total"] == 0
    assert b"No requests yet" in response.content
    assert response.context["chart_data"]["courses"]["values"] == []
    export = client.get(reverse("core:export"), {"term": term.pk})
    assert list(csv.reader(io.StringIO(export.content.decode()))) == [list(EXPORT_COLUMNS)]
    assert ExportLog.objects.get().row_count == 0


@pytest.fixture
def decided(a_request, sections, staff_user):
    a_request.status = "revised"
    a_request.granted_section = sections[1]
    a_request.save(update_fields=["status", "granted_section"])
    Decision.objects.create(
        request=a_request,
        actor=staff_user,
        action="revise",
        section=sections[1],
        previous_status="suggested",
        new_status="revised",
        reason="Synthetic revision",
    )
    return a_request


@pytest.mark.parametrize("user_fixture", ["staff_user", "admin_user"])
@pytest.mark.parametrize("kind", ["csv", "xlsx"])
def test_exports_are_term_scoped_with_decision_and_audit(
    client, request, user_fixture, kind, decided
):
    user = request.getfixturevalue(user_fixture)
    other = Term.objects.create(code="209910", name="Other synthetic term", term_type="fall")
    Request.objects.create(
        term=other,
        course=decided.course,
        student=decided.student,
        error_type="class",
        submitted_at=decided.submitted_at,
    )
    client.force_login(user)
    response = client.get(reverse("core:export"), {"term": decided.term_id, "format": kind})
    assert response.status_code == 200 and "no-store" in response["Cache-Control"]
    assert response["Content-Disposition"].endswith(f'.{kind}"')
    if kind == "csv":
        rows = list(csv.reader(io.StringIO(response.content.decode())))
    else:
        book = load_workbook(io.BytesIO(response.content))
        rows = list(book.active.values)
        assert book.active.freeze_panes == "A2"
        book.close()
    assert len(rows) == 2
    saved = dict(zip(rows[0], rows[1], strict=True))
    assert str(saved["term"]) == decided.term.code
    assert saved["pseudonym"] == decided.student.pseudonym
    assert saved["status"] == "revised"
    assert (saved["granted_crn"], str(saved["granted_section"])) == ("21302", "2")
    assert (saved["decision_action"], saved["decision_reason"]) == ("revise", "Synthetic revision")
    entry = ExportLog.objects.get()
    assert (entry.actor, entry.term, entry.file_format, entry.row_count) == (
        user,
        decided.term,
        kind,
        1,
    )
    assert set(entry.__dict__) == {
        "_state",
        "id",
        "actor_id",
        "term_id",
        "created_at",
        "file_format",
        "row_count",
    }


def test_spreadsheet_formula_text_is_exported_as_literal(client, staff_user, decided):
    decision = decided.decisions.get()
    decision.reason = '=HYPERLINK("https://example.invalid","synthetic")'
    decision.save(update_fields=["reason"])
    client.force_login(staff_user)
    url = reverse("core:export")
    response = client.get(url, {"term": decided.term_id})
    row = list(csv.DictReader(io.StringIO(response.content.decode())))[0]
    assert row["decision_reason"].startswith("'=")
    response = client.get(url, {"term": decided.term_id, "format": "xlsx"})
    book = load_workbook(io.BytesIO(response.content), data_only=False)
    cell = book.active.cell(2, EXPORT_COLUMNS.index("decision_reason") + 1)
    assert cell.value == decision.reason and cell.data_type == "s"
    book.close()


def test_export_logging_failure_cannot_return_a_successful_download(client, staff_user, decided):
    client.force_login(staff_user)
    with patch("core.reporting.ExportLog.objects.create", side_effect=RuntimeError("synthetic")):
        with pytest.raises(RuntimeError):
            client.get(reverse("core:export"), {"term": decided.term_id})
    assert not ExportLog.objects.exists()
    assert decided.decisions.count() == 1


@pytest.mark.parametrize("name", ["core:home", "core:overview", "core:export"])
def test_reporting_requires_login_and_permissions(client, django_user_model, name):
    url = reverse(name)
    assert client.get(url).status_code == 302
    client.force_login(django_user_model.objects.create_user("report-viewer", password="synthetic"))
    assert client.get(url).status_code == 403


@pytest.mark.parametrize("term_id", ["bad", "9" * 30, "999999"])
def test_invalid_term_is_not_an_unfiltered_export(client, staff_user, term_id):
    client.force_login(staff_user)
    assert client.get(reverse("core:overview"), {"term": term_id}).status_code == 404
    assert client.get(reverse("core:export"), {"term": term_id}).status_code == 404
    assert not ExportLog.objects.exists()


def test_invalid_format_method_and_read_only_log(client, admin_user, term):
    client.force_login(admin_user)
    url = reverse("core:export")
    assert client.get(url).status_code == 400
    assert client.get(url, {"term": term.pk, "format": "pdf"}).status_code == 400
    assert client.post(url, {"term": term.pk}).status_code == 405
    assert not ExportLog.objects.exists()
    model_admin = admin.site._registry[ExportLog]
    for name in ("has_add_permission", "has_change_permission", "has_delete_permission"):
        assert not getattr(model_admin, name)(None)

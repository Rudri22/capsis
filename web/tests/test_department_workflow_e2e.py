"""The department's complete new-semester path, with Google transport simulated."""

import io
import uuid
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from core.models import Term
from workflow import google_intake, services
from workflow.models import CourseSeatBudget
from workflow.resis import receive
from workflow.schedule_training import HEADERS

from .test_department_schedules import source
from .test_resis import payload
from .test_semester_setup import file_bytes, setup_url

pytestmark = pytest.mark.django_db


def test_new_semester_to_google_requests_department_schedules_and_model_input(
    client, admin_user, monkeypatch
):
    client.force_login(admin_user)
    response = client.post(
        reverse("workflow:semester_create"), {"season": "spring", "year": 2027, "source": ""}
    )
    assert response.status_code == 302
    term = Term.objects.get(code="202820")
    entry = reverse("workflow:semester_onboarding", args=[term.pk])
    assert term.setup.form_schema["department_schedules"] and not term.workflow.forms_open
    assert response.url == entry
    assert client.get(entry).context["step"]["key"] == "catalog"

    def import_setup(kind, rows):
        response = client.post(
            entry,
            {
                "action": "preview",
                "kind": kind,
                "file": SimpleUploadedFile(f"{kind}.csv", file_bytes(kind, rows)),
            },
        )
        assert response.status_code == 302
        preview = client.session[f"semester_preview_{term.pk}"]
        client.post(entry, {"action": "confirm", "token": preview["token"]})

    catalog = payload()
    catalog["semester"] = term.name
    catalog["courses"]["99999"] = {
        **catalog["courses"]["21301"],
        "crn": "99999",
        "subject": "MATH",
        "num": "201",
        "sessions": [
            {
                "days": "TR",
                "start": "11:00",
                "end": "12:15",
                "location": "MATH 1",
                "type": "Lecture",
                "instructor": "",
            }
        ],
    }
    receive(term, catalog)
    assert term.sections.count() == 1  # The full catalog is retained without MATH seat allocation.
    assert client.get(entry).context["step"]["key"] == "form"

    records = []

    def bridge(connection, action, data):
        if action == "configure":
            return {"version": data["version"], "spreadsheet": "isolated-test-sheet"}
        assert action == "responses"
        return {"records": records, "next_row": 3 if records else 2, "more": False}

    monkeypatch.setattr(google_intake, "bridge", bridge)
    controls = reverse("workflow:google_intake", args=[term.pk])
    client.post(
        controls,
        {"action": "connect", "deployment_url": "https://script.google.com/macros/s/test/exec"},
    )
    term.refresh_from_db()
    room_page = client.get(entry)
    assert room_page.context["step"]["key"] == "rooms"
    assert b"Course seat allowances" not in room_page.content
    assert client.get(entry, {"step": "capacity"}).context["step"]["key"] == "rooms"
    course = term.sections.get().course
    import_setup("rooms", [["IOEC 224B", 60, "confirmed"]])
    budget_page = client.get(entry)
    assert budget_page.context["step"]["key"] == "capacity"
    assert b"<h3>Room limits</h3>" not in budget_page.content
    import_setup("budgets", [[course.code, 8, ""]])
    assert client.get(entry).context["initial_ready"]
    assert not term.requests.exists()
    finished = client.post(entry, {"action": "finish_setup"})
    assert finished.status_code == 302 and "dashboard" in finished.url
    assert client.get(setup_url(term)).context["step"]["key"] == "collect"
    client.post(controls, {"action": "open"})
    term.refresh_from_db()
    assert term.workflow.forms_open
    records.append(
        {
            "id": str(uuid.uuid4()),
            "term": term.code,
            "submitted_at": timezone.now().isoformat(),
            "email": "test-student@mail.aub.edu",
            "email_verified": True,
            "schema": term.setup.form_schema,
            "request_types": term.setup.request_types,
            "answers": {
                "student_id": "202500001",
                "mobile_number": "+961 3 123 456",
                "major": "CCE",
                "year_level": "JR",
                "course": str(course.pk),
                "request_purpose": "capacity",
                "error_type": "capacity",
                "repeat_status": "first_time",
                "required_this_term": "yes",
                "graduation_term": "Spring 2028",
                "confirmation": "yes",
            },
        }
    )
    client.post(controls, {"action": "sync"})
    assert (
        not term.requests.exists()
    )  # Preserved Google copy waits for department identity matching.
    client.post(controls, {"action": "close"})
    assert client.get(setup_url(term)).context["step"]["key"] == "schedules"

    raw = source(term, [("202500001", "99999", "RE")])
    schedules_url = reverse("workflow:department_schedules", args=[term.pk])
    client.post(
        schedules_url, {"action": "preview", "file": SimpleUploadedFile("registrations.csv", raw)}
    )
    preview = client.session[f"department-schedule-preview-{term.pk}"]
    assert not preview["issues"]
    captured = timezone.localtime(timezone.now() - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")
    client.post(
        schedules_url, {"action": "confirm", "token": preview["token"], "captured_at": captured}
    )
    assert term.requests.count() == 1 and term.department_schedules.count() == 1
    assert CourseSeatBudget.objects.get(term=term).seats == 8
    page = client.get(setup_url(term))
    assert page.context["step"]["key"] == "review" and page.context["inputs_ready"]
    dashboard = client.get(reverse("workflow:dashboard"), {"term": term.pk})
    assert dashboard.context["can_generate"]

    response = client.post(
        reverse("workflow:department_schedule_training", args=[term.pk]),
        {"file": SimpleUploadedFile("registrations.csv", raw)},
    )
    assert response.status_code == 200
    book = load_workbook(io.BytesIO(response.content), read_only=True, data_only=True)
    rows = list(book.active.values)
    assert list(rows[0]) == HEADERS
    exported = dict(zip(HEADERS, rows[1], strict=True))
    assert exported["TERM_CODE_KEY"] == term.code and exported["CRN_KEY"] == "99999"
    assert exported["SUBJ_CODE"] == "MATH" and exported["BEGIN_TIME1"] == 1100
    book.close()
    term.refresh_from_db()
    plan = services.generate(term, admin_user)
    assert plan.items.count() == 1 and plan.items.get().approval == "pending"
    assert not plan.items.get().offers.exists()

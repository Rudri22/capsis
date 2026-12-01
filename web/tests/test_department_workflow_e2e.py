"""The department's complete new-semester path, with Google transport simulated."""

import csv
import io
import uuid
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from core.models import Term
from workflow import google_intake
from workflow.models import CourseSeatBudget, ReviewFacts
from workflow.schedule_training import HEADERS
from workflow.tasks import copy_connected_forms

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
    catalog["courses"]["99998"] = {
        **catalog["courses"]["99999"],
        "crn": "99998",
        "num": "202",
        "sessions": [{**catalog["courses"]["21301"]["sessions"][0], "location": "MATH 2"}],
    }
    resis = reverse("workflow:resis", args=[term.pk])
    code = client.post(resis, {"action": "auto_pair"}).json()["code"]
    paired = client.post(
        reverse("workflow:resis_bridge", args=["pair"]),
        {"code": code},
        content_type="application/json",
    )
    synced = client.post(
        reverse("workflow:resis_bridge", args=["snapshot"]),
        catalog,
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {paired.json()['token']}",
    )
    assert synced.status_code == 200
    assert term.sections.count() == 1  # The full catalog is retained without MATH seat allocation.
    assert client.get(entry).context["step"]["key"] == "form"

    records = []

    def bridge(connection, action, data):
        if action == "configure":
            return {"version": data["version"], "spreadsheet": "isolated-test-sheet"}
        assert action == "responses"
        return {"records": records, "next_row": len(records) + 2, "more": False}

    monkeypatch.setattr(google_intake, "bridge", bridge)
    controls = reverse("workflow:google_intake", args=[term.pk])
    assert b"Confirm room limits" not in client.get(controls).content
    connected = client.post(
        controls,
        {"action": "connect", "deployment_url": "https://script.google.com/macros/s/test/exec"},
        follow=True,
    )
    assert f'href="{entry}?step=rooms"' in connected.content.decode()
    term.refresh_from_db()
    room_page = client.get(entry, {"step": "rooms"})
    assert room_page.context["step"]["key"] == "rooms"
    assert b"Course seat allowances" not in room_page.content
    assert client.get(entry, {"step": "capacity"}).context["step"]["key"] == "rooms"
    course = term.sections.get().course
    import_setup("rooms", [["IOEC 224B", 60, "confirmed"]])
    budget_page = client.get(entry)
    assert budget_page.context["step"]["key"] == "capacity"
    assert b"<h3>Room limits</h3>" not in budget_page.content
    import_setup("budgets", [[course.code, 8]])
    finish_page = client.get(entry)
    assert finish_page.context["initial_ready"]
    assert [check["step"] for check in finish_page.context["initial_checks"]] == [
        "catalog",
        "form",
        "rooms",
        "capacity",
    ]
    assert b'href="?step=capacity"' in finish_page.content
    assert b"Finishing locks the semester settings." in finish_page.content
    assert b"Finish and open Dashboard" in finish_page.content
    assert b'id="preset-name"' not in finish_page.content
    assert b"0 room limits need confirmation" not in finish_page.content
    assert not term.requests.exists()
    finished = client.post(entry, {"action": "finish_setup"})
    assert finished.status_code == 302 and "dashboard" in finished.url
    workspace = reverse("workflow:semester_settings_hub", args=[term.pk])
    assert client.get(setup_url(term)).url == workspace
    assert b"Set request period" in client.get(finished.url).content
    now = timezone.localtime()
    closes = (now + timedelta(hours=1)).replace(second=0, microsecond=0)
    dates = client.post(
        reverse("workflow:collection_dates", args=[term.pk]),
        {
            "opens_at": (now - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M"),
            "closes_at": closes.strftime("%Y-%m-%dT%H:%M"),
        },
    )
    assert dates.status_code == 302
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
    records.append(
        {
            **records[0],
            "id": str(uuid.uuid4()),
            "email": "test-student-two@mail.aub.edu",
            "answers": {**records[0]["answers"], "student_id": "202500002"},
        }
    )
    assert copy_connected_forms(term.pk)["copied"] == 0  # No early copy during intake.
    monkeypatch.setattr(timezone, "now", lambda: closes)
    assert copy_connected_forms(term.pk)["copied"] == 2
    client.force_login(admin_user)  # Keep the test session valid after advancing the clock.
    assert (
        not term.requests.exists()
    )  # Preserved Google copy waits for department identity matching.

    dashboard = client.get(reverse("workflow:dashboard"), {"term": term.pk})
    assert dashboard.context["collection"]["stage"] == "schedules"
    assert b"Upload registration Excel" in dashboard.content

    registration_book = Workbook()
    registration_rows = csv.reader(
        io.StringIO(
            source(term, [("202500001", "99999", "RE"), ("202500002", "99998", "RE")]).decode()
        )
    )
    registration_book.active.append([*next(registration_rows), "PIDM"])
    for index, row in enumerate(registration_rows, 1):
        registration_book.active.append([*row, f"98765432{index}"])
    registration_file = io.BytesIO()
    registration_book.save(registration_file)
    registration_book.close()
    raw = registration_file.getvalue()
    schedules_url = reverse("workflow:department_schedules", args=[term.pk])
    matching = client.post(
        schedules_url, {"action": "preview", "file": SimpleUploadedFile("registrations.xlsx", raw)}
    )
    assert matching.context["match_preview"] == {"matched": 2, "unmatched": 0}
    preview = client.session[f"department-schedule-preview-{term.pk}"]
    assert not preview["issues"]
    captured = timezone.localtime(timezone.now() - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")
    client.post(
        schedules_url, {"action": "confirm", "token": preview["token"], "captured_at": captured}
    )
    assert term.requests.count() == 2 and term.department_schedules.count() == 2
    assert CourseSeatBudget.objects.get(term=term).seats == 8
    assert client.get(setup_url(term)).url == workspace
    dashboard = client.get(reverse("workflow:dashboard"), {"term": term.pk})
    assert not dashboard.context["can_generate"]
    assert dashboard.context["collection"]["stage"] == "schedule_excel"
    action = reverse("workflow:action") + f"?term={term.pk}"
    blocked = client.post(action, {"action": "generate"}, follow=True)
    assert b"Create the timetable Excel before generating decisions." in blocked.content
    assert not term.plans.exists()

    response = client.post(
        reverse("workflow:department_schedule_training", args=[term.pk]),
        {"identity": "pseudonym"},
    )
    assert response.status_code == 200
    book = load_workbook(io.BytesIO(response.content), read_only=True, data_only=True)
    rows = list(book.active.values)
    assert list(rows[0]) == HEADERS
    exported = next(dict(zip(HEADERS, row, strict=True)) for row in rows[1:] if row[4] == "99999")
    schedules = term.department_schedules.all()
    assert exported["ID"] == schedules.get(crns=["99999"]).student.pseudonym
    assert exported["ID"].startswith("S-")
    assert exported["TERM_CODE_KEY"] == term.code and exported["CRN_KEY"] == "99999"
    assert exported["SUBJ_CODE"] == "MATH" and exported["BEGIN_TIME1"] == 1100
    book.close()
    dashboard = client.get(reverse("workflow:dashboard"), {"term": term.pk})
    assert dashboard.context["collection"]["stage"] == "ready"
    assert dashboard.context["can_generate"]
    assert b">Generate decisions</button>" in dashboard.content
    catalog["time"] = timezone.localtime().strftime("%b %d %Y, %H:%M:%S")
    catalog["courses"]["21301"]["seats"]["reserved"] = "36"
    refreshed = client.post(
        reverse("workflow:resis_bridge", args=["snapshot"]),
        catalog,
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {paired.json()['token']}",
    )
    assert refreshed.status_code == 200
    assert term.sections.get().headroom.seats_left == 24
    for request in term.requests.all():
        ReviewFacts.objects.create(
            request=request,
            eligibility_verified=True,
            eligible=True,
            evidence="Department confirmed eligibility for the test.",
        )
    generated = client.post(action, {"action": "generate"}, follow=True)
    plan = term.plans.get(active=True)
    assert generated.context["plan"] == plan
    compatible = plan.items.get(request__student=schedules.get(crns=["99999"]).student)
    clashing = plan.items.get(request__student=schedules.get(crns=["99998"]).student)
    assert compatible.section == term.sections.get() and compatible.approval == "pending"
    assert clashing.section is None and clashing.approval == "pending"
    assert "Timetable conflicts" in clashing.reason and "MATH 202" in clashing.reason
    assert not compatible.offers.exists() and not clashing.offers.exists()
    assert b"Review timetable" in generated.content
    assert generated.context["intervention_items"] == [clashing], [
        item.validation_errors for item in generated.context["intervention_items"]
    ]
    course_page = client.get(reverse("workflow:requests"), {"term": term.pk, "course": course.code})
    assert b"Department decision" in course_page.content
    assert b"Human Intervention Needed" in course_page.content
    assert b"CRN 21301" in course_page.content
    detail = client.get(
        reverse("workflow:request", args=[compatible.request_id]), {"term": term.pk}
    )
    assert b"Current Timetable" in detail.content and b"MATH 201" in detail.content
    assert b"Proposed Timetable" in detail.content and b"Added" in detail.content
    client.post(reverse("workflow:approve") + f"?term={term.pk}")
    compatible.refresh_from_db()
    clashing.refresh_from_db()
    assert compatible.approval == "approved"
    assert clashing.approval == "pending"

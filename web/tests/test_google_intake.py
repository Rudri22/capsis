"""Custom Google intake retains originals and protects roster and decision records."""

import io
import json
import uuid
import zipfile
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from workflow import google_intake as intake
from workflow.google_client import GoogleError
from workflow.google_intake_models import GoogleIntakeConnection
from workflow.intake_defaults import default_schema
from workflow.models import Semester
from workflow.resis_models import ResisSnapshot
from workflow.setup_models import SemesterSetup

from .test_intake_editor import editor_data
from .test_semester_setup import prepare

pytestmark = pytest.mark.django_db


def test_new_semester_prepares_custom_form_by_default(client, admin_user):
    from core.models import Term

    client.force_login(admin_user)
    response = client.post(
        reverse("workflow:semester_create"),
        {
            "season": "spring",
            "year": 2027,
            "source": "",
        },
    )
    assert response.status_code == 302
    term = Term.objects.get(code="202820")
    assert term.setup.intake_provider == "google_app"
    page = client.get(response.url)
    assert page.context["form_controls_url"] == reverse("workflow:google_intake", args=[term.pk])
    assert not term.workflow.forms_open


def test_custom_form_preview_link_uses_the_department_renderer(custom, client, admin_user):
    client.force_login(admin_user)
    ResisSnapshot.objects.create(
        term=custom.term,
        applied=True,
        digest="c" * 64,
        source_updated_at=timezone.now(),
        courses=[{"crn": "12345", "course": "EECE 310"}],
    )
    setup_url = reverse("workflow:semester_onboarding", args=[custom.term_id])
    preview_url = reverse("workflow:form_preview", args=[custom.term_id])
    setup_page = client.get(setup_url, {"step": "form"})
    assert setup_page.context["step"]["key"] == "form"
    assert b'href="?step=catalog"' in setup_page.content
    assert b"Back to courses" in setup_page.content
    assert f'href="{preview_url}">Preview student form'.encode() in setup_page.content
    assert (
        b"Edit questions" not in setup_page.content and b"Form settings" not in setup_page.content
    )
    controls_url = reverse("workflow:google_intake", args=[custom.term_id])
    assert f'href="{controls_url}">Update Google form'.encode() in setup_page.content
    assert b"Continue to room limits" not in setup_page.content

    deployment_url = custom.deployment_url
    custom.deployment_url = ""
    custom.save(update_fields=["deployment_url"])
    disconnected_page = client.get(setup_url, {"step": "form"})
    assert f'href="{controls_url}">Connect Google form'.encode() in disconnected_page.content

    custom.deployment_url = deployment_url
    custom.definition_digest = intake.definition(custom.term)["version"]
    custom.save(update_fields=["deployment_url", "definition_digest"])
    ready_page = client.get(setup_url, {"step": "form"})
    assert b'href="?step=rooms">Continue to room limits' in ready_page.content
    assert b"Update Google form" not in ready_page.content

    response = client.get(preview_url)
    assert response.status_code == 302
    assert response.url == reverse("workflow:google_intake_preview", args=[custom.term_id])
    preview = client.get(response.url)
    assert preview.status_code == 200
    assert b"Department form: one quiet sheet" in preview.content
    assert b"Staff preview" in preview.content
    assert b"Back to setup" in preview.content
    assert b"Google form setup" in preview.content
    assert b'id="toggle-form-editor"' in preview.content
    assert b'id="staff-form-editor"' in preview.content
    assert not custom.term.requests.exists()


@pytest.fixture
def custom(term, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    Semester.objects.create(term=term, forms_open=False)
    SemesterSetup.objects.create(
        term=term, intake_provider="google_app", request_types=["capacity"], published=True
    )
    user = prepare(term)
    user.email = "student@mail.aub.edu"
    user.save()
    return GoogleIntakeConnection.objects.create(
        term=term,
        deployment_url="https://script.google.com/macros/s/test-deployment/exec",
        opened_at=timezone.now() - timedelta(hours=1),
    )


def record(connection):
    return {
        "id": str(uuid.uuid4()),
        "term": connection.term.code,
        "submitted_at": timezone.now().isoformat(),
        "email": "student@mail.aub.edu",
        "email_verified": True,
        "schema": {},
        "request_types": ["capacity"],
        "answers": {
            "course": str(connection.term.sections.get().course_id),
            "requested_section": "",
            "error_type": "capacity",
            "reason": "Test source",
        },
    }


def test_idempotent_copy_preserves_approved_decision(custom, monkeypatch):
    source = record(custom)
    monkeypatch.setattr(
        intake, "bridge", lambda *a: {"records": [source], "next_row": 3, "more": False}
    )
    assert intake.sync(custom) == (1, 1)
    request = custom.term.requests.get()
    request.status = "approved"
    request.save()
    assert intake.sync(custom) == (0, 0)
    source2 = {
        **source,
        "id": str(uuid.uuid4()),
        "answers": {**source["answers"], "reason": "Changed"},
    }
    monkeypatch.setattr(
        intake, "bridge", lambda *a: {"records": [source2], "next_row": 4, "more": False}
    )
    assert intake.sync(custom) == (1, 0)
    request.refresh_from_db()
    assert request.status == "approved" and request.submission.reason == "Test source"
    assert custom.term.requests.count() == 1 and custom.copies.count() == 2
    assert custom.copies.filter(state="copied", issue__contains="different answers").exists()


@pytest.mark.parametrize(
    "change",
    [{"email_verified": False}, {"email": "unknown@mail.aub.edu"}, {"submitted_at": "invalid"}],
)
def test_unverified_unmatched_or_invalid_time_stays_for_review(custom, monkeypatch, change):
    source = {**record(custom), **change}
    monkeypatch.setattr(
        intake, "bridge", lambda *a: {"records": [source], "next_row": 3, "more": False}
    )
    assert intake.sync(custom) == (1, 0)
    assert custom.copies.get().issue and not custom.term.requests.exists()


def test_invalid_cursor_does_not_skip_data(custom, monkeypatch):
    monkeypatch.setattr(intake, "bridge", lambda *a: {"records": [], "next_row": 1000})
    with pytest.raises(GoogleError, match="cursor"):
        intake.sync(custom)
    custom.refresh_from_db()
    assert custom.next_row == 2 and custom.last_sync_error


def test_staff_can_retain_reviewed_source_without_changing_original(
    custom, client, admin_user, monkeypatch
):
    source = {**record(custom), "email": "unmatched@mail.aub.edu"}
    monkeypatch.setattr(
        intake, "bridge", lambda *a: {"records": [source], "next_row": 3, "more": False}
    )
    intake.sync(custom)
    copy = custom.copies.get()
    client.force_login(admin_user)
    client.post(
        reverse("workflow:google_intake", args=[custom.term_id]),
        {"action": "retain", "copy": copy.pk},
    )
    copy.refresh_from_db()
    assert copy.state == "reviewed" and copy.payload == source
    assert not custom.term.requests.exists()
    assert intake.readiness(custom.term)[0]


def test_preview_and_private_package(custom, client, admin_user):
    custom.term.setup.form_schema = default_schema()
    custom.term.setup.save()
    url = reverse("workflow:google_intake_preview", args=[custom.term_id])
    assert client.get(url).status_code == 302
    client.force_login(admin_user)
    response = client.get(url)
    assert response.status_code == 200
    page = response.content.decode()
    assert "CAPSIS_PREVIEW_CONFIG" in page and "__FORM_JS__" not in page
    assert intake.secret_for(custom.term) not in page
    custom.deployment_url = ""
    custom.save(update_fields=["deployment_url"])
    controls = reverse("workflow:google_intake", args=[custom.term_id])
    workspace = client.get(controls).content.decode()
    assert "Deploy → New deployment → Web app" in workspace and "data-no-loading" in workspace
    assert intake.secret_for(custom.term) not in workspace
    response = client.post(controls, {"action": "bundle"})
    assert response.status_code == 200
    assert response["Content-Disposition"].startswith("attachment;")
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        html_source = archive.read("Index.html")
        assert b'id="student-form"' in html_source
        assert b'"LB":["961","0"]' in html_source
        assert b"__CALLING_CODES__" not in html_source
        assert archive.read("Index-source.txt") == html_source
        assert intake.secret_for(custom.term).encode() not in html_source
        assert "Bootstrap.gs" in archive.namelist()
        assert intake.secret_for(custom.term) in archive.read("Bootstrap.gs").decode()
        json.loads(archive.read("appsscript.json"))
        original = json.loads(archive.read("form-definition.json"))
        assert original == intake.definition(custom.term)
        assert [group["title"] for group in original["groups"]] == [
            "Student details", "Course request", "Review",
        ]
        assert {field["name"] for field in original["fields"]} == {
            "student_id", "major", "year_level", "course", "request_purpose", "error_type",
            "current_section", "preferred_sections", "any_section", "has_petition",
            "petition_number", "reason", "confirmation",
        }
        assert b"Form preview controls" not in html_source

    edit_url = reverse("workflow:form_editor", args=[custom.term_id]) + "?from=preview"
    assert client.get(edit_url).url == url + "?edit=1"
    data = editor_data({"label": "Graduation term"}, action="preview")
    data.update(
        {"question_student_id-id_min": "202000000", "question_student_id-id_max": "202699999"}
    )
    rejected = client.post(url, {**data, "question_student_id-id_max": "201999999"})
    assert b"The highest ID must be at least the lowest ID" in rejected.content
    draft = client.post(url, data)
    assert b"Previewing unsaved changes" in draft.content
    assert b"Graduation term" in draft.content
    assert not SemesterSetup.objects.get(term=custom.term).form_schema["questions"]
    data["action"] = "save"
    saved = client.post(url, data, follow=True)
    assert saved.status_code == 200
    assert saved.redirect_chain == [(url, 302)]
    assert b"Student form saved" in saved.content and b"Graduation term" in saved.content

    response = client.post(controls, {"action": "bundle"})
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        updated = json.loads(archive.read("form-definition.json"))
    assert updated["version"] != original["version"]
    assert updated["title"] == "Department course requests"
    assert updated["schema"]["questions"][0]["label"] == "Graduation term"
    assert updated["schema"]["student_id_range"] == [202000000, 202699999]
    assert not updated["accepting"]


@pytest.mark.parametrize(
    ("code", "message"),
    [
        ("INDEX_MISSING", "add an HTML file named Index"),
        ("INDEX_INVALID", "Replace the contents of Index.html"),
    ],
)
def test_configuration_reports_html_setup_errors(custom, monkeypatch, code, message):
    class Deployment:
        def open(self, request, timeout):
            return io.BytesIO(json.dumps({"ok": False, "error_code": code}).encode())

    monkeypatch.setattr(intake, "build_opener", lambda *_: Deployment())
    with pytest.raises(GoogleError, match=message):
        intake.configure(custom)
    custom.refresh_from_db()
    assert not custom.definition_digest


@pytest.mark.parametrize(
    "url",
    [
        "http://script.google.com/macros/s/test/exec",
        "https://evil.test/exec",
        "https://script.google.com.evil.test/macros/s/test/exec",
        "https://script.google.com/macros/s/test/exec?secret=x",
    ],
)
def test_bridge_rejects_untrusted_destinations(url):
    with pytest.raises(GoogleError):
        intake.validate_url(url)


def test_open_requires_valid_dates(custom, admin_user):
    custom.term.workflow.closes_at = timezone.now() - timedelta(hours=1)
    custom.term.workflow.save()
    with pytest.raises(GoogleError, match="dates"):
        intake.set_accepting(custom, True, admin_user)


def test_public_student_url_keeps_google_backend_connection(custom):
    connection = custom
    connection.deployment_url = "https://script.google.com/macros/s/keep/exec"
    connection.public_url = "https://student.example/"
    assert connection.responder_url == f"https://student.example/?term={custom.term.code}"
    assert connection.deployment_url.endswith("/keep/exec")


def test_setup_form_page_hides_collection_controls(custom, client, admin_user, monkeypatch):
    setup = custom.term.setup
    setup.onboarding_complete = False
    setup.save(update_fields=["onboarding_complete"])
    client.force_login(admin_user)
    url = reverse("workflow:google_intake", args=[custom.term_id])
    page = client.get(url)
    assert b'id="student-url"' in page.content
    assert b'value="open"' not in page.content
    assert b'value="close"' not in page.content
    assert b'value="sync"' not in page.content
    called = []
    monkeypatch.setattr(intake, "set_accepting", lambda *args: called.append(args))
    client.post(url, {"action": "open"})
    assert not called
    setup.onboarding_complete = True
    setup.save(update_fields=["onboarding_complete"])
    page = client.get(url)
    assert b'value="sync"' in page.content

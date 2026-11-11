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
from workflow.setup_models import SemesterSetup

from .test_semester_setup import prepare

pytestmark = pytest.mark.django_db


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
    package = intake.bundle(custom.term)
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        assert "Bootstrap.gs" in archive.namelist()
        assert intake.secret_for(custom.term) in archive.read("Bootstrap.gs").decode()
        assert intake.secret_for(custom.term) not in archive.read("Index.html").decode()
        json.loads(archive.read("appsscript.json"))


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

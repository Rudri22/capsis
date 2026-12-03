"""Repeatable local testing keeps semester identity, credentials and source evidence."""

from io import StringIO
from unittest.mock import Mock

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.urls import reverse
from django.utils import timezone

from core.models import Request, Term
from workflow.models import Audit, Semester
from workflow.resis import receive
from workflow.resis_models import ResisConnection
from workflow.setup_models import SemesterRoom, SemesterSetup
from workflow.test_reset import inspect_reset, restart_empty_setup

from .test_resis import pair, payload

pytestmark = pytest.mark.django_db


@pytest.fixture
def resettable(term, admin_user, settings):
    settings.DEBUG = True
    Semester.objects.create(term=term, forms_open=False)
    SemesterSetup.objects.create(term=term, onboarding_complete=True)
    ResisConnection.objects.create(
        term=term, owner=admin_user, enabled=True, token_hash="test-hash"
    )
    return term


def test_five_resync_reset_cycles_keep_pairing_and_do_not_duplicate_source_records(
    client, resettable, admin_user
):
    from workflow.models import SeatHeadroom

    term = resettable
    other = Term.objects.create(code="202510", name="Fall 2024-2025", term_type="fall")
    receive(other, {**payload(), "semester": other.name})
    _, token = pair(client, term, admin_user)
    original_token_hash = ResisConnection.objects.get(term=term).token_hash
    sync = reverse("workflow:resis_bridge", args=["snapshot"])
    catalog = payload()
    catalog["courses"]["11786"] = {
        **catalog["courses"]["21301"],
        "crn": "11786",
        "subject": "ENMG",
        "num": "798C",
        "sessions": [{"days": "", "start": "08:00", "end": "08:50"}],
    }
    for _ in range(5):
        response = client.post(
            sync, catalog, content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        assert response.status_code == 200 and response.json()["sections"] == 2
        snapshot = term.resis_snapshots.get()
        untimed = next(row for row in snapshot.courses if row["crn"] == "11786")
        assert untimed["has_time_without_days"] and not untimed["meetings"]
        assert term.sections.count() == 1
        assert SeatHeadroom.objects.filter(term_name=term.name).count() == 1
        ResisConnection.objects.filter(term=term).update(
            last_error="Old error", sync_requested=True
        )
        restart_empty_setup(term.pk, admin_user, term.name)
        term.refresh_from_db()
        assert not term.sections.exists() and not term.resis_snapshots.exists()
        assert not term.setup.onboarding_complete
        connection = ResisConnection.objects.get(term=term)
        assert connection.enabled and connection.token_hash == original_token_hash
        assert connection.last_received is None
        assert not connection.last_error and not connection.sync_requested
        assert Term.objects.get(pk=other.pk).name == other.name
        assert other.sections.count() == 1 and other.resis_snapshots.count() == 1
    assert Audit.objects.filter(term=term, action="test_setup_restarted").count() == 5


def test_reset_is_disabled_in_production(resettable, admin_user, settings):
    settings.DEBUG = False
    with pytest.raises(ValidationError, match="disabled"):
        restart_empty_setup(resettable.pk, admin_user, resettable.name)


def test_wrong_confirmation_or_wrong_role_does_not_change_data(resettable, admin_user, staff_user):
    receive(resettable, payload())
    with pytest.raises(ValidationError, match="exactly match"):
        restart_empty_setup(resettable.pk, admin_user, "Spring 2026-2027")
    with pytest.raises(ValidationError, match="administrator"):
        restart_empty_setup(resettable.pk, staff_user, resettable.name)
    assert resettable.sections.count() == 1


def test_real_request_blocks_reset(resettable, admin_user, student, course):
    Request.objects.create(
        term=resettable,
        student=student,
        course=course,
        error_type="capacity",
        submitted_at=timezone.now(),
    )
    with pytest.raises(ValidationError, match="contains"):
        restart_empty_setup(resettable.pk, admin_user, resettable.name)
    assert resettable.requests.count() == 1


def test_open_collection_blocks_reset(resettable, admin_user):
    Semester.objects.filter(term=resettable).update(forms_open=True)
    with pytest.raises(ValidationError, match="Close"):
        restart_empty_setup(resettable.pk, admin_user, resettable.name)


def test_google_originals_block_reset_even_when_no_local_copies_exist(
    resettable, admin_user, monkeypatch
):
    from workflow.google_models import GoogleFormConnection, GoogleFormsAccount

    account = GoogleFormsAccount.objects.create(user=admin_user, google_subject="test")
    GoogleFormConnection.objects.create(term=resettable, account=account, form_id="test-form")
    client = Mock()
    client.get.return_value = {"publishSettings": {"publishState": {"isAcceptingResponses": False}}}
    client.page.return_value = {"responses": [{"responseId": "source-record"}]}
    monkeypatch.setattr("workflow.test_reset.Client", lambda account: client)
    with pytest.raises(ValidationError, match="original student responses"):
        restart_empty_setup(resettable.pk, admin_user, resettable.name)
    assert GoogleFormConnection.objects.filter(term=resettable).exists()


def test_mid_reset_error_rolls_everything_back(resettable, admin_user, monkeypatch):
    receive(resettable, payload())
    monkeypatch.setattr(
        SemesterRoom.objects, "filter", Mock(side_effect=RuntimeError("test failure"))
    )
    with pytest.raises(RuntimeError, match="test failure"):
        restart_empty_setup(resettable.pk, admin_user, resettable.name)
    assert resettable.sections.count() == 1 and resettable.resis_snapshots.count() == 1
    assert ResisConnection.objects.get(term=resettable).enabled


def test_empty_custom_ledger_allows_reset_and_preserves_deployment(
    resettable, admin_user, monkeypatch
):
    from workflow.google_intake_models import GoogleIntakeConnection

    custom = GoogleIntakeConnection.objects.create(
        term=resettable,
        deployment_url="https://script.google.com/macros/s/test/exec",
        spreadsheet_id="private-sheet",
        next_row=100,
    )
    bridge = Mock(return_value={"records": [], "next_row": 2, "more": False})
    monkeypatch.setattr("workflow.test_reset.google_intake.bridge", bridge)
    receive(resettable, payload())
    restart_empty_setup(resettable.pk, admin_user, resettable.name)
    custom.refresh_from_db()
    assert custom.deployment_url.endswith("/test/exec")
    assert custom.spreadsheet_id == "private-sheet"
    assert not resettable.sections.exists()
    bridge.assert_called_once_with(custom, "responses", {"row": 2})


@pytest.mark.parametrize(
    "publish_settings,allowed",
    [
        ({"publishState": {"isPublished": True}}, True),
        ({"publishState": {"isPublished": True, "isAcceptingResponses": True}}, False),
        ({}, False),
    ],
)
def test_native_false_boolean_default_and_missing_settings(
    resettable, admin_user, monkeypatch, publish_settings, allowed
):
    from workflow.google_models import GoogleFormConnection, GoogleFormsAccount

    account = GoogleFormsAccount.objects.create(user=admin_user, google_subject="test")
    GoogleFormConnection.objects.create(term=resettable, account=account, form_id="test-form")
    client = Mock()
    client.get.return_value = {"publishSettings": publish_settings}
    client.page.return_value = {}
    monkeypatch.setattr("workflow.test_reset.Client", lambda account: client)
    if allowed:
        assert inspect_reset(resettable, admin_user, resettable.name)
    else:
        with pytest.raises(ValidationError, match="Close the original"):
            inspect_reset(resettable, admin_user, resettable.name)


@pytest.mark.parametrize(
    "remote",
    [
        {"records": [{"id": "existing"}], "next_row": 3, "more": False},
        {"records": [], "next_row": 2, "more": True},
        {},
    ],
)
def test_custom_ledger_with_records_or_unverifiable_result_blocks_reset(
    resettable, admin_user, monkeypatch, remote
):
    from workflow.google_intake_models import GoogleIntakeConnection

    GoogleIntakeConnection.objects.create(
        term=resettable, deployment_url="https://script.google.com/macros/s/test/exec"
    )
    monkeypatch.setattr("workflow.test_reset.google_intake.bridge", Mock(return_value=remote))
    receive(resettable, payload())
    with pytest.raises(ValidationError, match="Google"):
        restart_empty_setup(resettable.pk, admin_user, resettable.name)
    assert resettable.sections.exists()


def test_command_defaults_to_read_only_preview(resettable, admin_user):
    out = StringIO()
    call_command(
        "restart_test_semester",
        code=resettable.code,
        confirm_name=resettable.name,
        actor=admin_user.username,
        stdout=out,
    )
    assert "nothing changed" in out.getvalue()
    assert inspect_reset(resettable, admin_user, resettable.name)
    assert not Audit.objects.filter(action="test_setup_restarted").exists()


def test_duplicate_create_links_to_existing_setup_without_changing_connections(
    client, resettable, admin_user
):
    SemesterSetup.objects.filter(term=resettable).update(onboarding_complete=False)
    client.force_login(admin_user)
    response = client.post(
        reverse("workflow:semester_create"),
        {
            "season": "spring",
            "year": 2025,
            "source": "",
        },
    )
    assert response.status_code == 200
    assert (
        reverse("workflow:semester_onboarding", args=[resettable.pk]) in response.content.decode()
    )
    assert Term.objects.count() == 1
    assert ResisConnection.objects.get(term=resettable).token_hash == "test-hash"


def test_failed_backup_never_runs_reset(resettable, admin_user, settings, tmp_path, monkeypatch):
    if connection.vendor != "sqlite":
        pytest.skip("SQLite backup path only")
    from workflow.management.commands import restart_test_semester as command

    settings.BASE_DIR = tmp_path / "web"
    monkeypatch.setattr(command.Path, "is_file", lambda self: True)
    monkeypatch.setattr(command.sqlite3, "connect", Mock(side_effect=OSError("disk unavailable")))
    reset = Mock()
    monkeypatch.setattr(command, "restart_empty_setup", reset)
    with pytest.raises(CommandError, match="no test data was cleared"):
        call_command(
            "restart_test_semester",
            code=resettable.code,
            confirm_name=resettable.name,
            actor=admin_user.username,
            apply=True,
        )
    reset.assert_not_called()


def test_reset_form_restores_questions_and_requires_preparation_again(
    resettable, admin_user, monkeypatch
):
    from workflow.google_intake_models import GoogleIntakeConnection
    from workflow.intake_defaults import default_schema

    setup = resettable.setup
    setup.form_title = "Test title"
    setup.form_schema = {"questions": [{"key": "test"}]}
    setup.save()
    custom = GoogleIntakeConnection.objects.create(
        term=resettable,
        deployment_url="https://script.google.com/macros/s/test/exec",
        spreadsheet_id="keep-private-sheet",
        definition_digest="a" * 64,
    )
    monkeypatch.setattr(
        "workflow.test_reset.google_intake.bridge",
        Mock(return_value={"records": [], "next_row": 2, "more": False}),
    )
    restart_empty_setup(resettable.pk, admin_user, resettable.name, reset_form=True)
    setup.refresh_from_db()
    custom.refresh_from_db()
    assert setup.form_schema == default_schema()
    assert setup.form_title == "Course request"
    assert setup.request_types
    assert not setup.published and not setup.onboarding_complete
    assert custom.deployment_url.endswith("/test/exec")
    assert custom.spreadsheet_id == "keep-private-sheet"
    assert custom.definition_digest == ""


def test_recreate_hides_semester_then_reuses_identity_and_pairing(client, resettable, admin_user):
    receive(resettable, payload())
    restart_empty_setup(resettable.pk, admin_user, resettable.name, reset_form=True, recreate=True)
    assert not Audit.objects.filter(term=resettable).exists()
    client.force_login(admin_user)
    home = client.get(reverse("core:home"))
    assert resettable not in home.context["terms"]
    response = client.post(
        reverse("workflow:semester_create"), {"season": "spring", "year": 2025, "source": ""}
    )
    assert response.status_code == 302
    assert Term.objects.count() == 1
    resettable.refresh_from_db()
    assert not resettable.setup.form_schema.get("test_recreate_pending")
    assert ResisConnection.objects.get(term=resettable).token_hash == "test-hash"
    assert Audit.objects.filter(term=resettable, action="semester_created").count() == 1


def test_edit_draft_reuses_reserved_term_and_preserves_pairing(client, resettable, admin_user):
    restart_empty_setup(resettable.pk, admin_user, resettable.name, reset_form=True, recreate=True)
    client.force_login(admin_user)
    create = reverse("workflow:semester_create")
    response = client.post(create, {"season": "fall", "year": 2028, "source": ""})
    draft = Term.objects.get(code="202910")
    edit = reverse("workflow:semester_edit_draft", args=[draft.pk])

    assert edit in client.get(response.url).content.decode()
    form = client.get(edit).context["form"]
    assert form.initial == {"season": "fall", "year": 2028}
    SemesterRoom.objects.create(term=draft, room="TEST", capacity=42)

    renamed = client.post(edit, {"season": "fall", "year": 2027})
    assert renamed.status_code == 302
    draft.refresh_from_db()
    assert draft.code == "202810"
    assert draft.setup_rooms.get().capacity == 42

    response = client.post(edit, {"season": "spring", "year": 2025})
    assert response.url == reverse("workflow:semester_onboarding", args=[resettable.pk])
    assert not Term.objects.filter(pk=draft.pk).exists()
    assert resettable.setup_rooms.get().capacity == 42
    assert ResisConnection.objects.get(term=resettable).token_hash == "test-hash"
    assert not SemesterSetup.objects.get(term=resettable).form_schema.get("test_recreate_pending")


def test_edit_draft_cannot_relabel_a_synced_catalog(client, resettable, admin_user):
    receive(resettable, payload())
    SemesterSetup.objects.filter(term=resettable).update(onboarding_complete=False)
    client.force_login(admin_user)

    edit = reverse("workflow:semester_edit_draft", args=[resettable.pk])
    response = client.post(edit, {"season": "spring", "year": 2028})
    assert response.status_code == 302
    resettable.refresh_from_db()
    assert resettable.code != "202920"
    assert resettable.sections.exists()
    catalog = reverse("workflow:semester_onboarding", args=[resettable.pk]) + "?step=catalog"
    assert edit not in client.get(catalog).content.decode()


def test_archived_copy_is_removed_locally_but_original_and_cursor_survive(
    resettable, admin_user, monkeypatch
):
    from workflow import google_intake
    from workflow.google_intake_models import GoogleIntakeConnection, GoogleIntakeResponse

    connection = GoogleIntakeConnection.objects.create(
        term=resettable, deployment_url="https://script.google.com/macros/s/test/exec", next_row=3
    )
    record = {"id": "existing-original", "term": resettable.code, "answers": {}}
    GoogleIntakeResponse.objects.create(
        connection=connection,
        response_id=record["id"],
        digest=google_intake.digest(record),
        payload=record,
    )
    bridge = Mock(return_value={"records": [record], "next_row": 3, "more": False})
    monkeypatch.setattr("workflow.test_reset.google_intake.bridge", bridge)
    restart_empty_setup(
        resettable.pk, admin_user, resettable.name, archive_intake=True, recreate=True
    )
    connection.refresh_from_db()
    assert connection.next_row == 3
    assert not connection.copies.exists()
    assert connection.deployment_url.endswith("/test/exec")
    assert all(call.args[1] == "responses" for call in bridge.call_args_list)


def test_reserved_semester_refuses_auto_sync_until_recreated(resettable, admin_user):
    from workflow.resis import ResisError

    restart_empty_setup(resettable.pk, admin_user, resettable.name, recreate=True)
    with pytest.raises(ResisError, match='Create this semester'):
        receive(resettable, payload())
    assert not resettable.sections.exists()
    assert ResisConnection.objects.get(term=resettable).enabled

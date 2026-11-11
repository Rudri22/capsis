"""Google originals remain untouched; local response copies survive retries and review."""

import copy
import json
import time
from datetime import timedelta
from unittest.mock import Mock
from urllib.parse import parse_qs, urlparse

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from workflow import google_client, google_forms, services
from workflow.google_client import GoogleError
from workflow.google_models import GoogleFormConnection, GoogleFormResponse, GoogleFormsAccount
from workflow.models import Semester
from workflow.setup_models import SemesterSetup

from .test_semester_setup import prepare

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def private_google_storage(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.GOOGLE_FORMS_CLIENT_ID = "test.apps.googleusercontent.com"
    settings.GOOGLE_FORMS_CLIENT_SECRET = "test-client-secret"


@pytest.fixture
def connected(term, admin_user):
    Semester.objects.create(term=term, forms_open=False)
    SemesterSetup.objects.create(
        term=term, request_types=["capacity", "class", "prereq", "major"], published=True
    )
    student = prepare(term)
    student.email = "student@example.edu"
    student.save()
    account = GoogleFormsAccount.objects.create(
        user=admin_user, email="owner@example.edu", google_subject="google-subject"
    )
    definition = google_forms.definition(term)
    connection = GoogleFormConnection.objects.create(
        term=term,
        account=account,
        form_id="google_form_12345",
        responder_url="https://docs.google.com/forms/d/e/test/viewform",
        definition=definition,
        definition_digest=google_client.digest(definition),
        opened_at=timezone.now() - timedelta(hours=1),
    )
    client = Mock(spec=google_client.Client)
    client.get.return_value = {
        "formId": connection.form_id,
        "revisionId": "rev1",
        "responderUri": connection.responder_url,
        "settings": {"emailCollectionType": "VERIFIED"},
        "info": {"title": definition["title"]},
        "items": copy.deepcopy(definition["items"]),
        "publishSettings": {"publishState": {"isPublished": True, "isAcceptingResponses": False}},
    }
    client.page.return_value = {"responses": []}
    return connection, student, client


def response(connection, rid="response-one", email="student@example.edu", reason="Please review"):
    values = {
        "course": "EECE 310",
        "requested_section": "Any suitable section",
        "error_type": "Capacity",
        "has_petition": "No",
        "reason": reason,
    }
    return {
        "responseId": rid,
        "createTime": (timezone.now() - timedelta(minutes=5)).isoformat(),
        "respondentEmail": email,
        "answers": {
            qid: {"questionId": qid, "textAnswers": {"answers": [{"value": values[key]}]}}
            for qid, key in connection.definition["mapping"].items()
        },
    }


def workspace(connection):
    return reverse("workflow:google_form", args=[connection.term_id])


def test_copy_retry_deduplicates_and_never_mutates_google(connected):
    connection, _, client = connected
    original = response(connection)
    client.page.return_value = {"responses": [original]}
    assert google_forms.sync(connection, client) == (1, 1)
    assert google_forms.sync(connection, client) == (0, 0)
    assert connection.copies.count() == 1 and connection.term.requests.count() == 1
    row = connection.copies.get()
    assert row.payload == original and row.state == "imported"
    assert row.request.submission.reason == "Please review"
    assert row.request.status == "pending" and row.request.granted_section_id is None
    client.create.assert_not_called()
    client.update.assert_not_called()
    client.publish.assert_not_called()


@pytest.mark.parametrize(
    "major,registrar_major",
    [("CCE", "ECMP"), ("CSE", "ECMP"), ("CSE", "CSE"), ("CSE", ""), ("ECE", "EECE")],
)
@pytest.mark.parametrize("registrar_class", ["JR", "SO"])
@pytest.mark.parametrize("petition", ["Yes", "No"])
def test_native_google_form_waits_for_department_schedule_then_matches_by_student_id(
    connected, client, admin_user, major, registrar_major, registrar_class, petition
):
    from workflow.intake_defaults import default_schema
    from workflow.resis_models import ResisSnapshot

    from .test_department_schedules import source

    connection, _, api = connected
    term = connection.term
    term.setup.form_schema = default_schema()
    term.setup.save()
    ResisSnapshot.objects.create(
        term=term,
        applied=True,
        digest="d" * 64,
        source_updated_at=timezone.now(),
        courses=[
            {
                "crn": "12345",
                "course": "EECE 310",
                "number": "1",
                "title": "Course",
                "meetings": [{"days": "MWF", "start": 540, "end": 590, "room": "A 101"}],
            },
            {
                "crn": "99999",
                "course": "MATH 201",
                "number": "1",
                "title": "Math",
                "meetings": [{"days": "TR", "start": 660, "end": 735, "room": "M 1"}],
            },
        ],
    )
    definition = google_forms.definition(term)
    connection.definition = definition
    connection.definition_digest = google_client.digest(definition)
    connection.save()
    api.get.return_value["items"] = copy.deepcopy(definition["items"])
    values = {
        "student_id": "202500001",
        "course": "EECE 310",
        "error_type": "Capacity",
        "requested_section": next(iter(definition["section_ids"])),
        "major": major,
        "year_level": "JR",
        "request_purpose": "capacity",
        "repeat_status": "first_time",
        "required_this_term": "yes",
        "graduation_term": "this_term",
        "confirmation": "yes",
        "has_petition": petition,
    }
    for key, choices in definition["support_choices"].items():
        if key in values:
            values[key] = next(label for label, value in choices.items() if value == values[key])
    original = {
        "responseId": "native-department-1",
        "createTime": timezone.now().isoformat(),
        "respondentEmail": "native-student@mail.aub.edu",
        "answers": {
            qid: {"textAnswers": {"answers": [{"value": values[key]}]}}
            for qid, key in definition["mapping"].items()
            if key in values
        },
    }
    api.page.return_value = {"responses": [original]}
    assert google_forms.sync(connection, api) == (1, 0)
    saved = connection.copies.get()
    assert "department schedule" in saved.issue
    client.force_login(admin_user)
    # The paginated Google form has non-question page-break items as well as questions.
    assert client.get(workspace(connection)).status_code == 200
    url = reverse("workflow:department_schedules", args=[term.pk])
    raw = source(term, [("202500001", "99999", "RE")])
    raw = raw.replace(b"ECMP", registrar_major.encode())
    raw = raw.replace(b",JR,", f",{registrar_class},".encode())
    client.post(url, {"action": "preview", "file": SimpleUploadedFile("source.csv", raw)})
    preview = client.session[f"department-schedule-preview-{term.pk}"]
    assert not preview["issues"]
    captured = timezone.localtime(timezone.now() - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")
    client.post(url, {"action": "confirm", "token": preview["token"], "captured_at": captured})
    saved.refresh_from_db()
    assert saved.state == "imported", saved.issue
    assert saved.request.student == term.department_schedules.get().student
    assert saved.request.student.major == major
    assert (saved.request.student.class_code, saved.request.student.class_level) == ("E2", 2)
    assert saved.request.has_petition is (petition == "Yes")
    assert saved.payload == original and not saved.request.submission.user
    assert google_forms.sync(connection, api) == (0, 0)
    assert term.requests.count() == 1


def test_interrupted_pagination_keeps_committed_copies_and_retries(connected):
    connection, _, client = connected
    first = response(connection)
    client.page.side_effect = [
        {"responses": [first], "nextPageToken": "next"},
        GoogleError("Retry later"),
    ]
    with pytest.raises(GoogleError):
        google_forms.sync(connection, client)
    assert connection.copies.count() == 1 and connection.term.requests.count() == 1
    connection.refresh_from_db()
    assert connection.last_sync_at is None and connection.last_sync_error
    client.page.side_effect = [
        {"responses": [first], "nextPageToken": "next"},
        {"responses": [response(connection, "response-two")]},
    ]
    assert google_forms.sync(connection, client) == (1, 0)
    assert connection.copies.count() == 2 and connection.term.requests.count() == 1
    assert connection.copies.filter(state="duplicate").exists()
    assert not connection.last_sync_error


def test_google_response_edits_preserve_the_original_request_and_both_versions(connected):
    connection, _, client = connected
    original = response(connection)
    client.page.return_value = {"responses": [original]}
    google_forms.sync(connection, client)
    changed = copy.deepcopy(original)
    qid = next(q for q, key in connection.definition["mapping"].items() if key == "reason")
    changed["answers"][qid]["textAnswers"]["answers"][0]["value"] = "Changed explanation"
    client.page.return_value = {"responses": [changed]}
    assert google_forms.sync(connection, client) == (1, 0)
    assert connection.copies.count() == 2
    assert connection.term.requests.get().submission.reason == "Please review"
    assert "edited after" in connection.copies.first().issue
    assert not google_forms.readiness(connection.term)[0]


def test_resubmitting_a_course_with_changed_answers_requires_review(connected):
    connection, _, client = connected
    client.page.return_value = {"responses": [response(connection)]}
    google_forms.sync(connection, client)
    client.page.return_value = {
        "responses": [response(connection, "new-response", reason="Additional information")]
    }
    assert google_forms.sync(connection, client) == (1, 0)
    assert connection.term.requests.count() == 1 and connection.copies.count() == 2
    assert connection.copies.first().state == "copied"
    assert "different answers" in connection.copies.first().issue
    assert connection.term.requests.get().submission.reason == "Please review"


@pytest.mark.parametrize(
    "verified,email", [(False, "student@example.edu"), (True, "other@example.edu")]
)
def test_unverified_or_unknown_identity_is_copied_without_impersonation(connected, verified, email):
    connection, _, client = connected
    client.get.return_value["settings"]["emailCollectionType"] = (
        "VERIFIED" if verified else "RESPONDER_INPUT"
    )
    client.page.return_value = {"responses": [response(connection, email=email)]}
    assert google_forms.sync(connection, client) == (1, 0)
    assert connection.copies.get().state == "copied"
    assert not connection.term.requests.exists()


def test_staff_can_verify_google_alias_without_changing_existing_account_email(
    client, admin_user, connected
):
    connection, student, api = connected
    api.page.return_value = {"responses": [response(connection, email="alias@gmail.com")]}
    google_forms.sync(connection, api)
    row = connection.copies.get()
    client.force_login(admin_user)
    result = client.post(
        workspace(connection),
        {
            "action": "identity",
            "copy": row.pk,
            "student": connection.term.student_roster.get().pk,
            "evidence": "Confirmed directly against the student's verified account.",
        },
    )
    assert result.status_code == 302
    assert connection.term.requests.count() == 1
    student.refresh_from_db()
    assert student.email == "student@example.edu"


def test_unexpected_google_question_changes_are_retained_for_review(connected):
    connection, _, client = connected
    client.get.return_value["items"][0]["title"] = "Different question"
    client.page.return_value = {"responses": [response(connection)]}
    assert google_forms.sync(connection, client) == (1, 0)
    assert "differ" in connection.copies.get().issue
    assert not connection.term.requests.exists()


def test_late_response_is_kept_but_not_automatically_loaded(connected):
    connection, _, client = connected
    connection.closed_at = timezone.now() - timedelta(minutes=15)
    connection.save()
    client.page.return_value = {"responses": [response(connection)]}
    assert google_forms.sync(connection, client) == (1, 0)
    assert "outside" in connection.copies.get().issue


def test_internal_post_is_disabled_for_google_semesters(client, connected):
    connection, student, _ = connected
    client.force_login(student)
    path = reverse("workflow:student_intake", args=[connection.term_id])
    result = client.post(
        path, {"course": connection.term.sections.get().course_id, "error_type": "capacity"}
    )
    assert result.status_code == 400 and not connection.term.requests.exists()
    assert client.get(path)["Location"] == connection.responder_url


def test_question_updates_refuse_to_rebuild_a_form_with_responses(connected):
    connection, _, client = connected
    client.page.return_value = {"responses": [response(connection)]}
    with pytest.raises(GoogleError, match="responses"):
        google_forms.push(connection, client)
    client.update.assert_not_called()
    client.page.return_value = {"responses": []}
    google_forms.push(connection, client)
    payload = client.update.call_args.args[1]
    assert payload["writeControl"]["requiredRevisionId"] == "rev1"
    assert any(
        "updateSettings" in r
        and r["updateSettings"]["settings"]["emailCollectionType"] == "VERIFIED"
        for r in payload["requests"]
    )


def test_question_sync_preserves_google_student_id_validation(connected):
    from workflow.intake_defaults import default_schema

    connection, _, client = connected
    setup = connection.term.setup
    setup.form_schema = default_schema()
    setup.save()
    current = google_forms.definition(connection.term)
    items = copy.deepcopy(current["items"])
    client.get.return_value["items"] = items
    qid = next(q for q, key in current["mapping"].items() if key == "student_id")
    index = next(
        i
        for i, item in enumerate(items)
        if item.get("questionItem", {}).get("question", {}).get("questionId") == qid
    )
    google_forms.push(connection, client)
    requests = client.update.call_args.args[1]["requests"]
    assert index not in [
        r["deleteItem"]["location"]["index"] for r in requests if "deleteItem" in r
    ]
    assert not any("updateItem" in r for r in requests)
    assert not any(
        r.get("createItem", {}).get("item", {}).get("itemId") == items[index]["itemId"]
        for r in requests
    )


def test_publish_and_close_do_not_delete_responses(connected, admin_user):
    connection, _, client = connected
    google_forms.set_accepting(connection, True, admin_user, client)
    assert Semester.objects.get(term=connection.term).forms_open
    google_forms.set_accepting(connection, False, admin_user, client)
    assert not Semester.objects.get(term=connection.term).forms_open
    assert connection.closed_at
    assert [call.args[1] for call in client.publish.call_args_list] == [True, False]
    client.update.assert_not_called()


def test_google_open_requires_latest_questions_and_courses(connected, admin_user):
    connection, _, client = connected
    connection.definition_digest = "old"
    with pytest.raises(GoogleError, match="latest"):
        google_forms.set_accepting(connection, True, admin_user, client)
    client.publish.assert_not_called()


def test_sync_preflight_copies_survive_a_failed_generation(connected, admin_user, monkeypatch):
    connection, _, client = connected
    client.page.return_value = {"responses": [response(connection, email="unknown@example.edu")]}
    monkeypatch.setattr(google_forms, "Client", lambda account: client)
    with pytest.raises(services.WorkflowError, match="Review copied"):
        services.generate(connection.term, admin_user)
    assert connection.copies.count() == 1
    assert not connection.term.plans.exists()


def test_google_control_pages_and_raw_response_details_are_staff_only(
    client, staff_user, connected
):
    connection, _, _ = connected
    assert client.get(workspace(connection)).status_code == 302
    client.force_login(staff_user)
    assert client.get(workspace(connection)).status_code == 403
    assert client.post(workspace(connection), {"action": "sync"}).status_code == 403
    assert client.get(reverse("workflow:google_settings")).status_code == 403


def test_oauth_state_and_expiry_are_enforced(client, admin_user, monkeypatch):
    client.force_login(admin_user)
    start = client.get(reverse("workflow:google_connect"))
    query = parse_qs(urlparse(start["Location"]).query)
    assert query["code_challenge_method"] == ["S256"]
    assert "test-client-secret" not in start["Location"]
    exchange = Mock()
    monkeypatch.setattr(google_client, "exchange", exchange)
    assert (
        client.get(
            reverse("workflow:google_callback"), {"state": "wrong", "code": "unused"}
        ).status_code
        == 403
    )
    session = client.session
    session["google_forms_oauth"] = {**session["google_forms_oauth"], "at": time.time() - 601}
    session.save()
    assert (
        client.get(
            reverse("workflow:google_callback"), {"state": query["state"][0], "code": "unused"}
        ).status_code
        == 403
    )
    exchange.assert_not_called()


def test_oauth_tokens_stay_in_private_storage_and_callback_cannot_replay(
    client, admin_user, monkeypatch
):
    client.force_login(admin_user)
    client.get(reverse("workflow:google_connect"))
    state = client.session["google_forms_oauth"]["state"]
    monkeypatch.setattr(
        google_client,
        "exchange",
        Mock(
            return_value={
                "scope": " ".join(google_client.SCOPES),
                "access_token": "test-private-access",
                "refresh_token": "test-private-refresh",
                "expires_in": 3600,
            }
        ),
    )
    monkeypatch.setattr(
        google_client,
        "http_json",
        Mock(
            return_value={"sub": "owner-sub", "email": "owner@example.edu", "email_verified": True}
        ),
    )
    response = client.get(
        reverse("workflow:google_callback"), {"state": state, "code": "one-use-code"}
    )
    assert response.status_code == 302
    account = GoogleFormsAccount.objects.get(user=admin_user)
    stored = google_client.read_private(f"account-{account.pk}.json")
    assert stored["refresh_token"] == "test-private-refresh"
    assert "test-private-refresh" not in str(GoogleFormsAccount.objects.values().get(pk=account.pk))
    assert (
        client.get(
            reverse("workflow:google_callback"), {"state": state, "code": "one-use-code"}
        ).status_code
        == 403
    )


def test_invalid_client_json_cannot_redirect_secrets_to_arbitrary_endpoints():
    valid = {
        "web": {
            "client_id": "test.apps.googleusercontent.com",
            "client_secret": "not-real-secret",
            "redirect_uris": ["http://127.0.0.1:8000/workflow/google/callback/"],
            "token_uri": "https://attacker.invalid",
        }
    }
    google_client.upload_configuration(json.dumps(valid).encode())
    assert "token_uri" not in google_client.read_private("client.json")
    assert google_client.TOKEN == "https://oauth2.googleapis.com/token"
    with pytest.raises(GoogleError):
        google_client.valid_id("../../metadata?token=bad")


def test_uncertain_creation_is_not_blindly_repeated(client, admin_user, term, monkeypatch):
    Semester.objects.create(term=term, forms_open=False)
    SemesterSetup.objects.create(term=term, request_types=["capacity"])
    account = GoogleFormsAccount.objects.create(
        user=admin_user, google_subject="owner", email="owner@example.edu"
    )
    connection = GoogleFormConnection.objects.create(term=term, account=account)
    api = Mock(spec=google_client.Client)
    api.create.side_effect = GoogleError("Connection lost")
    monkeypatch.setattr(google_client, "Client", lambda account: api)
    client.force_login(admin_user)
    for _ in range(2):
        assert client.post(workspace(connection), {"action": "create"}).status_code == 200
    assert api.create.call_count == 1
    connection.refresh_from_db()
    assert connection.creation_pending and not connection.form_id


def test_configuration_upload_is_bounded_and_credentials_are_not_echoed(
    client, admin_user, settings
):
    settings.GOOGLE_FORMS_CLIENT_ID = settings.GOOGLE_FORMS_CLIENT_SECRET = ""
    client.force_login(admin_user)
    response = client.post(
        reverse("workflow:google_settings"), {"file": SimpleUploadedFile("bad.json", b"{}")}
    )
    assert response.status_code == 200 and "Web application" in response.content.decode()
    assert not google_client.read_private("client.json")


def test_new_google_account_can_create_a_draft_before_connection_is_assigned(
    client, admin_user, connected
):
    connection, _, _ = connected
    connection.account = None
    connection.form_id = None
    connection.save()
    client.force_login(admin_user)
    html = client.get(workspace(connection)).content.decode()
    assert "Create closed Google draft" in html


def test_google_yes_no_custom_answer_is_converted_to_its_valid_internal_choice(connected):
    connection, _, _ = connected
    definition = copy.deepcopy(connection.definition)
    definition["schema"] = {
        "questions": [{"id": "custom", "label": "Graduating?", "kind": "yes_no", "required": True}]
    }
    definition["mapping"]["extra-q"] = "answer_custom"
    payload = response(connection)
    payload["answers"]["extra-q"] = {"textAnswers": {"answers": [{"value": "No"}]}}
    row = GoogleFormResponse(definition=definition, payload=payload)
    assert google_forms.parsed_answers(row)["answer_custom"] == "no"


def test_oauth_callback_codes_are_redacted_from_http_logs():
    import logging

    from config.logfilters import GoogleOAuthLogFilter

    record = logging.LogRecord(
        "django.server",
        logging.INFO,
        "",
        0,
        '"GET /workflow/google/callback/?state=private-state&code=private-code HTTP/1.1" 302',
        (),
        None,
    )
    GoogleOAuthLogFilter().filter(record)
    assert "private-code" not in record.getMessage()
    assert "private-state" not in record.getMessage()
    assert "[redacted]" in record.getMessage()

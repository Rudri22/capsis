"""Editable templates, no-write previews, dynamic answers and publication boundaries."""

from uuid import uuid4

import pytest
from django.urls import reverse

from core.models import Request, Term
from workflow.intake_schema import CORE_QUESTIONS
from workflow.models import Semester
from workflow.setup_models import SemesterPreset, SemesterSetup

from .test_semester_setup import prepare

pytestmark = pytest.mark.django_db


@pytest.fixture
def draft(term):
    Semester.objects.create(term=term, forms_open=False)
    SemesterSetup.objects.create(
        term=term, intake_provider="internal", request_types=list(Request.ErrorType.values)
    )
    return term


def editor_data(*questions, action="save"):
    data = {
        "action": action,
        "settings-form_title": "Department course requests",
        "settings-instructions": "Choose the registration error you received.",
        "settings-request_types": list(Request.ErrorType.values),
        "settings-template_name": "Student request form",
        "extra-TOTAL_FORMS": str(len(questions)),
        "extra-INITIAL_FORMS": "0",
        "extra-MIN_NUM_FORMS": "0",
        "extra-MAX_NUM_FORMS": "10",
    }
    for key, settings in CORE_QUESTIONS.items():
        for field, value in settings.items():
            if isinstance(value, bool):
                if value:
                    data[f"question_{key}-{field}"] = "on"
            else:
                data[f"question_{key}-{field}"] = value
    for index, q in enumerate(questions):
        for key, value in {"label": "Department question", "kind": "short_text", **q}.items():
            data[f"extra-{index}-{key}"] = value
    return data


def form_url(term):
    return reverse("workflow:form_editor", args=[term.pk])


def intake_url(term):
    return reverse("workflow:student_intake", args=[term.pk])


def open_form(client, user, term):
    client.force_login(user)
    response = client.post(reverse("workflow:semester_setup", args=[term.pk]), {"action": "open"})
    assert response.status_code == 302


def test_template_can_be_designed_before_any_semester(client, admin_user):
    client.force_login(admin_user)
    response = client.get(reverse("workflow:form_template_editor"))
    assert response.status_code == 200
    assert response.context["is_template"]
    assert set(response.context["settings_form"]["request_types"].value()) == set(
        Request.ErrorType.values
    )
    assert not Term.objects.exists() and not SemesterPreset.objects.exists()
    assert "Add question" in response.content.decode()
    assert client.get(reverse("core:home")).status_code == 200


def test_saved_template_copies_questions_without_changing_existing_semesters(client, admin_user):
    client.force_login(admin_user)
    data = editor_data(
        {"label": "Expected graduation term", "kind": "short_text", "required": "on"}
    )
    data["settings-make_usual"] = "on"
    response = client.post(reverse("workflow:form_template_editor"), data)
    assert response.status_code == 302
    preset = SemesterPreset.objects.get()
    assert preset.is_default and preset.request_types == list(Request.ErrorType.values)
    assert preset.form_schema["questions"][0]["label"] == "Expected graduation term"
    response = client.post(
        reverse("workflow:semester_create"),
        {"season": "fall", "year": 2028, "source": f"p:{preset.pk}"},
    )
    assert response.status_code == 302
    term = Term.objects.get(code="202910")
    assert term.setup.form_schema == preset.form_schema
    data["extra-0-label"] = "Updated question"
    client.post(reverse("workflow:form_template_editor") + f"?preset={preset.pk}", data)
    assert (
        SemesterSetup.objects.get(term=term).form_schema["questions"][0]["label"]
        == "Expected graduation term"
    )


def test_preview_never_saves_settings_or_submits_requests(client, admin_user, draft):
    client.force_login(admin_user)
    data = editor_data({"label": "Why this course?", "kind": "long_text"}, action="preview")
    data["question_reason-label"] = "Your explanation"
    response = client.post(form_url(draft), data)
    assert response.status_code == 200
    assert response.context["unsaved_preview"]
    assert response.context["preview"]["form"].fields["reason"].label == "Your explanation"
    assert SemesterSetup.objects.get(term=draft).form_schema == {}
    assert not draft.requests.exists()
    preview = reverse("workflow:form_preview", args=[draft.pk])
    assert client.get(preview).status_code == 200
    assert client.post(preview, {"course": 1}).status_code == 405
    assert not draft.requests.exists()


def test_editor_and_staff_previews_are_permission_checked(client, staff_user, draft):
    assert client.get(form_url(draft)).status_code == 302
    client.force_login(staff_user)
    for path in [
        form_url(draft),
        reverse("workflow:form_preview", args=[draft.pk]),
        reverse("workflow:form_template_editor"),
    ]:
        assert client.get(path).status_code == 403
        assert client.post(path, editor_data()).status_code == 403


def test_required_answers_and_choice_whitelist_are_enforced(client, admin_user, draft):
    student = prepare(draft)
    client.force_login(admin_user)
    data = editor_data(
        {
            "label": "Graduation status",
            "kind": "single_choice",
            "required": "on",
            "options": "Graduating this term\nNot graduating this term",
        }
    )
    data["question_reason-required"] = "on"
    data.pop("question_has_petition-enabled")
    assert client.post(form_url(draft), data).status_code == 302
    setup = SemesterSetup.objects.get(term=draft)
    qid = setup.form_schema["questions"][0]["id"]
    open_form(client, admin_user, draft)
    client.force_login(student)
    request = {
        "course": draft.sections.get().course_id,
        "error_type": "capacity",
        "has_petition": "on",
    }
    response = client.post(intake_url(draft), request)
    assert "reason" in response.context["form"].errors
    assert "answer_" + qid in response.context["form"].errors
    client.post(
        intake_url(draft), {**request, "reason": "Needed", "answer_" + qid: "Forged choice"}
    )
    assert not draft.requests.exists()
    response = client.post(
        intake_url(draft), {**request, "reason": "Needed", "answer_" + qid: "Graduating this term"}
    )
    assert response.status_code == 302
    submission = draft.requests.get().submission
    assert not submission.request.has_petition
    assert submission.answers[0]["value"] == "Graduating this term"
    assert submission.answers[0]["label"] == "Graduation status"
    client.force_login(admin_user)
    html = client.get(
        reverse("workflow:request", args=[submission.request_id]) + f"?term={draft.pk}"
    ).content.decode()
    assert "Graduation status" in html and "Graduating this term" in html


@pytest.mark.parametrize(
    "kind,options,answer",
    [
        ("short_text", "", "One line"),
        ("long_text", "", "Several\nlines"),
        ("single_choice", "A\nB", "B"),
        ("multiple_choice", "A\nB\nC", ["A", "C"]),
        ("yes_no", "", "no"),
    ],
)
def test_all_custom_answer_formats_persist(client, admin_user, draft, kind, options, answer):
    student = prepare(draft)
    client.force_login(admin_user)
    assert (
        client.post(
            form_url(draft),
            editor_data(
                {"label": "Extra question", "kind": kind, "options": options, "required": "on"}
            ),
        ).status_code
        == 302
    )
    q = SemesterSetup.objects.get(term=draft).form_schema["questions"][0]
    open_form(client, admin_user, draft)
    client.force_login(student)
    response = client.post(
        intake_url(draft),
        {
            "course": draft.sections.get().course_id,
            "error_type": "capacity",
            "answer_" + q["id"]: answer,
        },
    )
    assert response.status_code == 302
    assert draft.requests.get().submission.answers[0]["value"] == answer


def test_core_identity_and_request_contract_cannot_be_removed(client, admin_user, draft):
    client.force_login(admin_user)
    data = editor_data()
    for key in ("course", "error_type"):
        data.pop(f"question_{key}-enabled")
        data.pop(f"question_{key}-required")
    assert client.post(form_url(draft), data).status_code == 302
    for key in ("course", "error_type"):
        config = SemesterSetup.objects.get(term=draft).form_schema["fields"][key]
        assert config["enabled"] and config["required"]


@pytest.mark.parametrize(
    "questions",
    [
        [{"kind": "single_choice", "options": "A\na"}],
        [{"kind": "multiple_choice", "options": "A"}],
        [{"question_id": str(uuid4()), "kind": "unsupported"}],
        [{"label": "Question"}] * 11,
    ],
)
def test_invalid_question_schema_is_rejected(client, admin_user, draft, questions):
    client.force_login(admin_user)
    response = client.post(form_url(draft), editor_data(*questions))
    assert response.status_code == 200
    assert SemesterSetup.objects.get(term=draft).form_schema == {}


def test_editing_open_form_is_blocked(client, admin_user, draft):
    prepare(draft)
    client.force_login(admin_user)
    open_form(client, admin_user, draft)
    response = client.post(form_url(draft), editor_data({"label": "Late question"}))
    assert "Close the student form" in response.content.decode()
    assert SemesterSetup.objects.get(term=draft).form_schema == {}


def test_question_help_and_choices_are_rendered_as_text(client, admin_user, draft):
    client.force_login(admin_user)
    data = editor_data(
        {"label": "<script>alert(1)</script>", "help_text": "<img src=x onerror=alert(1)>"}
    )
    data["question_reason-help_text"] = "<img src=x onerror=alert(2)>"
    assert client.post(form_url(draft), data).status_code == 302
    html = client.get(reverse("workflow:form_preview", args=[draft.pk])).content.decode()
    assert "<script>alert(1)</script>" not in html
    assert "<img src=x" not in html
    assert "&lt;script&gt;" in html and "&lt;img" in html

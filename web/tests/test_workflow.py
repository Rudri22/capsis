"""Synthetic workflow acceptance: shared constraints, consent and enrollment evidence."""

from datetime import timedelta
from io import BytesIO
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook

from core.models import Course, Request, Section, Student, Term
from workflow import communications, enrollment, services
from workflow.models import (
    Audit,
    CourseSeatBudget,
    EnrollmentBatch,
    Meeting,
    ReviewFacts,
    Semester,
    StudentAccess,
    Verification,
    VerificationEvent,
)

pytestmark = pytest.mark.django_db


def test_replay_decision_preview_is_local_read_only(client, a_request, admin_user, settings):
    client.force_login(admin_user)
    term = a_request.term
    params = {"term": term.pk, "preview": "1"}
    solutions = reverse("workflow:solutions")
    settings.DEBUG = True
    assert client.get(solutions, params).status_code == 404
    Audit.objects.create(term=term, actor=admin_user, action="historical_requests_replayed")
    preview = client.get(solutions, params)
    assert preview.status_code == 200
    assert b"No verified schedule is linked to this request." in preview.content
    assert b"Approve remaining valid plan" not in preview.content
    assert not term.plans.exists()
    settings.DEBUG = False
    assert client.get(solutions, params).status_code == 404


def test_cse_restriction_is_checked_during_generation_and_approval(ready, admin_user):
    from workflow.models import SectionRestriction

    ready.student.major = "CSE"
    ready.student.save(update_fields=["major"])
    SectionRestriction.objects.create(
        section=ready.requested_section, allowed_majors=["CCE", "ECE"]
    )
    plan = services.generate(ready.term, admin_user)
    item = plan.items.get()
    assert item.section_id != ready.requested_section_id
    item.section = ready.requested_section
    item.save(update_fields=["section"])
    errors = services.revalidate(plan)[item.pk]
    assert any("restricted to majors" in error for error in errors)
    with pytest.raises(services.WorkflowError):
        services.approve(plan, admin_user)


def test_major_exception_needs_explicit_approval_not_petition_or_generic_eligibility(
    ready, admin_user
):
    from workflow.models import SectionRestriction

    ready.student.major = "CSE"
    ready.student.save(update_fields=["major"])
    ready.has_petition = True
    ready.save(update_fields=["has_petition"])
    for section in ready.term.sections.all():
        SectionRestriction.objects.create(section=section, allowed_majors=["CCE"])
    # ready already has a generic staff eligibility confirmation.
    assert services.generate(ready.term, admin_user).items.get().section is None
    facts = ready.facts
    facts.major_exception_approved = True
    facts.save(update_fields=["major_exception_approved"])
    plan = services.generate(ready.term, admin_user)
    assert plan.items.get().section_id == ready.requested_section_id
    services.approve(plan, admin_user)


def test_major_restriction_settings_preserve_codes_and_invalidate_plans(ready, admin_user, client):
    plan = services.generate(ready.term, admin_user)
    client.force_login(admin_user)
    response = client.post(
        reverse("workflow:section_data") + f"?term={ready.term_id}",
        {
            "action": "restriction",
            "section": ready.requested_section_id,
            "allowed_majors": "CSE, CCE",
            "reason": "Synthetic department restriction",
        },
    )
    assert response.status_code == 302
    ready.requested_section.refresh_from_db()
    assert ready.requested_section.workflow_restriction.allowed_majors == ["CSE", "CCE"]
    assert services.source_digest(ready.term) != plan.input_digest


@pytest.fixture
def ready(a_request, admin_user, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    settings.WORKFLOW_EMAIL_ENABLED = True
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    # Both alternatives have a departmental reserve, separate from registration seats.
    for section in a_request.term.sections.all():
        if section.room_capacity == section.capacity:
            section.room_capacity = section.capacity + 5
            section.save(update_fields=["room_capacity"])
    for course in Course.objects.filter(sections__term=a_request.term).distinct():
        CourseSeatBudget.objects.create(term=a_request.term, course=course, seats=100)
    Semester.objects.create(
        term=a_request.term,
        forms_open=False,
        enrollment_complete=True,
        resource_reviewed=True,
        evidence="Synthetic verified baseline",
    )
    ReviewFacts.objects.create(
        request=a_request,
        eligibility_verified=True,
        eligible=True,
        evidence="Synthetic prerequisite, priority and credit review",
    )
    return a_request


@pytest.fixture
def approved(ready, admin_user):
    plan = services.generate(ready.term, admin_user)
    services.approve(plan, admin_user)
    return plan.items.get()


def student_access(item, django_user_model):
    user = django_user_model.objects.create_user(
        "synthetic-student", "student@example.invalid", "Synthetic-password-123"
    )
    StudentAccess.objects.create(user=user, student=item.request.student)
    return user


def test_outlook_draft_uses_reviewed_outcome_without_sending(
    client, admin_user, approved, django_user_model, sections
):
    user = student_access(approved, django_user_model)
    user.first_name = "Test Student"
    user.save(update_fields=["first_name"])
    client.force_login(admin_user)
    path = reverse("workflow:request", args=[approved.request_id])
    params = {"term": approved.plan.term_id, "drawer": "1"}
    page = client.get(path, params)
    draft = page.context["email_draft"]
    url = urlsplit(draft["outlook_url"])
    values = parse_qs(url.query)
    assert url.netloc == "outlook.office.com" and url.path == "/mail/deeplink/compose"
    assert values == {"subject": [draft["subject"]]}
    requested = f"Requested CRN: {approved.request.requested_section.crn}"
    assert requested in draft["body"] and "has been accepted" in draft["body"]
    assert f"CRN {approved.section.crn}" in draft["body"]
    assert "Dear Test Student" in draft["body"]
    assert "Beyond the above suggestions, the ECE department will not consider" in draft["body"]
    assert "Please check RESIS" not in draft["body"]

    assert draft["recipient"] == user.email and user.email.encode() in page.content
    assert b"Copy formatted message" in page.content
    assert b"/static/images/ece-email-signature.png" in page.content
    assert b"https://www.aub.edu.lb/ece" in page.content
    assert b"aub-email-seal.png" in page.content
    assert b"Download Outlook draft" not in page.content

    approved.section = sections[1]
    approved.outcome = approved.Outcome.ALTERNATIVE
    approved.save(update_fields=["section", "outcome"])
    alternative = client.get(path, params).context["email_draft"]
    offer = f"We can offer you a seat in section {sections[1].number}, CRN {sections[1].crn}."
    assert offer in alternative["message"]
    assert offer in alternative["body"]

    approved.approval = approved.Approval.REJECTED
    approved.save(update_fields=["approval"])
    declined = client.get(path, params).context["email_draft"]
    assert "has been rejected" in declined["body"]
    assert "CRN" not in declined["body"]
    assert "CRN" not in declined["message"]
    assert "Approved section:" not in declined["body"]
    assert "Beyond the above suggestions" not in declined["body"]
    approved.approval = approved.Approval.PENDING
    approved.save(update_fields=["approval"])
    assert client.get(path, params).context["email_draft"] is None
    assert not getattr(mail, "outbox", [])


def test_outlook_draft_requires_a_verified_form_email(approved):
    from workflow.google_intake_models import GoogleIntakeConnection, GoogleIntakeResponse

    a_request = approved.request
    connection = GoogleIntakeConnection.objects.create(term=a_request.term)
    response = GoogleIntakeResponse.objects.create(
        connection=connection,
        request=a_request,
        response_id="synthetic-response",
        digest="synthetic",
        payload={},
        state="imported",
        respondent_email="student@example.invalid",
    )
    unverified = communications.request_email_draft(a_request, approved)
    assert not unverified["recipient"] and "to" not in parse_qs(
        urlsplit(unverified["outlook_url"]).query
    )
    response.email_verified = True
    response.save(update_fields=["email_verified"])
    draft = communications.request_email_draft(a_request, approved)
    assert draft["recipient"] == "student@example.invalid"
    assert parse_qs(urlsplit(draft["outlook_url"]).query) == {"subject": [draft["subject"]]}
    assert "has been accepted" in draft["body"]
    sample = communications.request_email_draft(a_request, None, walkthrough=True, review=False)
    assert not sample["recipient"] and "has been rejected" in sample["body"]
    assert "CRN" not in sample["body"]
    assert "to" not in parse_qs(urlsplit(sample["outlook_url"]).query)
    assert "Dear [ Student's name ]," in sample["body"]


def csv_file(student, crn):
    return SimpleUploadedFile("synthetic.csv", f"student,crn\n{student},{crn}\n".encode())


def test_semester_dashboard_is_scoped_without_invented_outcomes(client, admin_user, a_request):
    other = Term.objects.create(code="209910", name="Other synthetic", term_type="fall")
    client.force_login(admin_user)
    response = client.get(reverse("workflow:dashboard"), {"term": a_request.term_id})
    assert response.context["count"] == response.context["students"] == 1
    assert response.context["cards"] == []
    assert response.context["phase"] == "Forms open"
    assert b"Students" in response.content
    assert b">Capacity Requests</a>" not in response.content
    assert b"Registration Tracking" not in response.content
    assert b">Solutions</a>" not in response.content
    assert client.session["selected_term"] == a_request.term_id
    assert client.get(reverse("workflow:dashboard"), {"term": other.pk}).context["count"] == 0


def test_forms_must_close_and_missing_evidence_blocks_approval(a_request, admin_user):
    CourseSeatBudget.objects.create(term=a_request.term, course=a_request.course, seats=10)
    Semester.objects.create(term=a_request.term)
    with pytest.raises(services.WorkflowError, match="Close"):
        services.generate(a_request.term, admin_user)
    setup = a_request.term.workflow
    setup.forms_open = False
    setup.save()
    plan = services.generate(a_request.term, admin_user)
    with pytest.raises(services.WorkflowError, match="validation"):
        services.approve(plan, admin_user)
    assert plan.items.get().approval == "pending"


def test_global_capacity_priorities_and_original_proposal(ready, sections, admin_user):
    sections[0].capacity = 1
    sections[0].room_capacity = 1
    sections[0].save()
    sections[1].capacity = 0
    sections[1].room_capacity = 0
    sections[1].save()
    other = Student.objects.create(pseudonym="S-other", major="CCE", class_code="E4", class_level=4)
    req = Request.objects.create(
        term=ready.term,
        student=other,
        course=ready.course,
        requested_section=sections[0],
        error_type="capacity",
        submitted_at=ready.submitted_at,
    )
    ReviewFacts.objects.create(
        request=req,
        priority=100,
        eligibility_verified=True,
        eligible=True,
        evidence="Synthetic graduation priority",
    )
    plan = services.generate(ready.term, admin_user)
    assert plan.items.filter(section=sections[0]).count() == 1
    assert plan.items.get(request=req).outcome == "accepted"
    item = plan.items.get(request=ready)
    assert item.outcome == "cannot" and item.original["section"] is None


def test_one_students_multiple_requests_do_not_clash(ready, sections, admin_user):
    course = Course.objects.create(code="EECE 430", title="Synthetic", level=400)
    CourseSeatBudget.objects.create(term=ready.term, course=course, seats=1)
    conflicting = Section.objects.create(
        term=ready.term,
        course=course,
        number="1",
        crn="30001",
        days="MWF",
        start_minute=540,
        end_minute=590,
        capacity=10,
        room_capacity=11,
    )
    second = Request.objects.create(
        term=ready.term,
        student=ready.student,
        course=course,
        requested_section=conflicting,
        error_type="capacity",
        submitted_at=ready.submitted_at,
    )
    ReviewFacts.objects.create(
        request=second, eligibility_verified=True, eligible=True, evidence="Synthetic"
    )
    plan = services.generate(ready.term, admin_user)
    placements = list(plan.items.exclude(section=None).select_related("section"))
    assert len(placements) == 2  # first request moves to its nonclashing TR alternative
    assert not services.overlaps(placements[0].section, placements[1].section)


def test_all_meetings_including_labs_are_checked(ready, sections, admin_user):
    course = Course.objects.create(code="EECE 330", title="Synthetic", level=300)
    current = Section.objects.create(
        term=ready.term,
        course=course,
        number="1",
        crn="30002",
        days="S",
        start_minute=900,
        end_minute=950,
        capacity=10,
        room_capacity=10,
    )
    Meeting.objects.create(
        section=current, kind="lecture", days="S", start_minute=900, end_minute=950
    )
    Meeting.objects.create(
        section=current, kind="lab", days="MWF", start_minute=540, end_minute=590
    )
    ready.student.current_sections.add(current)
    plan = services.generate(ready.term, admin_user)
    assert plan.items.get().section_id == sections[1].pk


def test_conditional_requires_recorded_drop_and_graduation_review(ready, sections, admin_user):
    course = Course.objects.create(code="EECE 999", title="Synthetic elective", level=400)
    current = Section.objects.create(
        term=ready.term,
        course=course,
        number="1",
        crn="30003",
        days="MTWRF",
        start_minute=480,
        end_minute=800,
        capacity=10,
        room_capacity=10,
    )
    ready.student.current_sections.add(current)
    facts = ready.facts
    facts.drop_section = current
    facts.graduation_checked = True
    facts.save()
    plan = services.generate(ready.term, admin_user)
    item = plan.items.get()
    assert item.outcome == "conditional" and item.drop_section_id == current.pk
    assert not item.validation_errors
    services.approve(plan, admin_user)


def test_manual_revision_invalidates_offers_and_retains_original(
    approved, admin_user, django_user_model, sections
):
    user = student_access(approved, django_user_model)
    communications.prepare(approved.plan, admin_user)
    offer = approved.offers.get()
    token = communications.token_for(offer)
    original = approved.original.copy()
    services.revise(
        approved,
        admin_user,
        sections[1],
        None,
        "alternative",
        "Synthetic evidence",
        20,
        True,
        False,
    )
    approved.refresh_from_db()
    assert approved.original == original and approved.approval == "pending"
    with pytest.raises(services.WorkflowError, match="changed|withdrawn"):
        communications.load_offer(token, user)
    assert Audit.objects.filter(action="revise_plan").exists()


def test_changed_source_invalidates_approval_and_offer(approved, admin_user, django_user_model):
    user = student_access(approved, django_user_model)
    communications.prepare(approved.plan, admin_user)
    token = communications.token_for(approved.offers.get())
    approved.section.capacity = 0
    approved.section.save()
    with pytest.raises(services.WorkflowError, match="validation"):
        services.approve(approved.plan, admin_user)
    with pytest.raises(services.WorkflowError, match="data changed"):
        communications.load_offer(token, user)


def test_email_review_delivery_and_authenticated_reply(
    approved, admin_user, django_user_model, client
):
    user = student_access(approved, django_user_model)
    communications.prepare(approved.plan, admin_user)
    assert not hasattr(mail, "outbox") or not mail.outbox
    assert communications.send_batch(approved.plan, admin_user, "https://example.invalid") == (1, 0)
    offer = approved.offers.get()
    assert offer.delivery == "sent" and len(mail.outbox) == 1
    assert "not a seat reservation" in mail.outbox[0].body
    token = communications.token_for(offer)
    route = reverse("workflow:offer", args=[token])
    assert client.get(route).status_code == 302
    client.force_login(admin_user)
    assert client.get(route).status_code == 400  # forwarded link cannot authorize the wrong account
    client.force_login(user)
    assert client.get(route).status_code == 200
    assert client.post(route, {"reply": "accepted"}).status_code == 200
    offer.refresh_from_db()
    assert offer.reply == "accepted"
    assert not approved.request.student.current_sections.exists()  # no automatic registration
    assert client.post(route, {"reply": "declined"}).status_code == 400


def test_expired_and_tampered_links_cannot_record_response(approved, admin_user, django_user_model):
    user = student_access(approved, django_user_model)
    communications.prepare(approved.plan, admin_user)
    offer = approved.offers.get()
    token = communications.token_for(offer)
    offer.expires_at = timezone.now() - timedelta(seconds=1)
    offer.save()
    with pytest.raises(services.WorkflowError):
        communications.respond(token, user, "accepted")
    with pytest.raises(services.WorkflowError):
        communications.load_offer(token + "broken", user)


def test_failed_email_is_retained_and_retry_is_explicit(approved, admin_user, django_user_model):
    student_access(approved, django_user_model)
    communications.prepare(approved.plan, admin_user)
    with patch("workflow.communications.send_mail", side_effect=RuntimeError("synthetic")):
        assert communications.send_batch(approved.plan, admin_user, "https://example.invalid") == (
            0,
            1,
        )
    assert approved.offers.get().delivery == "failed"
    assert communications.send_batch(approved.plan, admin_user, "https://example.invalid") == (1, 0)
    assert communications.send_batch(approved.plan, admin_user, "https://example.invalid") == (0, 0)


def test_import_preview_does_not_change_status_or_send_and_confirmation_is_idempotent(
    approved, admin_user
):
    batch = enrollment.preview(
        approved.plan.term,
        admin_user,
        csv_file(approved.request.student.pseudonym, approved.section.crn),
        True,
    )
    assert not Verification.objects.exists()
    assert not hasattr(mail, "outbox") or not mail.outbox
    enrollment.confirm(batch, admin_user)
    assert Verification.objects.get(item=approved).status == "resolved"
    assert VerificationEvent.objects.count() == 1
    enrollment.confirm(batch, admin_user)
    assert VerificationEvent.objects.count() == 1
    repeat = enrollment.preview(
        approved.plan.term,
        admin_user,
        csv_file(approved.request.student.pseudonym, approved.section.crn),
        True,
    )
    assert any("exact file" in warning for warning in repeat.warnings)


def test_partial_absence_preserves_resolution_and_contradiction_keeps_history(
    approved, admin_user, sections
):
    term = approved.plan.term
    student = approved.request.student.pseudonym
    enrollment.confirm(
        enrollment.preview(term, admin_user, csv_file(student, approved.section.crn), True),
        admin_user,
    )
    partial = enrollment.preview(term, admin_user, csv_file(student, ""), False)
    enrollment.confirm(partial, admin_user)
    assert Verification.objects.get(item=approved).status == "resolved"
    contradiction = enrollment.preview(term, admin_user, csv_file(student, sections[1].crn), True)
    enrollment.confirm(contradiction, admin_user)
    assert Verification.objects.get(item=approved).status == "needs_review"
    assert VerificationEvent.objects.filter(
        item=approved, previous="resolved", current="needs_review"
    ).exists()


@pytest.mark.parametrize(
    "content",
    [
        b"wrong,columns\na,b\n",
        b"student,crn\nRAW-ID,21301\n",
        b"student,crn\nS-0000demo,21301\nS-0000demo,21301\n",
    ],
)
def test_bad_imports_never_create_a_batch(approved, admin_user, content):
    with pytest.raises(services.WorkflowError):
        enrollment.preview(
            approved.plan.term, admin_user, SimpleUploadedFile("bad.csv", content), True
        )
    assert not EnrollmentBatch.objects.exists()


def test_excel_preview_and_uploader_confirmation(approved, admin_user, staff_user):
    book = Workbook()
    book.active.append(["student", "crn"])
    book.active.append([approved.request.student.pseudonym, approved.section.crn])
    stream = BytesIO()
    book.save(stream)
    batch = enrollment.preview(
        approved.plan.term,
        admin_user,
        SimpleUploadedFile("synthetic.xlsx", stream.getvalue()),
        True,
    )
    with pytest.raises(services.WorkflowError, match="uploader"):
        enrollment.confirm(batch, staff_user)
    assert batch.row_count == 1


def test_workflow_pages_and_server_permissions(client, admin_user, staff_user, ready):
    term = ready.term
    for name in ("dashboard", "requests", "solutions", "tracking", "emails", "settings"):
        route = reverse("workflow:" + name)
        assert client.get(route, {"term": term.pk}).status_code == 302
        client.force_login(admin_user)
        response = client.get(route, {"term": term.pk})
        assert response.status_code == 200, name
        client.logout()
    client.force_login(staff_user)
    route = reverse("workflow:action") + f"?term={term.pk}"
    assert client.post(route, {"action": "generate"}).status_code == 403
    assert client.get(reverse("workflow:settings"), {"term": term.pk}).status_code == 403
    assert client.post(reverse("workflow:enrollment_upload"), {}).status_code == 403


def test_request_drawer_keeps_filter_neighbors_and_does_not_leak_terms(client, admin_user, ready):
    client.force_login(admin_user)
    route = reverse("workflow:request", args=[ready.pk])
    response = client.get(route, {"term": ready.term_id, "drawer": "1", "q": "NO-MATCH"})
    assert response.status_code == 200 and response.context["next"] is None
    assert b"Current Timetable" in response.content
    other = Term.objects.create(code="209910", name="Other synthetic", term_type="fall")
    assert client.get(route, {"term": other.pk}).status_code == 404


@pytest.mark.parametrize("kind", ["csv", "xlsx"])
def test_export_separates_original_coordinator_and_actual_states(
    client, admin_user, approved, kind
):
    client.force_login(admin_user)
    response = client.get(
        reverse("workflow:export"), {"term": approved.plan.term_id, "format": kind}
    )
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    assert response["Content-Disposition"].endswith(f'.{kind}"')


def test_ineligible_request_cannot_receive_placement(ready, admin_user, sections):
    facts = ready.facts
    facts.eligible = False
    facts.save()
    plan = services.generate(ready.term, admin_user)
    item = plan.items.get()
    assert item.outcome == "cannot" and item.section_id is None
    assert "eligibility" in item.reason
    services.approve(plan, admin_user)
    services.revise(
        item,
        admin_user,
        sections[0],
        None,
        "accepted",
        "Synthetic ineligibility evidence",
        0,
        True,
        False,
        False,
    )
    with pytest.raises(services.WorkflowError, match="validation"):
        services.approve(plan, admin_user)


def test_preview_cannot_confirm_against_revised_plan(approved, admin_user):
    batch = enrollment.preview(
        approved.plan.term,
        admin_user,
        csv_file(approved.request.student.pseudonym, approved.section.crn),
        True,
    )
    services.revise(
        approved,
        admin_user,
        approved.section,
        None,
        "accepted",
        "Synthetic unchanged placement reviewed",
        0,
        True,
        False,
        True,
    )
    services.approve(approved.plan, admin_user)
    with pytest.raises(services.WorkflowError, match="changed after this preview"):
        enrollment.confirm(batch, admin_user)
    assert not VerificationEvent.objects.exists()


def test_confirmed_import_page_retains_comparison_history(client, approved, admin_user):
    batch = enrollment.preview(
        approved.plan.term,
        admin_user,
        csv_file(approved.request.student.pseudonym, approved.section.crn),
        True,
    )
    enrollment.confirm(batch, admin_user)
    services.verification_change(approved, "needs_attention", {"synthetic": True})
    client.force_login(admin_user)
    response = client.get(reverse("workflow:batch", args=[batch.pk]))
    assert response.context["changes"][0]["after"] == "Resolved"
    assert Verification.objects.get(item=approved).status == "needs_review"


def test_revision_reopens_registration_review(approved, admin_user):
    services.verification_change(approved, "resolved", {"synthetic": True})
    services.revise(
        approved,
        admin_user,
        approved.section,
        None,
        "accepted",
        "Synthetic revised evidence",
        0,
        True,
        False,
        True,
    )
    assert Verification.objects.get(item=approved).status == "needs_review"
    event = VerificationEvent.objects.filter(item=approved).latest("pk")
    assert event.previous == "resolved"


def test_unissued_offer_cannot_be_accepted(approved, admin_user, django_user_model):
    user = student_access(approved, django_user_model)
    communications.prepare(approved.plan, admin_user)
    token = communications.token_for(approved.offers.get())
    with pytest.raises(services.WorkflowError, match="not been issued"):
        communications.respond(token, user, "accepted")


def test_email_queue_requires_explicit_review(client, approved, admin_user, django_user_model):
    student_access(approved, django_user_model)
    communications.prepare(approved.plan, admin_user)
    client.force_login(admin_user)
    route = reverse("workflow:email_action") + "?term=" + str(approved.plan.term_id)
    with patch("workflow.views.deliver_offers.delay") as queue:
        client.post(route, {"action": "send"})
        queue.assert_not_called()
        client.post(route, {"action": "send", "confirmed": "yes"})
        queue.assert_called_once()


def test_changed_constraints_block_enrollment_confirmation(approved, admin_user):
    batch = enrollment.preview(
        approved.plan.term,
        admin_user,
        csv_file(approved.request.student.pseudonym, approved.section.crn),
        True,
    )
    approved.section.capacity = 0
    approved.section.save()
    with pytest.raises(services.WorkflowError, match="Revalidate"):
        enrollment.confirm(batch, admin_user)
    assert not Verification.objects.exists()


def test_drawer_targets_survive_fragment_navigation(client, approved, admin_user):
    client.force_login(admin_user)
    route = (
        reverse("workflow:requests")
        + "?term="
        + str(approved.plan.term_id)
        + "&course="
        + approved.request.course.code
    )
    content = client.get(route).content.decode()
    assert 'hx-target="#request-drawer-content" hx-swap="innerHTML"' in content
    route = reverse("workflow:request", args=[approved.request_id])
    detail = client.get(route, {"term": approved.plan.term_id, "drawer": "1"})
    assert 'hx-target="#request-drawer-content" hx-swap="innerHTML"' in detail.content.decode()


def test_section_readiness_uses_loaded_checks_not_manual_flags(client, ready, admin_user):
    setup = ready.term.workflow
    setup.enrollment_complete = setup.resource_reviewed = False
    setup.save()
    client.force_login(admin_user)
    response = client.get(reverse("workflow:dashboard"), {"term": ready.term_id})
    assert all(check["ready"] for check in response.context["readiness_checks"])
    plan = services.generate(ready.term, admin_user)
    services.approve(plan, admin_user)
    ready.requested_section.capacity = None
    ready.requested_section.save()
    response = client.get(reverse("workflow:dashboard"), {"term": ready.term_id})
    assert not response.context["readiness_checks"][-1]["ready"]
    assert b"needs confirmation" not in response.content


def correction_file(section, capacity="12"):
    from core.imports import HEADERS

    header = ",".join(HEADERS["sections"])
    row = [
        section.term.code,
        section.course.code,
        section.crn,
        section.number,
        "MWF",
        "09:00",
        "09:50",
        capacity,
        "45",
        "Synthetic Instructor",
    ]
    return SimpleUploadedFile("corrections.csv", (header + "\n" + ",".join(row) + "\n").encode())


def test_section_corrections_preview_confirm_and_stale_guard(client, ready, admin_user):
    client.force_login(admin_user)
    section = ready.requested_section
    route = reverse("workflow:section_data") + "?term=" + str(ready.term_id)
    original = section.capacity
    response = client.post(route, {"action": "preview", "file": correction_file(section)})
    section.refresh_from_db()
    assert section.capacity == original
    token = response.context["preview"]["token"]
    assert client.post(route, {"action": "confirm", "token": token}).status_code == 302
    section.refresh_from_db()
    assert section.capacity == 12
    assert Audit.objects.filter(action="correct_section_data").exists()
    response = client.post(route, {"action": "preview", "file": correction_file(section, "13")})
    token = response.context["preview"]["token"]
    section.capacity = 11
    section.save()
    response = client.post(route, {"action": "confirm", "token": token})
    assert "Data changed" in response.context["error"]
    section.refresh_from_db()
    assert section.capacity == 11


def test_section_corrections_reject_unknown_or_inconsistent_rows(client, ready, admin_user):
    client.force_login(admin_user)
    route = reverse("workflow:section_data") + "?term=" + str(ready.term_id)
    response = client.post(
        route, {"action": "preview", "file": correction_file(ready.requested_section, "99")}
    )
    assert response.context["rows"][0]["errors"]
    assert response.context["preview"] is None
    assert not Audit.objects.filter(action="correct_section_data").exists()


def test_section_restrictions_are_enforced_and_withdraw_stale_links(ready, admin_user, sections):
    from workflow.models import SectionRestriction

    SectionRestriction.objects.create(
        section=sections[0], no_additional_students=True, reason="Synthetic department restriction"
    )
    plan = services.generate(ready.term, admin_user)
    assert plan.items.get().section_id == sections[1].pk
    item = plan.items.get()
    services.revise(
        item, admin_user, sections[0], None, "accepted", "Synthetic evidence", 0, True, False, True
    )
    with pytest.raises(services.WorkflowError, match="validation"):
        services.approve(plan, admin_user)


@pytest.mark.parametrize("extension", ["csv", "xlsx"])
def test_section_template_and_workspace_permissions(
    client, ready, admin_user, staff_user, extension
):
    route = reverse("workflow:section_template", args=[extension]) + "?term=" + str(ready.term_id)
    client.force_login(staff_user)
    assert client.get(route).status_code == 403
    assert client.post(reverse("workflow:section_data"), {"term": ready.term_id}).status_code == 403
    client.force_login(admin_user)
    response = client.get(route)
    assert response.status_code == 200
    assert "section-corrections" in response["Content-Disposition"]


def test_department_reserve_is_automatic_and_decreases_on_approval(ready, admin_user, sections):
    first, second = sections
    first.capacity, first.room_capacity = 40, 50
    first.save()
    second.room_capacity = second.capacity
    second.save()
    # Physical vacancies include unfilled published seats.
    for index in range(2):
        student = Student.objects.create(
            pseudonym=f"S-base-{index}", major="CCE", class_code="E3", class_level=3
        )
        student.current_sections.add(first)
    for index in range(2):
        student = Student.objects.create(
            pseudonym=f"S-new-{index}", major="CCE", class_code="E3", class_level=3
        )
        request = Request.objects.create(
            term=ready.term,
            student=student,
            course=ready.course,
            requested_section=first,
            error_type="capacity",
            submitted_at=ready.submitted_at,
        )
        ReviewFacts.objects.create(
            request=request,
            eligibility_verified=True,
            eligible=True,
            evidence="Synthetic verified eligibility",
        )
    before = services.seat_balances(ready.term)[first.pk]
    assert before["reserve_total"] == before["reserve_remaining"] == 48
    plan = services.generate(ready.term, admin_user)
    assert plan.items.filter(section=first).count() == 3
    services.approve(plan, admin_user)
    after = services.seat_balances(ready.term)[first.pk]
    assert after["reserve_used"] == 3 and after["reserve_remaining"] == 45
    first.refresh_from_db()
    assert first.capacity == 40 and first.room_capacity == 50
    services.reject(plan.items.first(), admin_user, "Synthetic withdrawal")
    assert services.seat_balances(ready.term)[first.pk]["reserve_remaining"] == 46


def test_retired_extra_authorization_does_not_control_reserve(ready):
    from workflow.models import SectionRestriction

    section = ready.requested_section
    section.capacity, section.room_capacity = 40, 60
    section.save()
    rule = SectionRestriction.objects.create(section=section, additional_seats=0)
    assert services.seat_balances(ready.term)[section.pk]["reserve_remaining"] == 60
    rule.additional_seats = 32767
    rule.save()
    assert services.seat_balances(ready.term)[section.pk]["reserve_remaining"] == 60


def test_baseline_enrollment_above_registration_limit_uses_reserve_once(ready, admin_user):
    section = ready.requested_section
    section.capacity, section.room_capacity = 1, 3
    section.save()
    extra = Student.objects.create(
        pseudonym="S-baseline-extra", major="CCE", class_code="E3", class_level=3
    )
    section.enrolled_students.add(ready.student, extra)
    balance = services.seat_balances(ready.term)[section.pk]
    assert balance["reserve_total"] == 1
    assert balance["reserve_used"] == 0 and balance["reserve_remaining"] == 1
    plan = services.generate(ready.term, admin_user)
    services.approve(plan, admin_user)
    assert services.seat_balances(ready.term)[section.pk]["reserve_used"] == 0


def test_dashboard_close_forms_reveals_find_solution(client, a_request, admin_user):
    CourseSeatBudget.objects.create(term=a_request.term, course=a_request.course, seats=10)
    client.force_login(admin_user)
    dashboard = reverse("workflow:dashboard") + "?term=" + str(a_request.term_id)
    response = client.get(dashboard)
    assert b">Close forms</button>" in response.content
    assert not response.context["can_generate"]
    assert b">Generate decisions</button>" not in response.content
    response = client.post(
        reverse("workflow:action") + "?term=" + str(a_request.term_id),
        {"action": "close_forms"},
        follow=True,
    )
    assert b">Generate decisions</button>" in response.content
    assert not a_request.term.plans.exists()  # closing alone never runs the solver
    response = client.post(
        reverse("workflow:action") + "?term=" + str(a_request.term_id),
        {"action": "generate"},
        follow=True,
    )
    assert a_request.term.plans.filter(active=True).count() == 1
    assert b"Coordinated plan 1" in response.content


def test_generation_requires_all_checklist_items_in_browser_and_on_server(
    client, ready, admin_user
):
    client.force_login(admin_user)
    section = ready.requested_section
    original = section.room_capacity
    section.room_capacity = None
    section.save()
    dashboard = reverse("workflow:dashboard") + "?term=" + str(ready.term_id)
    response = client.get(dashboard)
    assert not response.context["can_generate"]
    assert response.context["phase"] == "Data incomplete"
    assert b">Generate decisions</button>" not in response.content
    assert b"Fix section data" in response.content
    assert b'id="attention-title"' not in response.content
    action = reverse("workflow:action") + "?term=" + str(ready.term_id)
    response = client.post(action, {"action": "generate"}, follow=True)
    assert not ready.term.plans.exists()
    assert b"Complete the data checklist" in response.content
    section.room_capacity = original
    section.save()
    response = client.get(dashboard)
    assert response.context["can_generate"]
    assert b">Generate decisions</button>" in response.content
    client.post(action, {"action": "generate"})
    assert ready.term.plans.filter(active=True).count() == 1


def test_capacity_landing_groups_courses_without_student_rows(client, ready, admin_user):
    client.force_login(admin_user)
    response = client.get(reverse("workflow:requests"), {"term": ready.term_id})
    assert response.context["courses"][0].code == ready.course.code
    assert response.context["courses"][0].request_count == 1
    assert ready.student.pseudonym.encode() not in response.content
    assert b"Seats you can assign" not in response.content
    ready.error_type = "major"
    ready.save()
    assert not client.get(reverse("workflow:requests"), {"term": ready.term_id}).context["courses"]
    assert client.get(
        reverse("workflow:requests"), {"term": ready.term_id, "request_type": "all"}
    ).context["courses"]


def test_request_timetable_highlights_requested_section_without_changing_registration(
    client, admin_user, a_request, sections
):
    requested, registered = sections
    a_request.student.current_sections.add(registered)
    client.force_login(admin_user)
    path = reverse("workflow:request", args=[a_request.pk])
    params = {"term": a_request.term_id, "drawer": "1"}

    response = client.get(path, params)
    week = {section["crn"]: section for section in response.context["current_week"]}
    assert week[requested.crn]["requested"] is True
    assert not week[registered.crn].get("requested")
    assert [row["crn"] for row in response.context["current_schedule"]] == [registered.crn]
    assert b"Requested section" in response.content
    assert f"<h2>{a_request.course.code}</h2>".encode() in response.content
    assert response.content.count(b'data-requested-section=') == 1

    a_request.student.current_sections.add(requested)
    response = client.get(path, params)
    assert response.context["requested_on_schedule"]
    assert len(response.context["current_week"]) == 2

    a_request.student.current_sections.remove(requested)
    requested.start_minute = requested.end_minute = None
    requested.save(update_fields=["start_minute", "end_minute"])
    response = client.get(path, params)
    assert response.context["requested_time_missing"]
    assert b"No fixed meeting time is recorded for the requested section." in response.content


def test_multiple_requested_sections_have_independent_timetable_previews(
    client, a_request, sections, admin_user
):
    from workflow.setup_models import StudentSubmission

    first, second = sections
    a_request.requested_section = None
    a_request.save(update_fields=["requested_section"])
    StudentSubmission.objects.create(request=a_request, answers=[{
        "id": "preferred_sections", "label": "Preferred CRNs",
        "value": [first.pk, second.pk], "display": "Sections 1 / 2",
    }])
    client.force_login(admin_user)
    response = client.get(reverse("workflow:request", args=[a_request.pk]), {
        "term": a_request.term_id, "drawer": "1",
    })
    assert response.status_code == 200
    assert response.context["requested_sections"] == [first, second]
    previews = response.context["section_previews"]
    assert previews[first.pk]["crn"] == first.crn
    assert previews[second.pk]["crn"] == second.crn
    assert previews[first.pk]["meetings"] != previews[second.pk]["meetings"]
    assert response.content.count(b'data-requested-section=') == 2
    assert f"<h2>{a_request.course.code}</h2>".encode() in response.content
    assert len([s for s in response.context["current_week"] if s.get("requested")]) == 1
    a_request.refresh_from_db()
    assert a_request.granted_section_id is None
    assert not a_request.student.current_sections.exists()
    table = client.get(reverse("workflow:requests"), {
        "term": a_request.term_id, "course": a_request.course.code,
    })
    assert b'Section 1 / Section 2' in table.content


def test_other_course_agreements_are_pending_and_block_overlapping_approvals(
    client, a_request, sections, admin_user, monkeypatch
):
    from workflow import demo_tree

    first = sections[0]
    other_course = Course.objects.create(code="TEST 440", level=400)
    clash = Section.objects.create(
        term=a_request.term, course=other_course, number="1", crn="21440",
        days=first.days, start_minute=first.start_minute, end_minute=first.end_minute,
    )
    fits = Section.objects.create(
        term=a_request.term, course=other_course, number="2", crn="21441",
        days="TR", start_minute=13 * 60, end_minute=14 * 60,
    )
    registered_course = Course.objects.create(code="TEST 100", level=100)
    registered = Section.objects.create(
        term=a_request.term, course=registered_course, crn="21442", number="1",
        days="M", start_minute=8 * 60, end_minute=8 * 60 + 50,
    )
    a_request.student.current_sections.add(registered)
    other = Request.objects.create(
        term=a_request.term, student=a_request.student, course=other_course,
        requested_section=clash, error_type="capacity",
    )
    for section in [*sections, clash, fits]:
        sourced_headroom(section, left=4, enrolled=14, public=18, room=22)
    monkeypatch.setattr(demo_tree, "available", lambda term: True)
    monkeypatch.setattr(demo_tree, "saved_run", lambda term: {"recommendations": {
        str(a_request.pk): "requested section", str(other.pk): "requested section",
    }})
    demo_tree.review(a_request.term, admin_user, a_request.pk, True, section_id=first.pk)
    client.force_login(admin_user)
    response = client.get(reverse("workflow:request", args=[other.pk]), {
        "term": a_request.term_id, "course": other_course.code, "drawer": "1",
    })
    assert response.context["pending_allocations"] == [first]
    assert response.context["demo_review"]["sections"] == [fits]
    assert not response.context["demo_review"]["conditional_sections"]
    pending = [r for r in response.context["current_week"]
               if r.get("previewLabel") == "Pending allocation"]
    assert [r["crn"] for r in pending] == [first.crn]
    assert len(response.context["student_course_tabs"]) == 2
    assert b'aria-label="This student\'s course requests"' in response.content
    with pytest.raises(services.WorkflowError, match="overlaps"):
        demo_tree.review(a_request.term, admin_user, other.pk, True, section_id=clash.pk)
    assert list(a_request.student.current_sections.all()) == [registered]
    other.refresh_from_db()
    assert other.granted_section_id is None
    demo_tree.review(a_request.term, admin_user, a_request.pk, False)
    response = client.get(reverse("workflow:request", args=[other.pk]), {
        "term": a_request.term_id, "drawer": "1",
    })
    assert not response.context["pending_allocations"]
    assert clash in response.context["demo_review"]["sections"]


def test_registered_requested_section_remains_visible_with_unavailable_reason(
    client, a_request, sections, admin_user, monkeypatch
):
    from workflow import demo_tree

    first, second = sections
    a_request.student.current_sections.add(first)
    for section in sections:
        sourced_headroom(section, left=4, enrolled=18, public=18, room=22)
    monkeypatch.setattr(demo_tree, "available", lambda term: True)
    monkeypatch.setattr(demo_tree, "saved_run", lambda term: {
        "recommendations": {str(a_request.pk): "requested section"},
    })
    client.force_login(admin_user)
    response = client.get(reverse("workflow:request", args=[a_request.pk]), {
        "term": a_request.term_id, "drawer": "1",
    })
    review = response.context["demo_review"]
    assert review["unavailable_requested"] == [(first, "Already in uploaded timetable")]
    assert not review["requested_options"]
    assert review["other_options"] == [(second, None)]
    content = response.content.decode()
    group = content.split('<optgroup label="Requested Section">', 1)[1].split('</optgroup>')[0]
    assert first.crn in group
    assert 'Already in uploaded timetable</option>' not in group
    assert 'data-already-registered="true"' in group
    assert '<option disabled>' not in group
    assert 'No requested section currently available' not in group
    route = reverse("workflow:demo_decision", args=[a_request.pk])
    response = client.post(route, {"decision": "agree", "section": first.pk},
                           query_params={"term": a_request.term_id, "drawer": "1"},
                           HTTP_HX_REQUEST="true")
    assert response.status_code == 302
    records = demo_tree.review_records(a_request.term)
    assert records[a_request.pk]["agreed"] is True
    assert records[a_request.pk]["already_registered"] is True
    balances, _ = demo_tree.section_balances(
        a_request.term, demo_tree.results(a_request.term), records
    )
    assert balances[first.pk]["approved"] == 0
    assert balances[first.pk]["available"] == 4
    assert list(a_request.student.current_sections.all()) == [first]
    count = a_request.term.audit_set.filter(action=demo_tree.REVIEW_ACTION).count()
    demo_tree.review(a_request.term, admin_user, a_request.pk, True, section_id=first.pk)
    assert a_request.term.audit_set.filter(action=demo_tree.REVIEW_ACTION).count() == count


def test_walkthrough_model_upgrade_preserves_reviewed_runs(ready, admin_user, monkeypatch):
    from workflow import demo_tree

    term = ready.term
    monkeypatch.setattr(demo_tree, "available", lambda term: True)
    old = {"cohort": {}, "allocator_revision": "older-model", "recommendations": {}}
    services.record(admin_user, term, demo_tree.ACTION, **old)

    assert not demo_tree.has_generated(term)
    assert demo_tree.saved_run(term) == {}

    services.record(admin_user, term, demo_tree.REVIEW_ACTION, request_id=ready.pk, agreed=False)

    assert demo_tree.has_generated(term)
    assert demo_tree.saved_run(term) == old


def test_walkthrough_decisions_in_drawer_refresh_section_capacity(
    client, ready, admin_user, monkeypatch, sections
):
    from workflow import demo_tree

    monkeypatch.setattr(demo_tree, "available", lambda term: True)
    monkeypatch.setattr(
        demo_tree,
        "saved_run",
        lambda term: {"recommendations": {str(ready.pk): "another section"}},
    )
    monkeypatch.setattr(services, "replay_review_available", lambda term: True)
    first, second = sections
    sourced_headroom(first, left=4, enrolled=14, public=18, room=22)
    captured = sourced_headroom(second, left=0, enrolled=22, public=18, room=22)
    other_clash = Section.objects.create(
        term=ready.term,
        course=ready.course,
        crn="21303",
        number="3",
        days=first.days,
        start_minute=first.start_minute,
        end_minute=first.end_minute,
    )
    sourced_headroom(other_clash, left=4, enrolled=18, public=18, room=22)
    other_course = Course.objects.create(code="TEST 125", level=100)
    registered = Section.objects.create(
        term=ready.term, course=other_course, crn="21310", number="1",
        days=first.days, start_minute=first.start_minute, end_minute=first.end_minute,
    )
    ready.student.current_sections.add(registered)
    client.force_login(admin_user)
    course_params = {"term": ready.term_id, "course": ready.course.code}
    drawer_params = {**course_params, "drawer": "1", "sort": "priority", "page": "1"}
    course_path = reverse("workflow:requests")
    review_path = reverse("workflow:request", args=[ready.pk])
    post_path = reverse("workflow:demo_decision", args=[ready.pk])

    results = client.get(course_path, course_params)
    assert b"Course budget" not in results.content
    counts = {row.pk: row.replay_balance["enrolled"] for row in results.context["course_sections"]}
    assert counts == {first.pk: 14, second.pk: 18, other_clash.pk: 18}
    assert b"Extra seats given" not in results.content
    assert b'name="decision"' not in results.content
    drawer = client.get(review_path, drawer_params)
    assert drawer.context["demo_review"]["agreed"] is None
    assert drawer.context["demo_review"]["sections"] == [second]
    assert drawer.context["demo_review"]["conditional_sections"] == [(first, registered)]
    assert drawer.context["demo_review"]["requested_options"] == [(first, registered)]
    assert drawer.context["demo_review"]["other_options"] == [(second, None)]
    assert b'<optgroup label="Requested Section">' in drawer.content
    assert b'<optgroup label="Other CRNs">' in drawer.content
    selector = drawer.content.decode().split('data-timetable-section required>', 1)[1]
    selector = selector.split('</select>', 1)[0]
    assert ' selected' not in selector
    assert drawer.context["section_previews"][first.pk]["drop"]["crn"] == registered.crn
    assert drawer.context["section_previews"][second.pk]["crn"] == second.crn
    assert other_clash.pk not in drawer.context["section_previews"]
    invalid = client.post(
        post_path,
        {"decision": "agree", "section": other_clash.pk, "drop_crn": registered.crn},
        query_params=drawer_params,
        HTTP_HX_REQUEST="true",
    )
    assert "updated=" not in invalid.url
    assert b"overlaps this student" in client.get(invalid.url).content
    conflict = client.post(
        post_path, {"decision": "agree", "section": first.pk},
        query_params=drawer_params, HTTP_HX_REQUEST="true",
    )
    assert "updated=" not in conflict.url
    assert b"Confirm the student can drop" in client.get(conflict.url).content
    assert not demo_tree.review_records(ready.term)
    no_section = client.post(
        post_path, {"decision": "agree"}, query_params=drawer_params, HTTP_HX_REQUEST="true"
    )
    assert "updated=" not in no_section.url
    assert b"Choose the section to approve" in client.get(no_section.url).content
    assert b'hx-target="#request-drawer-content"' in drawer.content

    for decision, agreed in [("agree", True), ("disagree", False)]:
        response = client.post(
            post_path,
            {"decision": decision, "section": second.pk},
            query_params=drawer_params,
            HTTP_HX_REQUEST="true",
        )
        assert response.status_code == 302
        redirect = urlsplit(response.url)
        assert redirect.path == review_path
        assert parse_qs(redirect.query)["sort"] == ["priority"]
        updated = client.get(response.url)
        assert updated["HX-Trigger"] == "workflowChanged"
        assert updated.context["demo_review"]["agreed"] is agreed
        assert updated.context["demo_review"]["section"] == (second if agreed else None)
        pinned = {section.pk: section for section in updated.context["review_capacity_sections"]}
        assert pinned[second.pk].display_seats["approved"] == int(agreed)
        assert pinned[second.pk].extra_seats_used == int(agreed)
        assert updated.context["email_draft"]["outcome"] == ("Accepted" if agreed else "Rejected")
        if agreed:
            assert f"We can offer you a seat in section {second.number}, CRN {second.crn}." in (
                updated.context["email_draft"]["body"]
            )
        refreshed = client.get(
            course_path, course_params, HTTP_HX_TARGET="course-capacity-panel"
        )
        sections_by_id = {row.pk: row for row in refreshed.context["course_sections"]}
        first_balance = sections_by_id[first.pk].replay_balance
        second_balance = sections_by_id[second.pk].replay_balance
        assert first_balance["enrolled"] == 14
        assert second_balance["enrolled"] == (19 if agreed else 18)
        assert second_balance["available"] == (3 if agreed else 4)
        assert second_balance["starting_enrolled"] == 18
        assert second_balance["starting_available"] == 4
        assert sections_by_id[second.pk].extra_seats_used == int(agreed)
        assert (b'course-seat-delta--added">+1' in refreshed.content) is agreed
        assert ('course-seat-delta--used">−1'.encode() in refreshed.content) is agreed
    conditional = client.post(
        post_path,
        {"decision": "agree", "section": first.pk, "drop_crn": registered.crn},
        query_params=drawer_params,
        HTTP_HX_REQUEST="true",
    )
    updated = client.get(conditional.url)
    assert updated["HX-Trigger"] == "workflowChanged"
    assert updated.context["demo_review"]["section"] == first
    assert updated.context["demo_review"]["drop"]["crn"] == registered.crn
    draft = updated.context["email_draft"]
    for version in ("message", "body"):
        assert "conditional on dropping TEST 125, section 1, CRN 21310." in draft[version]
        assert "Please wait for the department" not in draft[version]
    assert list(ready.student.current_sections.all()) == [registered]

    captured.refresh_from_db()
    assert captured.enrolled == 22
    assert captured.seats_left == 0


def test_walkthrough_rebuilds_confirmed_room_space_as_one_shared_pool(ready, sections):
    from workflow import demo_tree

    ready.term.setup_rooms.create(room="Shared room", capacity=37)
    resource = {"key": "setup:shared", "room": "Shared room", "left": 0, "status": "confirmed"}
    for section in sections:
        source = sourced_headroom(section, left=0, enrolled=22, public=18, room=37)
        source.resources = [resource]
        source.save(update_fields=["resources"])

    recommendations = {str(ready.pk): "requested section"}
    balances, pools = demo_tree.section_balances(ready.term, recommendations, {})
    assert [balances[section.pk]["available"] for section in sections] == [1, 1]
    assert services.assignable_capacity(
        ready.term, sections, balances, remaining_pools=pools
    ) == 1

    records = {ready.pk: {"agreed": True, "section_id": sections[0].pk}}
    balances, _ = demo_tree.section_balances(ready.term, recommendations, records)
    assert [balances[section.pk]["enrolled"] for section in sections] == [19, 18]
    assert [balances[section.pk]["available"] for section in sections] == [0, 0]
    assert [balances[section.pk]["starting_available"] for section in sections] == [1, 1]


def test_course_requests_sort_by_year_in_both_directions(client, a_request, admin_user):
    client.force_login(admin_user)
    by_year = {a_request.student.class_level: a_request}
    for level in (4, 1, 2):
        student = Student.objects.create(
            pseudonym=f"S-year-{level}", class_code=f"E{level}", class_level=level
        )
        by_year[level] = Request.objects.create(
            term=a_request.term, course=a_request.course, student=student, error_type="capacity"
        )
    course_path = reverse("workflow:requests")
    params = {"term": a_request.term_id, "course": a_request.course.code}

    for sort, years in (("year_asc", [1, 2, 3, 4]), ("year_desc", [4, 3, 2, 1])):
        response = client.get(course_path, {**params, "sort": sort})
        assert [row.pk for row in response.context["page"]] == [by_year[y].pk for y in years]
        assert [chip["key"] for chip in response.context["active_sorts"]] == [sort]
        first = reverse("workflow:request", args=[by_year[years[0]].pk])
        next_request = reverse("workflow:request", args=[by_year[years[1]].pk])
        review = client.get(first, {**params, "sort": sort, "drawer": "1"})
        next_url = urlsplit(review.context["next"])
        assert next_url.path == next_request
        assert parse_qs(next_url.query)["sort"] == [sort]



def test_course_requests_cascade_year_and_submission_date(client, a_request, admin_user):
    client.force_login(admin_user)
    now = timezone.now()
    a_request.delete()
    rows = {}
    for label, level, age in (
        ("e4-new", 4, 1),
        ("e1-old", 1, 4),
        ("e4-old", 4, 3),
        ("e4-unknown", 4, None),
        ("e1-new", 1, 2),
    ):
        student = Student.objects.create(pseudonym=f"S-{label}", class_level=level)
        rows[label] = Request.objects.create(
            term=a_request.term, course=a_request.course, student=student, error_type="capacity",
            submitted_at=now - timedelta(days=age) if age is not None else None,
        )

    course_url = reverse("workflow:requests")
    params = {"term": a_request.term_id, "course": a_request.course.code, "sort": "year_desc"}
    initial = client.get(course_url, {"term": a_request.term_id, "course": a_request.course.code})
    assert b'<details class="request-sort-picker">' not in initial.content
    assert b"Choose a sort" in initial.content
    assert b'hx-select="#course-requests > *"' in initial.content
    assert b'hx-swap="innerHTML show:none focus-scroll:false"' in initial.content
    year = next(
        option for option in initial.context["available_sorts"] if option["key"] == "year_desc"
    )
    first_sort = client.get(
        course_url + year["url"], HTTP_HX_REQUEST="true", HTTP_HX_TARGET="course-requests"
    )
    assert [chip["key"] for chip in first_sort.context["active_sorts"]] == ["year_desc"]
    assert b"Add another sort" in first_sort.content
    clear_last = first_sort.context["active_sorts"][0]["url"]
    cleared = client.get(course_url + clear_last)
    assert cleared.context["active_sorts"] == []
    assert b'<details class="course-request-filters" open>' in cleared.content
    oldest = next(
        option for option in first_sort.context["available_sorts"] if option["key"] == "submitted"
    )
    assert parse_qs(urlsplit(oldest["url"]).query)["then_by"] == ["submitted"]
    for secondary, expected in (
        ("submitted", ["e4-old", "e4-new", "e4-unknown", "e1-old", "e1-new"]),
        ("newest", ["e4-new", "e4-old", "e4-unknown", "e1-new", "e1-old"]),
    ):
        query = {**params, "then_by": secondary}
        response = client.get(course_url, query)
        assert [r.pk for r in response.context["page"]] == [rows[name].pk for name in expected]
        primary_chip, secondary_chip = response.context["active_sorts"]
        assert [primary_chip["key"], secondary_chip["key"]] == ["year_desc", secondary]
        assert b'aria-label="Remove Year (E4 to E1)"' in response.content
        assert b"Change second sort" in response.content
        assert b'<select name="section">' in response.content
        replacement = next(
            choice for choice in response.context["available_sorts"] if choice["key"] == "student"
        )
        replaced = client.get(course_url + replacement["url"])
        assert [chip["key"] for chip in replaced.context["active_sorts"]] == [
            "year_desc", "student"
        ]
        promoted_query = parse_qs(urlsplit(primary_chip["url"]).query)
        assert promoted_query["sort"] == [secondary]
        assert promoted_query["course"] == [params["course"]]
        assert "then_by" not in promoted_query
        removed_query = parse_qs(urlsplit(secondary_chip["url"]).query)
        assert removed_query["sort"] == ["year_desc"]
        assert "then_by" not in removed_query
        promoted = client.get(course_url + primary_chip["url"])
        assert [chip["key"] for chip in promoted.context["active_sorts"]] == [secondary]
        assert promoted.context["available_sorts"]
        first = reverse("workflow:request", args=[rows[expected[0]].pk])
        review = client.get(first, {**query, "drawer": "1"})
        next_url = urlsplit(review.context["next"])
        assert next_url.path == reverse("workflow:request", args=[rows[expected[1]].pk])
        assert parse_qs(next_url.query)["then_by"] == [secondary]


def test_course_requests_filter_by_requested_section(client, a_request, sections, admin_user):
    from workflow.setup_models import StudentSubmission

    client.force_login(admin_user)
    first, second = sections
    extra = {}
    for label, section in (("second", second), ("multiple", None), ("any", None)):
        student = Student.objects.create(pseudonym=f"S-section-{label}", class_level=1)
        extra[label] = Request.objects.create(
            term=a_request.term, course=a_request.course, student=student,
            error_type="capacity", requested_section=section,
        )
    StudentSubmission.objects.create(
        request=extra["multiple"],
        answers=[{
            "id": "preferred_sections", "value": [first.pk, second.pk],
            "display": f"CRNs {first.crn} and {second.crn}",
        }],
    )
    url = reverse("workflow:requests")
    params = {"term": a_request.term_id, "course": a_request.course.code, "sort": "newest"}
    for section, expected in (
        (first, {a_request.pk, extra["multiple"].pk}),
        (second, {extra["second"].pk, extra["multiple"].pk}),
    ):
        response = client.get(url, {**params, "section": section.pk})
        assert {row.pk for row in response.context["page"]} == expected
        assert f'<option value="{section.pk}" selected>'.encode() in response.content
        assert f"section={section.pk}" in response.context["filter_query"]
        assert f"section={section.pk}" in response.context["active_sorts"][0]["url"]
        assert b'<select name="approval">' not in response.content
        assert b'<select name="email">' not in response.content
        assert b'<select name="registration">' not in response.content


def test_course_capacity_is_term_scoped_and_refreshes_balances(client, approved, admin_user):
    client.force_login(admin_user)
    route = reverse("workflow:requests")
    params = {"term": approved.plan.term_id, "course": approved.request.course.code}
    response = client.get(route, params)
    assert response.context["selected_course"] == approved.request.course
    assert len(response.context["page"]) == 1
    assert b"Sections &amp; rooms" in response.content
    before = response.context["reserve_remaining"]
    services.reject(approved, admin_user, "Synthetic withdrawal")
    response = client.get(route, params, HTTP_HX_TARGET="course-capacity-panel")
    assert response.context["reserve_remaining"] == before + 1
    assert b'id="course-capacity-panel"' in response.content
    assert b"<html" not in response.content
    other = Term.objects.create(code="209910", name="Other synthetic", term_type="fall")
    assert (
        client.get(route, {"term": other.pk, "course": approved.request.course.code}).status_code
        == 404
    )


def test_seat_edit_returns_to_selected_course_and_preserves_scope(
    client, ready, admin_user, sections
):
    client.force_login(admin_user)
    section = sections[0]
    route = reverse("workflow:section_data")
    query = f"?term={ready.term_id}&return_to=course&course={ready.course.code}"
    response = client.post(
        route + query,
        {
            "action": "restriction",
            "section": section.pk,
            "additional_seats": "1",
            "room_name": "Synthetic Room 12",
        },
        follow=True,
    )
    assert response.status_code == 200
    assert response.context["selected_course"] == ready.course
    section.refresh_from_db()
    assert section.room == "Synthetic Room 12"
    assert section.workflow_restriction.additional_seats == 0
    assert b"Total extra seats authorized" not in response.content
    wrong = query.replace(ready.course.code, "WRONG 101")
    assert (
        client.post(
            route + wrong, {"action": "restriction", "section": section.pk, "additional_seats": "0"}
        ).status_code
        == 404
    )


def test_course_before_analysis_shows_requests_without_empty_outcome_columns(
    client, ready, admin_user
):
    client.force_login(admin_user)
    response = client.get(
        reverse("workflow:requests"), {"term": ready.term_id, "course": ready.course.code}
    )
    assert ready.student.pseudonym.encode() in response.content
    assert b"Not analyzed" not in response.content
    assert b"<th>Proposed outcome</th>" not in response.content
    assert b"<th>Requested section</th>" in response.content


def test_course_list_sorts_by_recorded_level_then_code_without_type_filter(
    client, ready, admin_user
):
    client.force_login(admin_user)
    for code, level in [("ZZZZ 100", 100), ("AAAA 400", 400), ("BBBB 200", 200)]:
        course = Course.objects.create(code=code, level=level)
        Request.objects.create(
            term=ready.term,
            course=course,
            student=ready.student,
            error_type="capacity",
            submitted_at=ready.submitted_at,
        )
    response = client.get(reverse("workflow:requests"), {"term": ready.term_id})
    levels = [course.level for course in response.context["courses"]]
    assert levels == sorted(levels)
    assert response.context["courses"][0].code == "ZZZZ 100"
    assert b'<select name="request_type"' not in response.content


def test_solver_can_use_unfilled_published_places_within_physical_capacity(
    ready, admin_user, sections
):
    first, second = sections
    first.capacity, first.room_capacity = 8, 10
    first.save()
    second.capacity = second.room_capacity = 0
    second.save()
    for index in range(10):
        student = Student.objects.create(
            pseudonym=f"S-reserve-{index}", major="CCE", class_code="E3", class_level=3
        )
        request = Request.objects.create(
            term=ready.term,
            student=student,
            course=ready.course,
            requested_section=first,
            error_type="capacity",
            submitted_at=ready.submitted_at,
        )
        ReviewFacts.objects.create(
            request=request,
            eligibility_verified=True,
            eligible=True,
            evidence="Synthetic verified eligibility",
        )
    plan = services.generate(ready.term, admin_user)
    assert plan.items.exclude(section=None).count() == 10
    assert plan.items.filter(outcome="cannot").count() == 1
    services.approve(plan, admin_user)
    assert services.seat_balances(ready.term)[first.pk]["reserve_remaining"] == 0
    cannot = plan.items.get(outcome="cannot")
    services.revise(
        cannot, admin_user, first, None, "accepted", "Synthetic extra request", 0, True, False, True
    )
    with pytest.raises(services.WorkflowError, match="validation"):
        services.approve(plan, admin_user)


def test_reserve_labels_replace_expansion_and_authorization(client, ready, admin_user):
    client.force_login(admin_user)
    response = client.get(
        reverse("workflow:requests"), {"term": ready.term_id, "course": ready.course.code}
    )
    assert b"Course budget remaining" not in response.content
    assert b"Assignable now" not in response.content
    assert b"Public registration limit" in response.content
    for label in (
        b"Room to expand",
        b"Room places left",
        b"Extra allowance",
        b"Seats available",
        b'name="additional_seats"',
    ):
        assert label not in response.content


def test_inline_section_fix_uses_validated_preview_and_confirmation(client, ready, admin_user):
    client.force_login(admin_user)
    section = ready.requested_section
    section.room_capacity = None
    section.save()
    route = reverse("workflow:section_data") + f"?term={ready.term_id}"
    response = client.get(route)
    assert [s.pk for s in response.context["needs_fixing"]] == [section.pk]
    assert b"Review correction" in response.content
    values = {
        "action": "edit",
        "section": section.pk,
        "capacity": "40",
        "room_capacity": "50",
        "days": "MWF",
        "start_time": "09:00",
        "end_time": "09:50",
        "crn": "tampered",
        "course": "EECE 999",
    }
    response = client.post(route, values)
    assert not response.context["rows"][0]["errors"]
    section.refresh_from_db()
    assert section.room_capacity is None
    token = response.context["preview"]["token"]
    assert client.post(route, {"action": "confirm", "token": token}).status_code == 302
    section.refresh_from_db()
    assert (section.capacity, section.room_capacity) == (40, 50)
    assert section.crn != "tampered"
    assert not client.get(route).context["needs_fixing"]
    values["capacity"] = "60"
    response = client.post(route, values)
    assert response.context["preview"] is None
    assert response.context["rows"][0]["errors"]
    section.refresh_from_db()
    assert section.capacity == 40


def test_inline_section_fix_rejects_other_term(client, ready, admin_user, sections):
    client.force_login(admin_user)
    other = Term.objects.create(code="209910", name="Other term")
    route = reverse("workflow:section_data") + f"?term={other.pk}"
    response = client.post(route, {"action": "edit", "section": ready.requested_section_id})
    assert response.status_code == 404


def sourced_headroom(section, *, left=16, enrolled=44, public=40, room=60, note=""):
    from datetime import date

    from workflow.models import SeatHeadroom

    return SeatHeadroom.objects.create(
        section=section,
        term_name=section.term.name,
        crn=section.crn,
        course_label=f"{section.course.code}-{section.number}",
        request_count=7,
        enrolled=enrolled,
        public_capacity=public,
        room="Shared room",
        room_capacity=room,
        seats_left=left,
        note=note,
        captured_on=date(2026, 10, 30),
        source_digest="a" * 64,
    )


def test_legacy_seat_budget_does_not_limit_verified_capacity(ready, sections, admin_user):
    first, second = sections
    sourced_headroom(first)
    sourced_headroom(second, left=5, enrolled=43, room=48)
    budget = CourseSeatBudget.objects.get(term=ready.term, course=ready.course)
    budget.seats = 1
    budget.save()
    other = Request.objects.create(
        term=ready.term,
        student=Student.objects.create(
            pseudonym="S-budget0001", major="ECE", class_code="E3", class_level=3
        ),
        course=ready.course,
        requested_section=second,
        error_type="capacity",
        submitted_at=ready.submitted_at,
    )
    ReviewFacts.objects.create(
        request=other, eligibility_verified=True, eligible=True, evidence="Test"
    )
    plan = services.generate(ready.term, admin_user)
    assert plan.items.exclude(section=None).count() == 2
    services.approve(plan, admin_user)
    balances = services.seat_balances(ready.term)
    assert balances[first.pk]["enrolled"] == 44
    assert balances[first.pk]["already_given"] == 4
    assert balances[first.pk]["available"] == 15
    assert balances[second.pk]["available"] == 4
    assert not any(services.revalidate(plan).values())


def test_shared_headroom_is_not_counted_twice(ready, sections, admin_user):
    for section in sections:
        sourced_headroom(
            section, left=1, room=89, note="Room shared with a parallel section (counted)"
        )
    second_request = Request.objects.create(
        term=ready.term,
        student=Student.objects.create(
            pseudonym="S-shared0001", major="ECE", class_code="E3", class_level=3
        ),
        course=ready.course,
        requested_section=sections[1],
        error_type="capacity",
        submitted_at=ready.submitted_at,
    )
    ReviewFacts.objects.create(
        request=second_request, eligibility_verified=True, eligible=True, evidence="Test"
    )
    plan = services.generate(ready.term, admin_user)
    assert plan.items.exclude(section=None).count() == 1
    services.approve(plan, admin_user)
    assert all(b["reserve_remaining"] == 0 for b in services.seat_balances(ready.term).values())


def test_headroom_import_preserves_core_and_matches_full_identity(ready, tmp_path):
    import json

    from django.core.management import call_command

    from workflow.models import SeatHeadroom

    section = ready.requested_section
    original = section.capacity
    source = tmp_path / "headroom.html"
    rows = {
        ready.term.name: [
            [
                section.crn,
                f"{section.course.code}-{section.number}",
                7,
                44,
                40,
                4,
                "Room A",
                60,
                16,
                "",
            ]
        ],
        "Other semester": [
            [
                section.crn,
                f"{section.course.code}-{section.number}",
                7,
                43,
                40,
                3,
                "Room B",
                48,
                5,
                "",
            ]
        ],
    }
    source.write_text("const ALL=" + json.dumps(rows) + ";const TERMS=[];", encoding="utf-8")
    call_command("import_headroom", str(source))
    assert not SeatHeadroom.objects.exists()
    call_command("import_headroom", str(source), apply=True)
    call_command("import_headroom", str(source), apply=True)
    assert SeatHeadroom.objects.count() == 2
    assert SeatHeadroom.objects.filter(section=section).get().seats_left == 16
    assert SeatHeadroom.objects.filter(section=None).count() == 1
    section.refresh_from_db()
    assert section.capacity == original


def test_budget_seed_uses_positive_extras_and_preserves_department_setting(ready, tmp_path):
    import json

    from django.core.management import call_command

    first, second = list(ready.term.sections.all())
    rows = {
        ready.term.name: [
            [first.crn, f"{first.course.code}-{first.number}", 7, 44, 40, 4, "A", 60, 16, ""],
            [second.crn, f"{second.course.code}-{second.number}", 2, 38, 40, -2, "B", 60, 22, ""],
        ]
    }
    path = tmp_path / "headroom.html"
    path.write_text("const ALL=" + json.dumps(rows) + ";const TERMS=[];", encoding="utf-8")
    CourseSeatBudget.objects.filter(term=ready.term).delete()
    call_command("import_headroom", str(path), apply=True, seed_budgets=True)
    budget = CourseSeatBudget.objects.get(term=ready.term, course=ready.course)
    assert budget.seats == 4 and budget.from_history
    budget.seats, budget.from_history = 15, False
    budget.save()
    call_command("import_headroom", str(path), apply=True, seed_budgets=True)
    budget.refresh_from_db()
    assert budget.seats == 15 and not budget.from_history


def test_generation_works_without_course_budget(client, ready, admin_user):
    CourseSeatBudget.objects.filter(term=ready.term).delete()
    assert services.generate(ready.term, admin_user).items.exists()
    client.force_login(admin_user)
    response = client.get(reverse("workflow:dashboard"), {"term": ready.term_id})
    assert b"Course extra-seat budgets" not in response.content


def test_registered_placement_does_not_release_section_space(ready, admin_user):
    sourced_headroom(ready.requested_section)
    budget = CourseSeatBudget.objects.get(term=ready.term, course=ready.course)
    budget.seats = 1
    budget.save()
    plan = services.generate(ready.term, admin_user)
    services.approve(plan, admin_user)
    section = plan.items.get().section
    before = services.seat_balances(ready.term)[section.pk]
    ready.student.current_sections.add(section)
    after = services.seat_balances(ready.term)[section.pk]
    assert before["approved"] == after["approved"] == 1
    assert before["reserve_remaining"] == after["reserve_remaining"]
    assert after["available"] == before["available"]

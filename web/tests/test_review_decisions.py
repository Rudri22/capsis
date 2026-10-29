"""SCRUM-24: request review screen, weekly preview, decisions, audit log and permissions."""

import pytest
from django.contrib.auth.models import Group, Permission
from django.test import Client
from django.urls import reverse

from core.models import Course, Decision, Request, Section, Suggestion
from engine.scoring import get_scorer
from review.decisions import week_preview

HTMX = {"HTTP_HX_REQUEST": "true"}


def _url(req, name="detail"):
    return reverse(f"review:{name}", args=[req.pk])


@pytest.fixture
def staff_client(client, staff_user):
    client.force_login(staff_user)
    return client


@pytest.fixture
def suggested(a_request, sections):
    """Section 2 ranked first, section 1 (the requested one) second."""
    version = get_scorer().version
    for rank, (section, score) in enumerate([(sections[1], 0.81), (sections[0], 0.42)], start=1):
        Suggestion.objects.create(
            request=a_request, section=section, score=score, rank=rank, model_version=version,
            reasons=["Alternative section", "No time conflict with current sections"],
        )
    a_request.status = Request.Status.SUGGESTED
    a_request.save(update_fields=["status"])
    return a_request


def _current(req, days="MWF", start=9 * 60, end=10 * 60, code="MATH 201"):
    """Enrol the student in another course's section (the grey blocks in the preview)."""
    course, _ = Course.objects.get_or_create(code=code, defaults={"level": 200})
    section = Section.objects.create(
        term=req.term, course=course, crn=f"9{start}{code[-3:]}", number="1",
        days=days, start_minute=start, end_minute=end,
    )
    req.student.current_sections.add(section)
    return section


def _decide(client, req, action, section=None, reason=""):
    data = {"action": action, "reason": reason}
    if section is not None:
        data["section"] = section.pk
    return client.post(_url(req, "decide"), data)


# --- detail screen --------------------------------------------------------------------------


def test_detail_shows_student_request_and_ranked_suggestions(staff_client, suggested):
    html = staff_client.get(_url(suggested)).content.decode()
    student = suggested.student
    for text in (student.pseudonym, student.major, student.class_code, "EECE 490", "Capacity"):
        assert text in html
    assert "0.81" in html and "0.42" in html
    assert "No time conflict with current sections" in html
    assert html.index("CRN 21302") < html.index("CRN 21301")  # ranked order, not section order


def test_top_suggestion_is_preselected(staff_client, suggested, sections):
    response = staff_client.get(_url(suggested))
    assert response.context["selected"].section == sections[1]
    assert response.context["is_top"]


def test_without_suggestions_the_requested_section_is_preselected(
    staff_client, a_request, sections
):
    response = staff_client.get(_url(a_request))
    assert response.context["selected"].section == sections[0]
    assert response.context["top"] is None
    assert "No suggestion has been generated" in response.content.decode()


def test_missing_request_is_404(staff_client):
    assert staff_client.get(reverse("review:detail", args=[999999])).status_code == 404


def test_queue_rows_now_open_the_review_screen(staff_client, a_request):
    html = staff_client.get(reverse("review:queue")).content.decode()
    assert f'data-href="/review/{a_request.pk}/"' in html


def test_next_open_request_link(staff_client, a_request, term, course, student):
    later = Request.objects.create(
        term=term, student=student, course=Course.objects.create(code="EECE 330", level=300),
        error_type="class", submitted_at=a_request.submitted_at.replace(hour=12),
    )
    response = staff_client.get(_url(a_request))
    assert response.context["next_open"] == later
    assert staff_client.get(_url(later)).context["next_open"] is None


# --- weekly preview -------------------------------------------------------------------------


def _blocks(preview, kind):
    return [(col["code"], b) for col in preview["columns"] for b in col["blocks"] if b.kind == kind]


def test_preview_shows_current_grey_and_proposed_highlighted(a_request, sections):
    _current(a_request, days="TR", start=8 * 60, end=9 * 60 + 15)
    preview = week_preview(a_request, sections[0])
    assert {day for day, _ in _blocks(preview, "current")} == {"T", "R"}
    assert {day for day, _ in _blocks(preview, "proposed")} == {"M", "W", "F"}
    assert not any(b.clash for _, b in _blocks(preview, "proposed") + _blocks(preview, "current"))
    assert [c["code"] for c in preview["columns"]] == ["M", "T", "W", "R", "F"]  # no Saturday


def test_preview_marks_clashes_red_on_the_clashing_days_only(a_request, sections):
    _current(a_request, days="MW", start=9 * 60 + 30, end=10 * 60 + 30)
    preview = week_preview(a_request, sections[0])  # MWF 9:00-9:50
    proposed = {day: b for day, b in _blocks(preview, "proposed")}
    assert proposed["M"].clash and proposed["W"].clash and not proposed["F"].clash
    assert all(b.clash and b.half == "left" for _, b in _blocks(preview, "current"))
    assert preview["clash_minutes"] == 40


def test_preview_includes_saturday_only_when_needed(a_request, sections):
    _current(a_request, days="S", start=10 * 60, end=11 * 60)
    preview = week_preview(a_request, sections[0])
    assert preview["columns"][-1]["code"] == "S"


def test_preview_puts_unscheduled_sections_in_a_list(a_request, sections):
    tba = _current(a_request, days="", start=None, end=None, code="EECE 501")
    preview = week_preview(a_request, sections[0])
    assert (tba, "current") in preview["untimed"]


def test_preview_puts_sections_with_missing_end_time_in_a_list(a_request, sections):
    partial = _current(a_request, days="MWF", start=9 * 60, end=None, code="EECE 502")
    preview = week_preview(a_request, sections[0])
    assert (partial, "current") in preview["untimed"]


def test_switching_sections_shows_the_one_being_left(a_request, sections):
    a_request.student.current_sections.add(sections[0])
    preview = week_preview(a_request, sections[1])
    assert preview["leaving"] == [sections[0]]
    assert not preview["clashing"]  # leaving its own section is never a clash


def test_choosing_a_section_returns_only_the_preview_fragment(staff_client, suggested, sections):
    _current(suggested, days="MWF", start=9 * 60, end=10 * 60)  # clashes with section 1
    response = staff_client.get(_url(suggested), {"section": sections[0].pk}, **HTMX)
    html = response.content.decode()
    assert response.status_code == 200 and "<html" not in html
    assert "Section 1 clashes" in html
    assert 'id="decision-actions" class="decision-actions" hx-swap-oob="true"' in html
    assert "HX-Request" in response["Vary"]


def test_choosing_a_section_updates_which_buttons_are_enabled(staff_client, suggested, sections):
    top = staff_client.get(_url(suggested), {"section": sections[1].pk}, **HTMX).context
    other = staff_client.get(_url(suggested), {"section": sections[0].pk}, **HTMX).context
    assert top["is_top"] and not other["is_top"]


# --- decisions ------------------------------------------------------------------------------


def test_approve_grants_the_top_suggestion_and_writes_the_audit_log(
    staff_client, staff_user, suggested, sections
):
    response = _decide(staff_client, suggested, "approve", sections[1])
    assert response.status_code == 302
    suggested.refresh_from_db()
    assert suggested.status == Request.Status.APPROVED
    assert suggested.granted_section == sections[1]
    decision = Decision.objects.get(request=suggested)
    assert decision.actor == staff_user
    assert (decision.action, decision.section) == ("approve", sections[1])
    assert (decision.previous_status, decision.new_status) == ("suggested", "approved")


def test_revise_grants_another_section(staff_client, suggested, sections):
    response = _decide(staff_client, suggested, "revise", sections[0], "Student asked for MWF")
    assert response.status_code == 302
    suggested.refresh_from_db()
    assert suggested.status == Request.Status.REVISED
    assert suggested.granted_section == sections[0]
    decision = Decision.objects.get(request=suggested)
    assert decision.action == "revise" and decision.reason == "Student asked for MWF"


def test_revise_works_on_a_pending_request_without_suggestions(staff_client, a_request, sections):
    assert _decide(staff_client, a_request, "revise", sections[1]).status_code == 302
    a_request.refresh_from_db()
    assert (a_request.status, a_request.granted_section) == ("revised", sections[1])


def test_reject_needs_a_reason(staff_client, suggested):
    response = _decide(staff_client, suggested, "reject", reason="   ")
    assert response.status_code == 400
    assert "Give a reason to reject" in response.content.decode()
    assert not Decision.objects.exists()
    suggested.refresh_from_db()
    assert suggested.status == Request.Status.SUGGESTED


def test_reject_with_reason(staff_client, suggested):
    response = _decide(staff_client, suggested, "reject", reason="Course is full; no exception")
    assert response.status_code == 302
    suggested.refresh_from_db()
    assert (suggested.status, suggested.granted_section) == ("rejected", None)
    decision = Decision.objects.get(request=suggested)
    assert decision.section is None and decision.reason == "Course is full; no exception"


@pytest.mark.parametrize(
    "action, section_index, message",
    [
        ("approve", 0, "Approve grants the top suggestion"),
        ("revise", 1, "That is the top suggestion"),
        ("approve", None, "Choose one of the sections listed"),
        ("delete", 1, "Choose approve, revise or reject"),
    ],
)
def test_invalid_decisions_change_nothing(
    staff_client, suggested, sections, action, section_index, message
):
    section = sections[section_index] if section_index is not None else None
    response = _decide(staff_client, suggested, action, section)
    assert response.status_code == 400 and message in response.content.decode()
    assert not Decision.objects.exists()


def test_approve_without_a_suggestion_is_refused(staff_client, a_request, sections):
    response = _decide(staff_client, a_request, "approve", sections[0])
    assert response.status_code == 400
    assert "There is no suggestion to approve" in response.content.decode()


def test_a_section_of_another_course_is_refused(staff_client, suggested):
    other = _current(suggested, code="PHYS 210")
    response = _decide(staff_client, suggested, "revise", other)
    assert response.status_code == 400 and not Decision.objects.exists()


def test_a_clashing_section_blocks_approve_and_revise(staff_client, suggested, sections):
    _current(suggested, days="TR", start=11 * 60, end=12 * 60)  # clashes with top (section 2)
    _current(suggested, days="MWF", start=9 * 60, end=10 * 60, code="PHYS 210")  # and section 1
    for action, section in (("approve", sections[1]), ("revise", sections[0])):
        response = _decide(staff_client, suggested, action, section)
        assert response.status_code == 400
        assert "clashes with" in response.content.decode()
    assert not Decision.objects.exists()
    # Reject is still possible when every section clashes.
    response = _decide(staff_client, suggested, "reject", reason="Every section clashes")
    assert response.status_code == 302


def test_a_decided_request_cannot_be_decided_again(staff_client, suggested, sections):
    _decide(staff_client, suggested, "approve", sections[1])
    response = _decide(staff_client, suggested, "reject", reason="changed my mind")
    assert response.status_code == 400 and "already decided" in response.content.decode()
    assert Decision.objects.count() == 1
    html = staff_client.get(_url(suggested)).content.decode()
    assert 'value="approve"' not in html and "This request has been decided" in html


def test_decided_request_previews_the_granted_section(staff_client, suggested, sections):
    _decide(staff_client, suggested, "revise", sections[0], "Prefers MWF")
    response = staff_client.get(_url(suggested))
    assert response.context["selected"].section == sections[0]  # not the top suggestion
    assert response.context["preview"]["proposed"] == sections[0]


def test_decision_appears_in_the_request_audit_log(staff_client, staff_user, suggested, sections):
    _decide(staff_client, suggested, "revise", sections[0], "Prefers mornings")
    response = staff_client.get(_url(suggested))
    html = response.content.decode()
    assert "Approved with a revised section (section 1)" in html  # flash message after redirect
    assert staff_user.username in html and "Prefers mornings" in html
    assert "suggested → revised" in html


def test_admin_audit_log_lists_the_decision(client, admin_user, staff_client, suggested, sections):
    _decide(staff_client, suggested, "approve", sections[1])
    admin_user.is_staff = True  # Django admin access, as seed_demo sets for admin1
    admin_user.save(update_fields=["is_staff"])
    client.force_login(admin_user)
    response = client.get(reverse("admin:core_decision_changelist"))
    assert response.status_code == 200 and "staff1" in response.content.decode()


# --- permissions ----------------------------------------------------------------------------


@pytest.fixture
def viewer(django_user_model):
    """A role that may view requests but not decide them."""
    group = Group.objects.create(name="Viewer")
    group.permissions.add(Permission.objects.get(codename="view_request"))
    user = django_user_model.objects.create_user("viewer1", password="pass-1234-word")
    user.groups.add(group)
    return user


def test_viewer_sees_the_screen_but_no_decision_controls(client, viewer, suggested):
    client.force_login(viewer)
    response = client.get(_url(suggested))
    html = response.content.decode()
    assert response.status_code == 200 and "Weekly schedule preview" in html
    assert 'value="approve"' not in html and "your role cannot decide" in html


def test_viewer_cannot_decide_even_by_posting_directly(client, viewer, suggested, sections):
    client.force_login(viewer)
    assert _decide(client, suggested, "approve", sections[1]).status_code == 403
    assert not Decision.objects.exists()


def test_user_without_role_cannot_open_the_screen(client, django_user_model, a_request):
    client.force_login(django_user_model.objects.create_user("norole", password="x-9-pass-word"))
    assert client.get(_url(a_request)).status_code == 403


def test_anonymous_user_is_sent_to_login(client, suggested, sections):
    posted = _decide(client, suggested, "approve", sections[1])
    for response in (client.get(_url(suggested)), posted):
        assert response.status_code == 302 and "login" in response["Location"]
    assert not Decision.objects.exists()


def test_decide_accepts_post_only(staff_client, suggested):
    assert staff_client.get(_url(suggested, "decide")).status_code == 405


def test_decide_requires_a_csrf_token(staff_user, suggested, sections):
    client = Client(enforce_csrf_checks=True)
    client.force_login(staff_user)
    assert _decide(client, suggested, "approve", sections[1]).status_code == 403
    assert not Decision.objects.exists()

"""New-term isolation, previewed files, shared resources and private student intake."""

import csv
import io
from datetime import timedelta

import pytest
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from core.models import Course, Request, Term
from workflow import services, setup_data
from workflow.models import CourseSeatBudget, Semester, StudentAccess
from workflow.setup_models import SemesterPreset, SemesterRoom, SemesterSetup, StudentSubmission

pytestmark = pytest.mark.django_db


@pytest.fixture
def draft(term):
    Semester.objects.create(term=term, forms_open=False)
    SemesterSetup.objects.create(term=term, intake_provider="internal", request_types=["capacity"])
    return term


def file_bytes(kind, rows):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(setup_data.HEADERS[kind])
    writer.writerows(rows)
    return out.getvalue().encode()


def load(term, kind, rows):
    parsed = setup_data.parse_file(kind, file_bytes(kind, rows), term)
    setup_data.apply_rows(kind, parsed, term)


def prepare(term):
    user = User.objects.create_user("student-one", password="student-test-password")
    load(term, "rooms", [["A 101", 60, "confirmed"]])
    load(
        term, "sections", [["EECE 310", "12345", "1", 40, 35, "A 101", "MWF", "09:00", "09:50", ""]]
    )
    load(term, "budgets", [["EECE 310", 12, ""]])
    load(term, "students", [[user.username, "CCE", "E3"]])
    load(term, "schedules", [[user.username, ""]])
    return user


def setup_url(term):
    return reverse("workflow:semester_setup", args=[term.pk])


def intake_url(term):
    return reverse("workflow:student_intake", args=[term.pk])


def test_create_reuses_only_defaults_and_starts_closed(client, admin_user, draft):
    user = prepare(draft)
    client.force_login(admin_user)
    client.post(setup_url(draft), {"action": "preset", "preset_name": "Usual", "usual": "on"})
    preset = SemesterPreset.objects.get()
    response = client.post(
        reverse("workflow:semester_create"),
        {"season": "spring", "year": 2027, "source": f"p:{preset.pk}"},
    )
    assert response.status_code == 302
    new = Term.objects.get(code="202820")
    assert new.name == "Spring 2027-2028"
    assert not new.workflow.forms_open and not new.setup.published
    assert new.setup_rooms.get().capacity == 60
    assert CourseSeatBudget.objects.get(term=new).seats == 12
    assert (
        not new.sections.exists() and not new.requests.exists() and not new.student_roster.exists()
    )
    assert new.workflow.opens_at is None
    SemesterRoom.objects.filter(term=new).update(capacity=70)
    assert draft.setup_rooms.get().capacity == 60
    preset.refresh_from_db()
    assert preset.rooms[0]["capacity"] == 60
    assert User.objects.filter(pk=user.pk).exists()
    duplicate = client.post(reverse("workflow:semester_create"), {"season": "spring", "year": 2027})
    assert "already exists" in duplicate.content.decode()
    assert Term.objects.filter(code="202820").count() == 1


def test_only_department_can_create_or_edit(client, staff_user, draft):
    assert client.get(reverse("workflow:semester_create")).status_code == 302
    client.force_login(staff_user)
    assert client.get(reverse("workflow:semester_create")).status_code == 403
    assert client.post(setup_url(draft), {"action": "open"}).status_code == 403


def test_import_preview_confirmation_replay_and_staleness(client, admin_user, draft):
    client.force_login(admin_user)
    raw = file_bytes("rooms", [["A 101", 60, "confirmed"]])

    def preview():
        response = client.post(
            setup_url(draft),
            {"action": "preview", "kind": "rooms", "file": SimpleUploadedFile("rooms.csv", raw)},
        )
        assert response.status_code == 302
        return client.session[f"semester_preview_{draft.pk}"]["token"]

    token = preview()
    assert not draft.setup_rooms.exists()
    html = client.get(setup_url(draft)).content.decode()
    assert "Nothing has been saved yet" in html
    client.post(setup_url(draft), {"action": "confirm", "token": token})
    assert draft.setup_rooms.get().capacity == 60
    client.post(setup_url(draft), {"action": "confirm", "token": token})
    assert draft.setup_rooms.count() == 1
    token = preview()
    draft.setup_rooms.update(capacity=61)
    response = client.post(setup_url(draft), {"action": "confirm", "token": token})
    assert "semester data changed" in response.content.decode()
    assert draft.setup_rooms.get().capacity == 61


@pytest.mark.parametrize(
    "kind,rows",
    [
        ("rooms", [["A", -1, "confirmed"]]),
        ("rooms", [["A", 60, "yes"]]),
        ("rooms", [["A", 60, "confirmed"], ["A", 50, "confirmed"]]),
        ("sections", [["EECE 310", "1", "1", 40, 0, "unknown", "MWF", "09:00", "10:00", ""]]),
        ("students", [["does-not-exist", "CCE", "E3"]]),
    ],
)
def test_bad_files_do_not_write(draft, kind, rows):
    with pytest.raises(ValidationError):
        setup_data.parse_file(kind, file_bytes(kind, rows), draft)
    assert not draft.sections.exists() and not draft.setup_rooms.exists()


def test_public_vacancies_shared_rooms_and_course_budget_are_separate(draft):
    prepare(draft)
    s = draft.sections.get()
    assert services.reserve_budget(s) == 20  # 60 room - 40 public, not 60 - 35 enrollment
    assert services.seat_balances(draft)[s.pk]["available"] == 12
    load(
        draft, "sections", [["EECE 410", "12346", "1", 15, 10, "A 101", "M", "09:30", "10:30", ""]]
    )
    s.refresh_from_db()
    assert services.reserve_budget(s) == 5  # overlap protects both public limits
    other = draft.sections.get(crn="12346")
    shared = set(services.resource_pools(s)) & set(services.resource_pools(other))
    assert shared and all(services.resource_pools(s)[key] == 5 for key in shared)
    assert services.assignable_capacity(draft, [s, other], services.seat_balances(draft), 100) <= 5


def test_sunday_sections_keep_confirmed_room_resources_and_valid_meetings(draft):
    from workflow.models import Meeting

    prepare(draft)
    load(
        draft, "sections", [["EECE 310", "12345", "1", 40, 35, "A 101", "U", "09:00", "09:50", ""]]
    )
    section = draft.sections.get()
    assert setup_data.section_ready(section)
    assert services.reserve_budget(section) == 20
    assert any(":U:" in key for key in services.resource_pools(section))
    Meeting(section=section, days="U", start_minute=540, end_minute=590).full_clean()


def test_room_refresh_cannot_reactivate_a_section_absent_from_resis(draft, admin_user):
    from workflow.resis_models import ResisSnapshot

    prepare(draft)
    load(
        draft, "sections", [["EECE 310", "12346", "2", 40, 35, "A 101", "TR", "10:00", "10:50", ""]]
    )
    removed = draft.sections.get(crn="12346")
    ResisSnapshot.objects.create(
        term=draft,
        applied=True,
        digest="e" * 64,
        source_updated_at=timezone.now(),
        courses=[{"crn": "12345", "course": "EECE 310"}],
    )
    setup_data.refresh_resources(draft)
    removed.refresh_from_db()
    assert removed.headroom.resources == [] and services.reserve_budget(removed) == 0
    roster = draft.student_roster.get()
    Request.objects.create(
        term=draft,
        student=roster.access.student,
        course=removed.course,
        requested_section=removed,
        error_type="capacity",
        submitted_at=timezone.now(),
    )
    plan = services.generate(draft, admin_user)
    item = plan.items.get()
    assert item.section.crn == "12345"
    item.section = removed
    item.save()
    assert any(
        "not in the latest RESIS catalog" in error for error in services.revalidate(plan)[item.pk]
    )


def test_uncertain_rooms_and_missing_budgets_prevent_opening(client, admin_user, draft):
    prepare(draft)
    client.force_login(admin_user)
    room = draft.setup_rooms.get()
    client.post(
        setup_url(draft),
        {"action": "room", "room_id": room.pk, "capacity": 60, "status": "uncertain"},
    )
    response = client.post(setup_url(draft), {"action": "open"})
    assert "Complete the setup checklist" in response.content.decode()
    assert not Semester.objects.get(term=draft).forms_open
    room.refresh_from_db()
    assert room.status == "uncertain"
    assert services.reserve_budget(draft.sections.get()) == 0


def test_student_form_requires_link_open_window_and_deduplicates(client, admin_user, draft):
    user = prepare(draft)
    outsider = User.objects.create_user("other-student")
    client.force_login(outsider)
    assert client.get(intake_url(draft)).status_code == 403
    client.force_login(user)
    course = draft.sections.get().course
    data = {"course": course.pk, "error_type": "capacity", "reason": "Required course"}
    client.post(intake_url(draft), data)
    assert not draft.requests.exists()
    client.force_login(admin_user)
    assert client.post(setup_url(draft), {"action": "open"}).status_code == 302
    client.force_login(user)
    assert client.get(reverse("core:home")).status_code == 200
    assert intake_url(draft) in client.get(reverse("core:home")).content.decode()
    response = client.post(intake_url(draft), data, follow=True)
    assert "Request received" in response.content.decode()
    client.post(intake_url(draft), data)
    assert draft.requests.count() == 1 and StudentSubmission.objects.count() == 1
    request = draft.requests.get()
    assert request.status == "pending" and request.granted_section_id is None
    assert not draft.plans.exists()
    assert request.submission.reason == "Required course"
    semester = Semester.objects.get(term=draft)
    semester.closes_at = timezone.now() - timedelta(seconds=1)
    semester.save()
    client.post(intake_url(draft), {**data, "reason": "changed"})
    assert request.submission.reason == "Required course"
    assert "currently closed" in client.get(intake_url(draft)).content.decode()


def test_student_cannot_choose_other_course_section_or_disallowed_type(client, draft):
    user = prepare(draft)
    load(
        draft, "sections", [["EECE 410", "12346", "1", 20, 0, "A 101", "TR", "10:00", "11:00", ""]]
    )
    Semester.objects.filter(term=draft).update(forms_open=True)
    SemesterSetup.objects.filter(term=draft).update(published=True)
    client.force_login(user)
    course = draft.sections.get(crn="12345").course
    other = draft.sections.get(crn="12346")
    response = client.post(
        intake_url(draft),
        {"course": course.pk, "requested_section": other.pk, "error_type": "capacity"},
    )
    assert "Choose a section of the selected course" in response.content.decode()
    client.post(intake_url(draft), {"course": course.pk, "error_type": "prereq"})
    assert not Request.objects.exists()


def test_roster_preserves_existing_verified_pseudonym_and_term_metadata(draft, student):
    user = User.objects.create_user("linked")
    access = StudentAccess.objects.create(user=user, student=student)
    load(draft, "students", [[user.username, "EE", "E4"]])
    link = draft.student_roster.get()
    student.refresh_from_db()
    assert link.access_id == access.pk and link.class_code == "E4"
    assert student.class_code == "E3"  # other semesters are unchanged


def test_timetable_confirmation_and_budget_groups(draft):
    user = prepare(draft)
    with pytest.raises(ValidationError):
        load(draft, "schedules", [[user.username, ""], [user.username, "12345"]])
    load(
        draft, "sections", [["EECE 410", "12346", "1", 20, 0, "A 101", "TR", "10:00", "11:00", ""]]
    )
    with pytest.raises(ValidationError):
        load(draft, "budgets", [["EECE 310", 10, "shared"], ["EECE 410", 11, "shared"]])
    load(draft, "budgets", [["EECE 310", 10, "shared"], ["EECE 410", 10, "shared"]])
    assert services.budget_policy(draft)[2][draft.sections.get(crn="12345").course_id] == 10


def test_form_settings_dates_and_imports_while_open(client, admin_user, draft):
    prepare(draft)
    client.force_login(admin_user)
    response = client.post(
        setup_url(draft),
        {
            "action": "settings",
            "form_title": "Requests",
            "request_types": ["capacity"],
            "opens_at": "2027-10-30T10:00",
            "closes_at": "2027-10-29T10:00",
        },
    )
    assert "Closing time must be after" in response.content.decode()
    client.post(setup_url(draft), {"action": "open"})
    response = client.post(
        setup_url(draft),
        {
            "action": "preview",
            "kind": "rooms",
            "file": SimpleUploadedFile("rooms.csv", file_bytes("rooms", [["B", 50, "confirmed"]])),
        },
    )
    assert "Close the student form" in response.content.decode()
    assert draft.setup_rooms.count() == 1


def test_templates_and_history_are_read_only(client, admin_user, draft):
    from workflow.history_models import HistoricalBatch

    client.force_login(admin_user)
    prepare(draft)
    for kind in setup_data.HEADERS:
        response = client.get(reverse("workflow:setup_template", args=[draft.pk, kind]))
        assert response.status_code == 200
        assert response.content.decode().splitlines()[0] == ",".join(setup_data.HEADERS[kind])
    HistoricalBatch.objects.create(term=draft, digest="a" * 64, counts={}, imported_by=admin_user)
    assert client.get(setup_url(draft)).status_code == 403
    assert client.post(setup_url(draft), {"action": "open"}).status_code == 403


def test_populated_templates_roundtrip_without_duplicates(client, admin_user, draft):
    prepare(draft)
    client.force_login(admin_user)
    for kind in setup_data.HEADERS:
        response = client.get(reverse("workflow:setup_template", args=[draft.pk, kind]))
        if kind == "meetings":
            continue  # no optional meetings were supplied
        rows = setup_data.parse_file(kind, response.content, draft)
        setup_data.apply_rows(kind, rows, draft)
    assert draft.sections.count() == 1
    assert draft.setup_rooms.count() == 1
    assert draft.student_roster.count() == 1
    assert CourseSeatBudget.objects.filter(term=draft).count() == 1


def test_inline_budget_updates_shared_family_and_handles_multiple_sections(
    client, admin_user, draft
):
    prepare(draft)
    load(
        draft,
        "sections",
        [
            ["EECE 310", "12346", "2", 20, 0, "A 101", "TR", "10:00", "11:00", ""],
            ["EECE 410", "12347", "1", 20, 0, "A 101", "TR", "11:00", "12:00", ""],
        ],
    )
    load(draft, "budgets", [["EECE 310", 10, "shared"], ["EECE 410", 10, "shared"]])
    client.force_login(admin_user)
    course = Course.objects.get(code="EECE 310")
    response = client.post(
        setup_url(draft), {"action": "budget", "course_id": course.pk, "seats": "8"}
    )
    assert response.status_code == 302
    assert list(CourseSeatBudget.objects.filter(term=draft).values_list("seats", flat=True)) == [
        8,
        8,
    ]


def test_form_opening_time_and_private_submission_list(client, admin_user, draft):
    user = prepare(draft)
    other = User.objects.create_user("second-student")
    load(draft, "students", [[other.username, "CCE", "E4"]])
    load(draft, "schedules", [[other.username, ""]])
    Semester.objects.filter(term=draft).update(
        forms_open=True, opens_at=timezone.now() + timedelta(days=1)
    )
    SemesterSetup.objects.filter(term=draft).update(published=True)
    course = draft.sections.get().course
    client.force_login(user)
    client.post(intake_url(draft), {"course": course.pk, "error_type": "capacity"})
    assert not draft.requests.exists()
    Semester.objects.filter(term=draft).update(opens_at=None)
    client.post(intake_url(draft), {"course": course.pk, "error_type": "capacity"})
    client.force_login(other)
    response = client.get(intake_url(draft))
    assert "You have not submitted any requests" in response.content.decode()
    assert list(response.context["submissions"]) == []
    assert client.get(reverse("workflow:requests") + f"?term={draft.pk}").status_code == 403


def test_hosted_intake_feeds_review_workflow_without_auto_approval(client, admin_user, draft):
    user = prepare(draft)
    client.force_login(admin_user)
    client.post(setup_url(draft), {"action": "open"})
    client.force_login(user)
    client.post(
        intake_url(draft), {"course": draft.sections.get().course_id, "error_type": "capacity"}
    )
    client.force_login(admin_user)
    client.post(setup_url(draft), {"action": "close"})
    plan = services.generate(draft, admin_user)
    item = plan.items.get()
    assert item.section_id == draft.sections.get().pk
    assert item.approval == "pending"
    assert not item.offers.exists()
    response = client.post(setup_url(draft), {"action": "open"})
    assert "already has a solution" in response.content.decode()
    assert not Semester.objects.get(term=draft).forms_open


def test_invalid_calendar_date_is_a_form_error(client, admin_user, draft):
    client.force_login(admin_user)
    response = client.post(
        setup_url(draft),
        {
            "action": "settings",
            "form_title": "Request",
            "request_types": ["capacity"],
            "opens_at": "2027-02-30T10:00",
        },
    )
    assert response.status_code == 200
    assert "Enter a valid date and time" in response.content.decode()


def test_guided_setup_shows_one_step_and_next_does_not_complete_it(client, admin_user, draft):
    client.force_login(admin_user)
    response = client.get(setup_url(draft))
    assert response.context["step"]["key"] == "catalog"
    assert len(response.context["steps"]) == 6
    assert b"Download budgets template" not in response.content
    response = client.get(setup_url(draft), {"step": "review"})
    assert response.context["step"]["key"] == "review"
    assert not response.context["inputs_ready"]
    assert not next(s for s in response.context["steps"] if s["key"] == "catalog")["complete"]
    assert not draft.workflow.forms_open and not draft.setup.published


def test_new_semester_entry_requires_setup_and_cannot_finish_with_missing_inputs(
    client, admin_user, staff_user, draft
):
    draft.setup.onboarding_complete = False
    draft.setup.save()
    entry = reverse("workflow:semester_onboarding", args=[draft.pk])
    dashboard = reverse("workflow:dashboard") + f"?term={draft.pk}"
    client.force_login(admin_user)
    assert client.get(dashboard).url == entry
    assert client.get(setup_url(draft)).url == entry
    page = client.get(entry, {"step": "review"})
    assert len(page.context["steps"]) == 5 and not page.context["initial_ready"]
    assert page.context["step"]["key"] == "catalog"  # Cannot skip unfinished setup.
    assert b'aria-label="Initial semester setup"' not in page.content
    assert b'type="button" disabled aria-describedby="setup-continue-hint">Continue' in page.content
    assert b"Finish this step to continue." in page.content
    assert b'aria-label="Main navigation"' not in page.content
    response = client.post(entry, {"action": "finish_setup"})
    assert b"Complete the setup checks" in response.content
    draft.setup.refresh_from_db()
    assert not draft.setup.onboarding_complete
    client.force_login(staff_user)
    assert client.get(entry).status_code == 403
    page = client.get(dashboard)
    assert page.status_code == 200 and b"department is setting up" in page.content


def test_existing_semesters_remain_accessible_without_initial_setup(client, admin_user, draft):
    client.force_login(admin_user)
    assert draft.setup.onboarding_complete
    assert client.get(reverse("workflow:dashboard"), {"term": draft.pk}).status_code == 200


def test_default_capacity_templates_include_synced_names_without_inventing_numbers(
    client, admin_user, draft
):
    prepare(draft)
    draft.setup_rooms.all().delete()
    CourseSeatBudget.objects.filter(term=draft).delete()
    client.force_login(admin_user)
    response = client.get(reverse("workflow:setup_template", args=[draft.pk, "rooms"]))
    assert list(csv.DictReader(io.StringIO(response.content.decode()))) == [
        {"room": "A 101", "capacity": "", "status": "uncertain"}
    ]
    response = client.get(reverse("workflow:setup_template", args=[draft.pk, "budgets"]))
    assert list(csv.DictReader(io.StringIO(response.content.decode()))) == [
        {"course": "EECE 310", "extra_seats": "", "budget_group": ""}
    ]
    response = client.get(setup_url(draft), {"step": "capacity"})
    assert response.context["budgets"][0]["seats"] == ""
    assert b"Save as the department" in response.content
    course = draft.sections.get().course
    client.post(
        setup_url(draft) + "?step=capacity",
        {"action": "budget", "course_id": course.pk, "seats": "0"},
    )
    assert CourseSeatBudget.objects.get(term=draft, course=course).seats == 0


def test_closed_synced_collection_moves_to_schedule_matching_before_requests_are_bound(
    client, admin_user, draft
):
    from workflow.google_intake_models import GoogleIntakeConnection
    from workflow.intake_defaults import default_schema
    from workflow.resis_models import ResisSnapshot

    prepare(draft)
    setup = draft.setup
    setup.intake_provider = "google_app"
    setup.form_schema = default_schema()
    setup.save()
    ResisSnapshot.objects.create(
        term=draft,
        applied=True,
        digest="c" * 64,
        source_updated_at=timezone.now(),
        courses=[{"crn": "12345", "course": "EECE 310"}],
    )
    from workflow.google_intake import definition

    connection = GoogleIntakeConnection.objects.create(
        term=draft,
        deployment_url="https://script.google.com/macros/s/test/exec",
        definition_digest=definition(draft)["version"],
        opened_at=timezone.now() - timedelta(hours=2),
        closed_at=timezone.now(),
        last_sync_at=timezone.now(),
    )
    client.force_login(admin_user)
    response = client.get(setup_url(draft))
    assert response.context["step"]["key"] == "schedules"
    assert not draft.requests.exists()  # Matching happens after the department upload.
    assert not response.context["inputs_ready"]
    connection.definition_digest = "old-version"
    connection.save()
    response = client.get(setup_url(draft))
    assert response.context["step"]["key"] == "form"

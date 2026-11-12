import copy
import hashlib
import json
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from core.models import Section, Term
from workflow import services
from workflow.history_models import HistoricalBatch
from workflow.models import CourseSeatBudget, Plan, SeatHeadroom
from workflow.resis import ResisError, receive
from workflow.resis_models import ResisConnection, ResisSnapshot

pytestmark = pytest.mark.django_db


def test_automatic_pairing_is_staff_only_csrf_protected_and_single_use(
    client, term, admin_user, staff_user
):
    from django.test import Client

    url = reverse("workflow:resis", args=[term.pk])
    client.force_login(staff_user)
    assert client.post(url, {"action": "auto_pair"}).status_code == 403
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(admin_user)
    assert strict.post(url, {"action": "auto_pair"}).status_code == 403
    strict.get(url)
    csrf = strict.cookies["csrftoken"].value
    response = strict.post(url, {"action": "auto_pair"}, HTTP_X_CSRFTOKEN=csrf)
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    code = response.json()["code"]
    connection = ResisConnection.objects.get(term=term)
    assert connection.pairing_hash == hashlib.sha256(code.encode()).hexdigest()
    bridge = reverse("workflow:resis_bridge", args=["pair"])
    paired = client.post(bridge, json.dumps({"code": code}), content_type="application/json")
    assert paired.status_code == 200
    assert (
        client.post(bridge, json.dumps({"code": code}), content_type="application/json").status_code
        == 403
    )


def payload():
    return {
        "time": timezone.localtime().strftime("%b %d %Y, %H:%M:%S"),
        "semester": "Spring 2025-2026",
        "courses": {
            "21301": {
                "crn": "21301",
                "subject": "EECE",
                "num": "490",
                "section": "1",
                "title": "Machine Learning",
                "mainProf": "Instructor",
                "seats": {"capacity": "35", "reserved": "34"},
                "sessions": [
                    {
                        "days": "MWF",
                        "start": "09:00",
                        "end": "09:50",
                        "location": "IOEC 224B",
                        "type": "Lecture",
                        "instructor": "Instructor",
                    }
                ],
            }
        },
    }


def test_source_counts_copy_without_inventing_seats_or_changing_budget(term, course, sections):
    budget = CourseSeatBudget.objects.create(term=term, course=course, seats=7)
    result = receive(term, payload())
    assert result.applied and len(result.courses) == 1
    budget.refresh_from_db()
    assert budget.seats == 7
    source = SeatHeadroom.objects.get(section=sections[0])
    assert source.enrolled == 34 and source.public_capacity == 35
    assert source.seats_left is None
    assert source.resources == []
    sections[0].refresh_from_db()
    assert services.reserve_budget(sections[0]) == 0


def test_duplicate_delivery_is_idempotent_and_final_student_schedule_unchanged(
    term, sections, student
):
    student.current_sections.add(sections[0])
    source = payload()
    a = receive(term, source)
    b = receive(term, source)
    assert a.pk == b.pk and ResisSnapshot.objects.count() == 1
    assert list(student.current_sections.all()) == [sections[0]]


def test_recreated_semester_reuses_orphan_headroom_without_restoring_old_room_allowances(
    term, course, sections
):
    old = SeatHeadroom.objects.create(
        term_name=term.name,
        crn="21301",
        course_label="EECE 490-1",
        request_count=0,
        source_digest="old",
        captured_on=timezone.localdate(),
        room_capacity=100,
        seats_left=50,
        resources=[{"left": 50}],
    )
    result = receive(term, payload())
    assert result.applied
    old.refresh_from_db()
    assert old.section_id == sections[0].pk
    assert old.enrolled == 34 and old.public_capacity == 35
    assert old.resources == [] and old.seats_left is None
    assert SeatHeadroom.objects.filter(term_name=term.name, crn="21301").count() == 1


def test_matching_headroom_cannot_be_taken_from_another_live_semester(term, course):
    other = Term.objects.create(code="202820", name="Other semester", term_type="spring")
    section = Section.objects.create(term=other, course=course, crn="21301", number="1")
    old = SeatHeadroom.objects.create(
        section=section,
        term_name=term.name,
        crn="21301",
        course_label="EECE 490-1",
        request_count=0,
        source_digest="old",
        captured_on=timezone.localdate(),
    )
    with pytest.raises(ResisError, match="another section"):
        receive(term, payload())
    old.refresh_from_db()
    assert old.section_id == section.pk
    assert not term.sections.exists() and not term.resis_snapshots.exists()


@pytest.mark.parametrize(
    "change", ["wrong_term", "empty", "personal", "bad_time", "negative", "bad_meeting"]
)
def test_invalid_response_cannot_partially_update_timetable(term, change):
    p = payload()
    if change == "wrong_term":
        p["semester"] = "Fall 2025-2026"
    if change == "empty":
        p["courses"] = {}
    if change == "personal":
        p["registered"] = {"private": True}
    if change == "bad_time":
        p["time"] = "unknown"
    if change == "negative":
        p["courses"]["21301"]["seats"]["reserved"] = "-1"
    if change == "bad_meeting":
        p["courses"]["21301"]["sessions"][0]["end"] = "08:00"
    with pytest.raises(ResisError):
        receive(term, p)
    assert not Section.objects.filter(term=term).exists()
    assert not ResisSnapshot.objects.exists()


def test_older_or_conflicting_source_is_rejected(term):
    p = payload()
    receive(term, p)
    older = copy.deepcopy(p)
    older["time"] = (timezone.localtime() - timedelta(days=1)).strftime("%b %d %Y, %H:%M:%S")
    with pytest.raises(ResisError):
        receive(term, older)
    conflict = copy.deepcopy(p)
    conflict["courses"]["21301"]["seats"]["reserved"] = "33"
    with pytest.raises(ResisError):
        receive(term, conflict)
    assert ResisSnapshot.objects.count() == 1


def test_history_remains_read_only(term, admin_user):
    HistoricalBatch.objects.create(term=term, imported_by=admin_user, digest="x")
    s = receive(term, payload())
    assert not s.applied
    assert not Section.objects.filter(term=term).exists()


def test_new_snapshot_invalidates_plan_and_blocks_stale_regeneration(term, admin_user):
    before = services.source_digest(term)
    Plan.objects.create(
        term=term, version=1, actor=admin_user, solver_status="ready", input_digest=before
    )
    s = receive(term, payload())
    assert not s.applied and services.source_digest(term) != before
    with pytest.raises(services.WorkflowError, match="RESIS"):
        services.generate(term, admin_user)


def test_unchanged_refresh_preserves_plan_fingerprint(term, admin_user):
    source = payload()
    source["time"] = (timezone.localtime() - timedelta(minutes=1)).strftime("%b %d %Y, %H:%M:%S")
    receive(term, source)
    before = services.source_digest(term)
    Plan.objects.create(
        term=term, version=1, actor=admin_user, solver_status="ready", input_digest=before
    )
    source["time"] = timezone.localtime().strftime("%b %d %Y, %H:%M:%S")
    assert receive(term, source).applied
    assert services.source_digest(term) == before


def pair(client, term, admin_user):
    client.force_login(admin_user)
    response = client.post(reverse("workflow:resis", args=[term.pk]), {"action": "pair"})
    code = response.context["pairing"]
    assert "no-store" in response["Cache-Control"]
    response = client.post(
        reverse("workflow:resis_bridge", args=["pair"]),
        data=json.dumps({"code": code}),
        content_type="application/json",
    )
    assert response.status_code == 200
    return code, response.json()["token"]


def test_pairing_is_single_use_scoped_and_revocable(client, term, admin_user):
    code, token = pair(client, term, admin_user)
    conn = ResisConnection.objects.get(term=term)
    assert conn.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert conn.token_hash != token and conn.pairing_hash == ""
    pair_url = reverse("workflow:resis_bridge", args=["pair"])
    assert (
        client.post(
            pair_url, data=json.dumps({"code": code}), content_type="application/json"
        ).status_code
        == 403
    )
    url = reverse("workflow:resis_bridge", args=["snapshot"])
    assert (
        client.post(url, data=json.dumps(payload()), content_type="application/json").status_code
        == 403
    )
    assert (
        client.post(
            url,
            data=json.dumps(payload()),
            content_type="application/json",
            HTTP_AUTHORIZATION="Bearer " + token,
        ).status_code
        == 200
    )
    client.post(reverse("workflow:resis", args=[term.pk]), {"action": "disconnect"})
    assert (
        client.post(
            url,
            data=json.dumps(payload()),
            content_type="application/json",
            HTTP_AUTHORIZATION="Bearer " + token,
        ).status_code
        == 403
    )


def test_revoked_staff_access_stops_connector(client, term, admin_user):
    _, token = pair(client, term, admin_user)
    admin_user.is_active = False
    admin_user.save()
    r = client.post(
        reverse("workflow:resis_bridge", args=["snapshot"]),
        data=json.dumps(payload()),
        content_type="application/json",
        HTTP_AUTHORIZATION="Bearer " + token,
    )
    assert r.status_code == 403 and not ResisSnapshot.objects.exists()


def test_bridge_cors_is_limited_to_chrome_extensions(client):
    url = reverse("workflow:resis_bridge", args=["pair"])
    r = client.options(url, HTTP_ORIGIN="https://other.example")
    assert "Access-Control-Allow-Origin" not in r
    origin = "chrome-extension://" + "a" * 32
    assert client.options(url, HTTP_ORIGIN=origin)["Access-Control-Allow-Origin"] == origin


def test_all_departments_are_schedule_choices_only_and_upgrade_same_timestamp(term, sections):
    from types import SimpleNamespace

    from workflow.google_forms import definition, parsed_answers
    from workflow.intake_defaults import default_schema
    from workflow.intake_schema import submission_answers
    from workflow.setup_forms import StudentRequestForm
    from workflow.setup_models import SemesterSetup

    source = payload()
    receive(term, source)
    # The upgraded connector must accept the same source timestamp without
    # permitting changed EECE counts to slip through the conflict check.
    source["courses"]["21999"] = {
        **copy.deepcopy(source["courses"]["21301"]),
        "crn": "21999",
        "subject": "MATH",
        "num": "201",
        "title": "Calculus",
    }
    snapshot = receive(term, source)
    assert snapshot.applied and len(snapshot.courses) == 2
    assert not Section.objects.filter(course__code="MATH 201").exists()
    assert not SeatHeadroom.objects.filter(section__course__code="MATH 201").exists()
    schema = default_schema()
    schema["department_schedules"] = False
    for key in ("current_schedule", "schedule_status", "other_courses"):
        schema["fields"][key]["enabled"] = True
    setup = SemesterSetup.objects.create(term=term, form_schema=schema, request_types=["capacity"])
    data = {
        "course": sections[0].course_id,
        "error_type": "capacity",
        "student_id": "202500015",
        "mobile_number": "+961 3 123 456",
        "major": "CCE",
        "year_level": "SR",
        "request_purpose": "capacity",
        "schedule_status": "listed",
        "current_schedule": ["resis:21999"],
        "repeat_status": "first_time",
        "required_this_term": "yes",
        "graduation_term": "Not sure",
        "confirmation": "yes",
    }
    form = StudentRequestForm(data, term=term, setup=setup)
    assert form.is_valid(), form.errors
    assert all(c.code.startswith("EECE ") for c in form.fields["course"].queryset)
    answer = next(
        a for a in submission_answers(form, setup.form_schema) if a["id"] == "current_schedule"
    )
    assert answer["value"] == ["resis:21999"] and "MATH 201" in answer["display"]
    d = definition(term)
    assert not any("MATH" in label for label in d["section_ids"])
    assert "21999" in d["schedule_crns"]
    qid = next(qid for qid, key in d["mapping"].items() if key == "current_schedule")
    parsed = parsed_answers(
        SimpleNamespace(
            definition=d,
            payload={"answers": {qid: {"textAnswers": {"answers": [{"value": "21999"}]}}}},
        )
    )
    assert parsed.getlist("current_schedule") == ["resis:21999"]
    data["current_schedule"] = ["resis:99999"]
    assert "current_schedule" in StudentRequestForm(data, term=term, setup=setup).errors
    source["courses"]["21301"]["seats"]["reserved"] = "33"
    with pytest.raises(ResisError):
        receive(term, source)


def test_semester_catalog_can_exceed_old_eece_only_limit(term):
    source = payload()
    row = source["courses"]["21301"]
    for n in range(1000):
        crn = str(30000 + n)
        source["courses"][crn] = {**copy.deepcopy(row), "crn": crn, "subject": "ENGL", "num": "203"}
    result = receive(term, source)
    assert result.applied and len(result.courses) == 1001
    assert Section.objects.filter(term=term).count() == 1

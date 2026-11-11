"""Historical imports preserve evidence, semester boundaries and post-decision observations."""

import csv

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse

from core.models import Student, Term
from tests import test_workflow
from workflow import services
from workflow.history_models import HistoricalBatch, HistoricalRequest
from workflow.management.commands.import_semester_history import DECISION_FIELDS, REQUEST_FIELDS
from workflow.models import Offer

inventory_setup = test_workflow.ready
pytestmark = pytest.mark.django_db


def write_history(tmp_path, request):
    other = Term.objects.create(code="202710", name="Fall 2026-2027", term_type="fall")
    requests = []
    decisions = []
    for index, (term, outcome, source, confidence) in enumerate(
        [
            (request.term, "rejected", "staff_note", "high"),
            (request.term, "not_placed", "schedule", "low"),
            (request.term, "placed_requested", "staff_note", "high"),
            (other, "unresolved", "", ""),
        ],
        1,
    ):
        student = f"S-{index:010d}"
        row = {key: "" for key in REQUEST_FIELDS}
        row.update(
            term_code=term.code,
            request_id=str(index),
            student=student,
            course=request.course.code,
            major="ECE",
            class_code="E3" if term == request.term else "E4",
            error_type="capacity",
            requested_crn=request.requested_section.crn,
            start_time="2026-01-20 09:30:00",
            has_petition="False",
            n_submissions="1",
        )
        requests.append(row)
        decision = {key: "" for key in DECISION_FIELDS}
        decision.update(
            term_code=term.code,
            request_id=str(index),
            student=student,
            course=request.course.code,
            outcome=outcome,
            label_source=source,
            label_confidence=confidence,
            placed_crn=request.requested_section.crn if index == 3 else "",
            in_schedule_file="True" if index in (2, 3) else "False",
            schedule_disagrees="False",
        )
        decisions.append(decision)
    tables = {
        "requests": requests,
        "decisions": decisions,
        "enrollments": [
            dict(
                term_code=request.term.code,
                student=requests[2]["student"],
                course=request.course.code,
                crn=request.requested_section.crn,
            )
        ],
        "enrollment_meetings": [
            dict(
                term_code=request.term.code,
                student=requests[2]["student"],
                crn=request.requested_section.crn,
                course=request.course.code,
                days="MWF",
                start_minute="540",
                end_minute="590",
            )
        ],
        "overrides": [
            dict(
                term_code=request.term.code,
                student=requests[2]["student"],
                course=request.course.code,
                crn=request.requested_section.crn,
                override_code="CAPACITY",
                used="True",
                activity_date="2026-01-21",
            )
        ],
    }
    for name, rows in tables.items():
        with (tmp_path / (name + ".csv")).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    return other


def test_historical_import_is_versioned_idempotent_and_never_creates_live_decisions(
    inventory_setup, tmp_path, admin_user, client
):
    request = inventory_setup
    other = write_history(tmp_path, request)
    student_count = Student.objects.count()
    call_command("import_semester_history", str(tmp_path))
    assert not HistoricalBatch.objects.exists()
    call_command("import_semester_history", str(tmp_path), apply=True)
    first = HistoricalRequest.objects.filter(batch__term=request.term).order_by("pk").first()
    call_command("import_semester_history", str(tmp_path), apply=True)
    assert HistoricalBatch.objects.count() == 2
    assert HistoricalRequest.objects.count() == 4
    assert Student.objects.count() == student_count
    assert not Offer.objects.exists()
    assert not request.term.plans.exists()
    with pytest.raises(services.WorkflowError, match="historical"):
        services.generate(request.term, admin_user)
    client.force_login(admin_user)
    for code in ("dashboard", "solutions", "tracking"):
        response = client.get(reverse("workflow:" + code), {"term": request.term_id})
        assert response.status_code == 200
        assert (
            b"Historical records" in response.content or b"historical records" in response.content
        )
    dashboard = client.get(reverse("workflow:dashboard"), {"term": request.term_id})
    assert dashboard.context["count"] == dashboard.context["students"] == 3
    assert (
        client.get(reverse("workflow:solutions"), {"term": other.pk})
        .context["page"]
        .paginator.count
        == 1
    )
    assert (
        client.get(
            reverse("workflow:history_request", args=[first.pk]), {"term": other.pk}
        ).status_code
        == 404
    )
    low = HistoricalRequest.objects.get(outcome="not_placed")
    detail = client.get(
        reverse("workflow:history_request", args=[low.pk]), {"term": request.term_id, "drawer": "1"}
    )
    assert b"not a recorded staff rejection" in detail.content
    assert b"Approve" not in detail.content
    placed = HistoricalRequest.objects.get(outcome="placed_requested")
    detail = client.get(
        reverse("workflow:history_request", args=[placed.pk]), {"term": request.term_id}
    )
    assert b"Present in final schedule" in detail.content
    assert b"09:30" in detail.content
    assert b"CAPACITY" in detail.content
    assert b"09:00" in detail.content
    path = tmp_path / "requests.csv"
    path.write_text(path.read_text().replace(",ECE,", ",ENG,"), encoding="utf-8")
    call_command("import_semester_history", str(tmp_path), apply=True)
    assert HistoricalBatch.objects.count() == 4
    assert HistoricalBatch.objects.filter(active=True).count() == 2
    assert HistoricalRequest.objects.count() == 8
    assert (
        client.get(
            reverse("workflow:history_request", args=[first.pk]), {"term": request.term_id}
        ).status_code
        == 404
    )


def test_history_rejects_invalid_identity_before_any_write(inventory_setup, tmp_path):
    write_history(tmp_path, inventory_setup)
    path = tmp_path / "requests.csv"
    path.write_text(
        path.read_text().replace("S-0000000001", "not-an-anonymized-id"), encoding="utf-8"
    )
    with pytest.raises(CommandError, match="anonymized"):
        call_command("import_semester_history", str(tmp_path), apply=True)
    assert not HistoricalBatch.objects.exists()


def test_source_marked_duplicates_are_excluded_from_all_normal_views(
    inventory_setup, tmp_path, client, admin_user
):
    from django.db import IntegrityError, transaction

    request = inventory_setup
    write_history(tmp_path, request)
    call_command("import_semester_history", str(tmp_path), apply=True)
    original = HistoricalRequest.objects.filter(batch__term=request.term).first()
    HistoricalRequest.objects.create(
        batch=original.batch,
        source_id="duplicate-row",
        student=original.student,
        course=original.course,
        outcome="duplicate",
        error_type="capacity",
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        HistoricalRequest.objects.create(
            batch=original.batch,
            source_id="repeated-active-request",
            student=original.student,
            course=original.course,
            outcome="rejected",
        )
    client.force_login(admin_user)
    dashboard = client.get(reverse("workflow:dashboard"), {"term": request.term_id})
    assert dashboard.context["count"] == 3
    assert dashboard.context["duplicate_count"] == 1
    for name in ("solutions", "tracking"):
        page = client.get(reverse("workflow:" + name), {"term": request.term_id}).context["page"]
        assert page.paginator.count == 3
        assert not any(row.outcome == "duplicate" for row in page)
    courses = client.get(reverse("workflow:requests"), {"term": request.term_id}).context["courses"]
    assert courses[0].request_count == 3
    detail = client.get(
        reverse("workflow:history_request", args=[original.pk]), {"term": request.term_id}
    )
    assert detail.context["other_requests"].count() == 1
    assert original.batch.requests.filter(outcome="duplicate").count() == 1

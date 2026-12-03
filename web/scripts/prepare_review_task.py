"""Create a new synthetic UI verification database; never reset an existing semester."""

import argparse
import hashlib
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="NEW private working directory")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    config = {
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "DATABASE_URL": "sqlite:///" + (output / "review.sqlite3").as_posix(),
        "SECRET_KEY": secrets.token_hex(32), "DEBUG": "True",
        "CELERY_TASK_ALWAYS_EAGER": "True", "WORKFLOW_EMAIL_ENABLED": "False",
        "EMAIL_BACKEND": "django.core.mail.backends.locmem.EmailBackend",
        "CAPSIS_PRIVATE_STORAGE": str(output / "private-storage"),
        "ALLOWED_HOSTS": "localhost,127.0.0.1,testserver",
    }
    os.environ.update(config)
    subprocess.run([sys.executable, str(WEB / "manage.py"), "migrate", "--noinput",
                    "--verbosity", "0"], cwd=WEB, check=True)
    sys.path.insert(0, str(WEB))
    import django

    django.setup()
    from django.contrib.auth.models import Group, User
    from django.utils import timezone

    from accounts.roles import ADMIN
    from core.models import Course, Request, Section, Student, Term
    from workflow import demo_tree, pr70, services, setup_data
    from workflow.models import Audit, Meeting, SeatHeadroom
    from workflow.resis_models import ResisSnapshot
    from workflow.schedule_models import DepartmentSchedule, ScheduleBatch
    from workflow.setup_models import SemesterRoom, SemesterSetup, StudentSubmission

    password = secrets.token_urlsafe(24)
    actor = User.objects.create_user("reviewer_admin", password=password)
    actor.groups.add(Group.objects.get(name=ADMIN))
    term = Term.objects.create(code="202710", name="Fall 2026-2027", term_type="fall",
                               is_active=True)
    SemesterSetup.objects.create(term=term, form_schema={"department_schedules": True},
                                 onboarding_complete=True, intake_provider="internal")
    courses = {code: Course.objects.create(code=code, title=title, level=level)
               for code, title, level in (
                   ("EECE 490", "Synthetic review course", 400),
                   ("EECE 690", "Synthetic cross-listed course", 600),
                   ("ENGL 203", "Synthetic existing course", 200))}
    rooms = {"Review Shared 101": 40, "Review Room 202": 20, "Review Room 303": 20}
    for room, capacity in rooms.items():
        SemesterRoom.objects.create(term=term, room=room, capacity=capacity, status="confirmed")
    sections = []
    now = timezone.now()
    for code, number, crn, room, days, start, end, public, enrolled in (
        ("EECE 490", "1", "99001", "Review Shared 101", "M", 540, 590, 25, 25),
        ("EECE 490", "2", "99002", "Review Room 202", "T", 600, 650, 18, 18),
        ("EECE 690", "1", "99601", "Review Shared 101", "M", 540, 590, 10, 8),
        ("ENGL 203", "1", "99003", "Review Room 303", "M", 660, 710, 20, 1),
    ):
        section = Section.objects.create(term=term, course=courses[code], crn=crn, number=number,
                                          room=room, days=days, start_minute=start, end_minute=end,
                                          capacity=public, room_capacity=rooms[room])
        Meeting.objects.create(section=section, days=days, start_minute=start,
                                end_minute=end, room=room)
        SeatHeadroom.objects.create(section=section, term_name=term.name, crn=crn,
                                     course_label=code, request_count=int(crn == "99001"),
                                     enrolled=enrolled, public_capacity=public, room=room,
                                     room_capacity=rooms[room], seats_left=rooms[room] - enrolled,
                                     captured_on=now.date(), source_digest="synthetic-ui-task")
        sections.append(section)
    setup_data.refresh_resources(term)
    student = Student.objects.create(pseudonym="UI-DEMO-01", major="ECE", class_code="E4",
                                     class_level=4)
    student.current_sections.add(sections[3])
    row = Request.objects.create(term=term, course=courses["EECE 490"], student=student,
                                  requested_section=sections[0], error_type="capacity",
                                  submitted_at=now)
    reference = "UI-REQUEST-001"
    StudentSubmission.objects.create(request=row, answers=[
        {"id": "replay_reference", "value": reference},
        {"id": "replay_source", "value": demo_tree.SUBMISSION_SOURCE},
        {"id": "preferred_sections", "value": [sections[0].pk]},
        {"id": "any_section", "value": "no"},
        {"id": "note", "value": "Synthetic verification case; no real student data."},
    ])
    catalog = [{"crn": section.crn, "course": section.course.code, "number": section.number,
                "room": section.room,
                "meetings": [{"days": m.days, "start": m.start_minute, "end": m.end_minute}
                             for m in services.meetings(section)]} for section in sections]
    snapshot = ResisSnapshot.objects.create(
        term=term, source_updated_at=now, digest="synthetic-ui-task", courses=catalog, applied=True)
    batch = ScheduleBatch.objects.create(term=term, snapshot=snapshot, uploaded_by=actor,
                                          captured_at=now, source_name="Synthetic UI task",
                                          digest="synthetic-ui-task", stats={})
    key = hashlib.sha256(b"synthetic-ui-student").hexdigest()
    DepartmentSchedule.objects.create(term=term, student=student, student_key=key,
                                        batch=batch, crns=["99003"], profile={})
    for action, data in (
        ("historical_requests_replayed", {"source": demo_tree.IMPORT_SOURCE, "synthetic": True}),
        ("historical_replay_identity_match", {"schedule_keys": {student.pseudonym: key},
                                               "synthetic": True}),
        ("historical_demo_registrations", {"sha256": batch.digest, "synthetic": True}),
        ("semester_onboarding_completed", {"synthetic": True}),
    ):
        Audit.objects.create(term=term, actor=actor, action=action, data=data)
    features = {"major": "ECE", "class_level": 4, "submit_rank": 1,
                "course_total_requests_per_seat": 1 / 43, "asked_fill_rank": 1,
                "asked_room_seats_left_at_open": 7, "course_unmet_room": -8,
                "requested_crn_requests": 0, "higher_priority_competitors": 0,
                "clash_free_alternatives": 1}
    artifact = json.loads(demo_tree.ARTIFACT.read_bytes())
    paired = {"term": term.code, "allocator_revision": pr70.REVISION,
              "fitted_artifact_sha256": pr70.FITTED_SHA256,
              "artifact_sha256": hashlib.sha256(
                  demo_tree.ARTIFACT.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
              "requests": {reference: {"student": student.pseudonym, "course": row.course.code,
                                        "features": features}}}
    (output / "inputs.json").write_text(json.dumps(paired, indent=2), encoding="utf-8")
    expected = {"synthetic": True, "term_pk": term.pk, "request_pk": row.pk,
                "course_pk": row.course_id, "undergraduate_section_pk": sections[0].pk,
                "graduate_section_pk": sections[2].pk, "student_pk": student.pk,
                "model_decision": demo_tree.explain(features, artifact)[0],
                "shared_available_before": 7, "shared_available_after_agree": 6,
                "actual_registration_created": False, "email_sent": False}
    (output / "expected.json").write_text(json.dumps(expected, indent=2), encoding="utf-8")
    (output / "login.json").write_text(json.dumps({"username": actor.username,
                                                    "password": password}), encoding="utf-8")
    wrapper = f'''import os, sys
from pathlib import Path
os.environ.update({config!r})
sys.path.insert(0, {str(WEB)!r})
import django
django.setup()
from django.conf import settings
settings.SESSION_COOKIE_NAME = 'capsis_criterion10_session'
settings.CSRF_COOKIE_NAME = 'capsis_criterion10_csrf'
from workflow import demo_tree
demo_tree.PREPARED_INPUTS = Path({str(output / "inputs.json")!r})
from django.core.management import execute_from_command_line
execute_from_command_line(sys.argv)
'''
    (output / "manage.py").write_text(wrapper, encoding="utf-8")
    print(json.dumps(expected, indent=2))
    print("Login credentials are in the private output directory, not printed or published.")


if __name__ == "__main__":
    main()

"""Export minimal, private evaluation facts; never publish the resulting bundle."""

import csv
import hashlib
import io
import json
import subprocess
from pathlib import Path

from django.core import serializers
from django.core.management.base import BaseCommand, CommandError

from core.models import Course, Request, Section, Student, Term
from workflow import demo_tree, pr70, services
from workflow.department_schedules import review_schedule
from workflow.models import Meeting, SeatHeadroom, SectionRestriction
from workflow.setup_models import SemesterRoom, StudentSubmission

ROOT = Path(__file__).resolve().parents[4]
RUNTIME_FILES = [
    "web/workflow/demo_tree.py", "web/workflow/pr70.py", "web/workflow/pr70_runner.py",
    "web/workflow/physical_capacity.py", "web/workflow/services.py",
    "web/workflow/application_evidence.py", "web/workflow/department_schedules.py",
    "web/workflow/management/commands/audit_pipeline_evidence.py",
    "web/workflow/pr70_vendor/manifest.json", "web/workflow/model_artifacts/pr70_tree.json",
    "web/requirements.txt", "web/requirements-reproduction.txt",
    "web/requirements-reviewer-constraints.txt", "scripts/reproduce_fall.py",
]


def digest(path, *, normalized=False):
    data = path.read_bytes()
    return hashlib.sha256(data.replace(b"\r\n", b"\n") if normalized else data).hexdigest()


def export(term, inputs, outcomes, expected_path, output):
    if output.exists():
        raise CommandError("Choose a new private output directory.")
    roster = demo_tree._roster(term)
    paired = json.loads(inputs.read_bytes())
    if not roster or set(roster) != set(paired["requests"]):
        raise CommandError("The complete paired cohort must be present.")
    if (paired.get("artifact_sha256") != digest(demo_tree.ARTIFACT, normalized=True)
            or paired.get("term") != term.code
            or paired.get("allocator_revision") != pr70.REVISION
            or paired.get("fitted_artifact_sha256") != pr70.FITTED_SHA256):
        raise CommandError("The input bundle is not paired with the frozen release.")
    students = {row.student_id: row.student for row in roster.values()}
    names = {pk: f"REVIEW-{index:04d}" for index, pk in enumerate(sorted(students), 1)}
    expected = json.loads(expected_path.read_bytes())
    if expected["summary"]["tree_allocator"]["requests"] != len(roster):
        raise CommandError("Expected results use a different cohort.")
    fixture = []

    def add(queryset):
        entries = json.loads(serializers.serialize("json", queryset))
        fixture.extend(entries)
        return entries

    add(Term.objects.filter(pk=term.pk))
    add(Course.objects.filter(sections__term=term).distinct())
    add(Section.objects.filter(term=term))
    section_ids = set(term.sections.values_list("pk", flat=True))
    for entry in add(Student.objects.filter(pk__in=students)):
        entry["fields"]["pseudonym"] = names[entry["pk"]]
        entry["fields"]["current_sections"] = [
            pk for pk in entry["fields"]["current_sections"] if pk in section_ids]
    add(Request.objects.filter(pk__in=[row.pk for row in roster.values()]))
    add(Meeting.objects.filter(section__term=term))
    for entry in add(SeatHeadroom.objects.filter(section__term=term)):
        fields = entry["fields"]
        note = fields["note"].lower()
        fields["note"] = " ".join(token for token in ("?", "check whether", "shared")
                                    if token in note)
        if fields["resources"] is not None:
            fields["resources"] = [
                {k: v for k, v in resource.items()
                 if k in {"key", "room", "status", "left", "capacity"}}
                for resource in fields["resources"]]
    for entry in add(SectionRestriction.objects.filter(section__term=term)):
        entry["fields"]["reason"] = ""
    add(SemesterRoom.objects.filter(term=term))
    for entry in add(StudentSubmission.objects.filter(request__term=term)):
        fields = entry["fields"]
        fields["user"], fields["reason"] = None, ""
        fields["answers"] = [{"id": a["id"], "value": a.get("value")}
                             for a in fields["answers"] if a.get("id") in {
                                 "replay_reference", "replay_source", "preferred_sections",
                                 "any_section"}]
    for reference, row in roster.items():
        item = paired["requests"][reference]
        if (item["student"], item["course"]) != (row.student.pseudonym, row.course.code):
            raise CommandError("The original input identity does not match the database.")
        item["student"] = names[row.student_id]

    stamp = "2026-12-03T00:00:00Z"  # Transport metadata only, not a source observation.
    fixture.append({"model": "auth.user", "pk": 1, "fields": {
        "username": "evaluation-disabled", "password": "!", "is_active": False,
        "is_staff": False, "is_superuser": False, "date_joined": stamp}})
    catalog, schedules, no_fixed = {}, [], set()
    for pk, student in sorted(students.items()):
        current, _, _, missing = review_schedule(student, term)
        if missing:
            continue
        for section in current:
            record = {"crn": section.crn, "course": section.course.code,
                      "number": section.number, "meetings": [
                          {"days": m.days, "start": m.start_minute, "end": m.end_minute}
                          for m in services.meetings(section)]}
            if section.crn in catalog and catalog[section.crn] != record:
                raise CommandError("Conflicting resolved schedule facts require review.")
            catalog[section.crn] = record
            if getattr(section, "no_fixed_time", False):
                no_fixed.add(section.crn)
        schedules.append({"model": "workflow.departmentschedule", "pk": len(schedules) + 1,
                          "fields": {"term": term.pk, "student": pk, "batch": 1,
                                     "student_key": hashlib.sha256(names[pk].encode()).hexdigest(),
                                     "crns": [s.crn for s in current], "profile": {}}})
    fixture.extend([
        {"model": "workflow.semestersetup", "pk": 1, "fields": {
            "term": term.pk, "form_schema": {"department_schedules": True}}},
        {"model": "workflow.resissnapshot", "pk": 1, "fields": {
            "term": term.pk, "source_updated_at": stamp, "received_at": stamp,
            "digest": "review-fixture", "courses": list(catalog.values()), "applied": True}},
        {"model": "workflow.schedulebatch", "pk": 1, "fields": {
            "term": term.pk, "snapshot": 1, "uploaded_by": 1, "uploaded_at": stamp,
            "captured_at": stamp, "source_name": "Normalized evaluation facts",
            "digest": "review-fixture", "stats": {"no_fixed_crns": sorted(no_fixed)}}},
        *schedules,
    ])
    with outcomes.open(encoding="utf-8-sig", newline="") as stream:
        source = list(csv.DictReader(stream))
    decisions = {r["request_id"]: r for r in source}
    if len(decisions) != len(source) or set(roster) - set(decisions):
        raise CommandError("Department outcomes are missing or duplicated.")
    output.mkdir(parents=True)
    (output / "fixture.json").write_text(json.dumps(fixture) + "\n", encoding="utf-8")
    (output / "inputs.json").write_text(json.dumps(paired) + "\n", encoding="utf-8")
    csv_text = io.StringIO(newline="")
    writer = csv.DictWriter(csv_text, fieldnames=["request_id", "outcome", "placed_crn"])
    writer.writeheader()
    writer.writerows({k: decisions[reference][k] for k in writer.fieldnames}
                    for reference in sorted(roster))
    (output / "department.csv").write_text(csv_text.getvalue(), encoding="utf-8")
    checks = {"summary": expected["summary"],
              "section_distributions": expected["section_distributions"],
              "fresh_timetable_audit": expected["fresh_timetable_audit"]}
    checks["summary"]["tree_allocator"].pop("observed_build_seconds", None)
    (output / "expected.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")
    manifest = {
        "format": 1, "term": term.code, "requests": len(roster), "students": len(students),
        "source_revision_at_export": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "runtime_sha256": {name: digest(ROOT / name, normalized=True) for name in RUNTIME_FILES},
        "files_sha256": {name: digest(output / name) for name in (
            "fixture.json", "inputs.json", "department.csv", "expected.json")},
        "original_inputs_sha256": digest(inputs), "original_outcomes_sha256": digest(outcomes),
        "privacy": "Private pseudonymized records; not anonymous or approved for Git.",
        "normalization": "Resolved schedules retained; real accounts, notes, contacts and ID "
                         "mappings excluded. Codes replaced; transport metadata is synthetic.",
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


class Command(BaseCommand):
    help = "Create a private reviewer bundle of minimal evaluation facts; do not publish to Git."

    def add_arguments(self, parser):
        parser.add_argument("--term", required=True)
        parser.add_argument("--prepared-inputs", required=True, type=Path)
        parser.add_argument("--department-decisions", required=True, type=Path)
        parser.add_argument("--expected-results", required=True, type=Path)
        parser.add_argument("--output", required=True, type=Path)

    def handle(self, *args, **options):
        try:
            manifest = export(Term.objects.get(code=options["term"]), options["prepared_inputs"],
                              options["department_decisions"], options["expected_results"],
                              options["output"])
        except (Term.DoesNotExist, OSError, KeyError, ValueError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(f"Private bundle: {manifest['requests']} requests, "
                          f"{manifest['students']} students. Keep outside Git.")

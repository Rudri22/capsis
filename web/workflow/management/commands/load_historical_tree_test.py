"""Load saved predictions and reconstructed schedules into the local replay only."""

import csv
import hashlib
import io
import json
from collections import defaultdict
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Term
from workflow.historical_test_replay import ACTION, PREDICTIONS
from workflow.models import Audit

PROVENANCE = "partial_reconstruction_from_final"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def csv_rows(raw):
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")))


def build_payload(term, requests_path, schedule_dir, fit_dir, result_dir):
    receipt = json.loads((fit_dir / "development_results.json").read_text(encoding="utf-8"))
    result = json.loads((result_dir / "semester_results.json").read_text(encoding="utf-8"))
    tree_hash = result["frozen_tree_sha256"]
    if (
        str(result["test_term"]) != term.code
        or result["source_revision"] != receipt["source_revision"]
        or digest((fit_dir / "tree.joblib").read_bytes()) != tree_hash
    ):
        raise CommandError("The saved test does not match this semester or fitted tree.")

    def verified_rows(path, receipt_key):
        raw = path.read_bytes()
        if digest(raw) != receipt["source_sha256"][receipt_key]:
            raise CommandError(f"{path.name} differs from the saved run.")
        return [r for r in csv_rows(raw) if r["term_code"] == term.code]

    roster = {
        r["request_id"]: (r["student"], r["course"])
        for r in verified_rows(requests_path, "clean/requests.csv")
    }
    requests = {}
    student_pks = {}
    for request in term.requests.select_related("submission", "student", "course"):
        answers = (
            getattr(request.submission, "answers", []) if hasattr(request, "submission") else []
        )
        reference = next((a["value"] for a in answers if a["id"] == "replay_reference"), None)
        if reference is None:
            continue
        student = request.student.pseudonym
        if reference in requests or roster.get(reference) != (student, request.course.code):
            raise CommandError("An archived request does not match the saved test roster.")
        requests[reference] = request.pk
        student_pks[student] = str(request.student_id)
    if not roster or requests.keys() != roster.keys():
        raise CommandError("The replay and the saved test must have the same archived requests.")

    scores = {}
    exact = 0
    predictions_raw = (result_dir / "private_predictions.csv").read_bytes()
    for row in csv_rows(predictions_raw):
        reference = row["request_id"]
        if (
            reference in scores
            or reference not in roster
            or row["course"] != roster[reference][1]
            or row["tree"] not in PREDICTIONS
        ):
            raise CommandError("A saved prediction does not match the replay roster.")
        scores[reference] = row["tree"]
        exact += row["tree"] == row["department"]
    if (len(scores), exact, len(roster)) != (
        result["all"]["requests"],
        result["all"]["exact_matches"],
        result["recorded_requests"],
    ):
        raise CommandError("Saved predictions do not reproduce the test totals.")

    def schedule_rows(filename):
        return verified_rows(schedule_dir / filename, f"schedules/{filename}")

    schedules = {}
    for row in schedule_rows("request_schedule_coverage.csv"):
        if roster.get(row["request_id"], (None,))[0] != row["student"]:
            raise CommandError("A schedule coverage row does not match the replay roster.")
        if int(row["final_enrollment_rows"]) > 0:
            schedules[student_pks[row["student"]]] = []
    meetings = defaultdict(list)
    for row in schedule_rows("meetings_without_granted_sections.csv"):
        if row["schedule_provenance"] != PROVENANCE:
            raise CommandError("The saved meetings have unexpected provenance.")
        days = row["days"]
        start, end = row["start_minute"], row["end_minute"]
        if not days or set(days) - set("MTWRFSU") or not start or not end:
            continue
        start, end = int(float(start)), int(float(end))
        if 0 <= start < end <= 1440:
            meetings[(row["student"], row["crn"], row["course"])].append([days, start, end])
    for row in schedule_rows("schedules_without_granted_sections.csv"):
        if row["schedule_provenance"] != PROVENANCE or row["student"] not in student_pks:
            raise CommandError("The saved registrations do not match the reconstructed source.")
        student = student_pks[row["student"]]
        key = (row["student"], row["crn"], row["course"])
        schedules.setdefault(student, []).append(
            {"crn": row["crn"], "course": row["course"], "meetings": meetings[key]}
        )
    return {
        "tree_sha256": tree_hash,
        "predictions_sha256": digest(predictions_raw),
        "scored": len(scores),
        "exact": exact,
        "archive_requests": sorted(requests.values()),
        "predictions": {str(requests[ref]): choice for ref, choice in scores.items()},
        "schedules": schedules,
    }


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        for name in ("requests", "schedules", "fit", "results"):
            parser.add_argument(f"--{name}", type=Path, required=True)
        parser.add_argument("--term", required=True)
        parser.add_argument("--actor", required=True)
        parser.add_argument("--apply", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        term = Term.objects.select_for_update().filter(code=options["term"]).first()
        if (
            not settings.DEBUG
            or not term
            or not term.audit_set.filter(action="historical_requests_replayed").exists()
        ):
            raise CommandError("Use the local semester with the archived replay already loaded.")
        actor = get_user_model().objects.filter(username=options["actor"], is_active=True).first()
        if not actor or not actor.has_perm("core.generate_suggestions"):
            raise CommandError("The actor needs solution generation permission.")
        try:
            payload = build_payload(
                term, options["requests"], options["schedules"], options["fit"], options["results"]
            )
        except (KeyError, ValueError, OSError) as exc:
            raise CommandError("Could not verify the saved evaluation files.") from exc
        latest = term.audit_set.filter(action=ACTION).first()
        if options["apply"] and (not latest or latest.data != payload):
            Audit.objects.create(term=term, action=ACTION, actor=actor, data=payload)
        scored_schedules = term.requests.filter(
            pk__in=payload["predictions"], student_id__in=payload["schedules"]
        ).count()
        self.stdout.write(
            f'{payload["exact"]}/{payload["scored"]} exact predictions. '
            f'{len(payload["schedules"])} reconstructed student schedules. '
            f'{scored_schedules} scored requests with a schedule.'
        )

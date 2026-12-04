"""Run controlled difficult cases through the frozen scorer and real allocator.

Run through a newly generated synthetic review manage.py, never a department DB.
The inputs to the fitted tree stay frozen while current operational facts change.
This checks refusal/recovery, not future accuracy or live input preparation.
"""

import hashlib
import importlib.metadata
import json
import platform
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from core.models import Term
from workflow import demo_tree, pr70
from workflow.management.commands.audit_predictor_baselines import policy_baseline
from workflow.resis_models import ResisSnapshot
from workflow.setup_models import SemesterRoom


def run():
    if (settings.SESSION_COOKIE_NAME != "capsis_criterion10_session"
            or settings.WORKFLOW_EMAIL_ENABLED):
        raise RuntimeError("Use a NEW generated synthetic reviewer database.")
    term = Term.objects.get(code="202710")
    if (not term.audit_set.filter(action="historical_requests_replayed",
                                  data__synthetic=True).exists()
            or demo_tree.has_generated(term) or demo_tree.review_records(term)):
        raise RuntimeError("The fixture must be synthetic, fresh and unreviewed.")
    prepared = json.loads(demo_tree.PREPARED_INPUTS.read_bytes())
    artifact = json.loads(demo_tree.ARTIFACT.read_bytes())
    original_audits = term.audit_set.count()
    original_registrations = list(term.requests.get().student.current_sections.values_list(
        "crn", flat=True))
    results = []

    def uncertain_rooms():
        SemesterRoom.objects.filter(term=term).update(status="uncertain")

    def uncertain_requested_room():
        SemesterRoom.objects.filter(term=term, room="Review Shared 101").update(status="uncertain")

    def full_alternative():
        term.sections.get(crn="99002").headroom.__class__.objects.filter(
            section__term=term, crn="99002").update(enrolled=20, public_capacity=20,
                                                   seats_left=0)

    def conflicting_alternative():
        snapshot = ResisSnapshot.objects.get(term=term)
        for section in snapshot.courses:
            if section["crn"] == "99003":
                section["meetings"] = [{"days": "T", "start": 600, "end": 650}]
        snapshot.save(update_fields=["courses"])

    def no_preference():
        row = term.requests.get()
        row.requested_section = None
        row.save(update_fields=["requested_section"])
        submission = row.submission
        for answer in submission.answers:
            if answer["id"] == "preferred_sections":
                answer["value"] = []
        submission.save(update_fields=["answers"])

    def eligibility_hold():
        term.requests.update(error_type="hold")

    cases = [
        ("ordinary", None, "99002"),
        ("requested_room_unconfirmed", uncertain_requested_room, "99002"),
        ("all_rooms_unconfirmed", uncertain_rooms, None),
        ("alternative_full", full_alternative, None),
        ("alternative_timetable_clash", conflicting_alternative, None),
        ("preference_and_consent_missing", no_preference, None),
        ("academic_hold_unresolved", eligibility_hold, None),
        ("original_evidence_restored", None, "99002"),
    ]
    for name, mutate, expected_crn in cases:
        with transaction.atomic():
            if mutate:
                mutate()
            roster = demo_tree._roster(term)
            result = pr70.build(term, roster, artifact, prepared,
                                existing_reviews={}, existing_recommendations={})
            row = next(iter(roster.values()))
            key = str(row.pk)
            allocation = result["allocations"][key]
            section_id = allocation["section_id"]
            observed_crn = term.sections.get(pk=section_id).crn if section_id else None
            checks = {
                "expected_section_or_handoff": observed_crn == expected_crn,
                "frozen_tree_label_preserved": result["tree_predictions"][key]
                == result["recommendations"][key] == "another section",
                "handoff_has_reason": section_id is not None or bool(allocation["review"]),
                "no_decision_written": term.audit_set.count() == original_audits,
                "registration_unchanged": list(row.student.current_sections.values_list(
                    "crn", flat=True)) == original_registrations,
            }
            results.append({"case": name, "expected_crn": expected_crn,
                            "observed_crn": observed_crn,
                            "staff_review_reason": allocation["review"], "checks": checks,
                            "passed": all(checks.values())})
            transaction.set_rollback(True)

    # A genuine requested-only control on the same ordinary fixture. No learned
    # predictions or optimizer are called by the control's assignment routine.
    roster = demo_tree._roster(term)
    balances, pools = demo_tree.section_balances(term, {}, {})
    _, recipe, control = policy_baseline(term, roster, artifact, prepared, balances, pools,
                                        requested_only=True)
    key = str(next(iter(roster.values())).pk)
    control_id = control["allocations"][key]["section_id"]
    control_crn = term.sections.get(pk=control_id).crn if control_id else None
    baseline_checks = {"requested_only_chooses_requested_crn": control_crn == "99001",
                       "control_allocator_invocations_zero": recipe["allocator_invocations"] == 0}
    source_paths = [Path(__file__), demo_tree.ARTIFACT, Path(pr70.__file__),
                    Path(__file__).parents[1] / "workflow/requested_only.py"]
    return {
        "checked_on": timezone.now().isoformat(), "synthetic": True,
        "cases": results, "baseline": {"observed_crn": control_crn,
                                         "checks": baseline_checks},
        "all_checks_passed": all(r["passed"] for r in results)
        and all(baseline_checks.values()),
        "environment": {"python": platform.python_version(), **{
            name: importlib.metadata.version(name) for name in ("Django", "numpy", "scipy")}},
        "source_sha256_normalized": {
            path.name: hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for path in source_paths},
        "scope": "Fresh synthetic operational-failure checks; real frozen scorer and allocator. "
                 "Tree features are fixed. Not a blind historical test or a browser verification.",
    }


report = run()
directory = Path(settings.DATABASES["default"]["NAME"]).parent
(directory / "scenarios.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report, indent=2))
if not report["all_checks_passed"]:
    raise SystemExit("Synthetic operational scenario check failed; inspect the receipt.")

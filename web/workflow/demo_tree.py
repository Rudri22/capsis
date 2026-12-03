"""Score the frozen model against the prepared inputs for the local Fall walkthrough."""

import hashlib
import json
import math
import struct
from collections import Counter
from pathlib import Path

from django.db import transaction

from core.models import Term

from . import services
from .department_schedules import reconstructed_schedules, review_schedule

MODEL_NAME = "PR70 Selected 10"
ARTIFACT = Path(__file__).with_name("model_artifacts") / "pr70_tree.json"
PREPARED_INPUTS = Path(__file__).resolve().parents[2] / ".local" / "fall-demo-pr70.json"
ALLOCATOR_REVISION = "6043ccc73be343a4e07f67b7217c367b66167574"
IMPORT_SOURCE = "archived_63_percent_test_cohort"
SUBMISSION_SOURCE = "Archived Fall test cohort · demo import"
ACTION = "demo_tree_recommendations"
REVIEW_ACTION = "demo_tree_department_review"
LABELS = {
    "requested section": "Requested section",
    "another section": "Another section",
    "joker": "Any section",
    "new section": "New section",
    "rejected": "Human Intervention Needed",
}
DETAILS = {
    "requested section": "Review the requested section against the timetable and seat limits.",
    "another section": "Review the alternative section and the student's timetable.",
    "joker": "The student explicitly agreed to take any section of this course.",
    "new section": "Review whether an additional section can be offered.",
    "rejected": "The department should review the request and timetable before deciding.",
}


CHECKS = {
    "course_unmet_room": (
        "Course demand and room space",
        "{value:g} requests beyond available room space",
    ),
    "sections_of_course": ("Sections offered", "{value:g} listed sections"),
    "asked_section_registered_requesters": ("Existing registrations", ""),
    "asked_room_seats_left_at_open": (
        "Room space in the requested section",
        "{value:g} seats available when the form opened",
    ),
    "n_clash_free_options": ("Timetable fit", "{value:g} sections fit the student's timetable"),
    "course_total_requests_per_seat": ("Demand for published seats", ""),
    "course_level": ("Course level", "Course number {value:g}"),
    "asked_fill_rank": ("Demand for the requested section", ""),
    "major": ("Student major", "Recorded as {value}"),
    "submit_rank": ("Submission order", ""),
    "requested_crn_requests": ("Demand for the same CRN", "{value:g} other requests for this CRN"),
    "higher_priority_competitors": (
        "Priority for the same section",
        "{value:g} other requests come first under the department's priority rules",
    ),
    "clash_free_alternatives": (
        "Alternatives that fit the timetable", "{value:g} other sections fit",
    ),
    "class_level": ("Year of study", "Recorded year level {value:g}"),
}


def available(term):
    return (
        term.code == "202710"
        and services.replay_review_available(term)
        and term.audit_set.filter(
            action="historical_requests_replayed", data__source=IMPORT_SOURCE
        ).exists()
    )


def _roster(term):
    roster = {}
    rows = term.requests.select_related("submission", "course", "student", "requested_section")
    for row in rows:
        answers = {
            a["id"]: a["value"] for a in getattr(getattr(row, "submission", None), "answers", [])
        }
        reference = answers.get("replay_reference")
        if (
            answers.get("replay_source") != SUBMISSION_SOURCE
            or not reference
            or reference in roster
        ):
            return {}
        roster[reference] = row
    return roster


def _cohort(roster):
    return {
        reference: [row.pk, row.student.pseudonym, row.course.code, row.requested_section_id]
        for reference, row in roster.items()
    }


def encoded_value(row, feature, artifact):
    # Matches the encoder in the released model's CSV runtime, including float32 split values.
    column, separator, category = feature.partition("=")
    value = row[column]
    if separator:
        text = str(value).strip()
        if text in artifact["blank_category_values"]:
            text = artifact["unknown_category"]
        if category == "other":
            return float(
                text != artifact["unknown_category"]
                and text not in artifact["categorical_levels"][column]
            )
        return float(text == category)
    try:
        value = float({"True": 1, "False": 0}.get(value, value))
        return struct.unpack("f", struct.pack("f", value))[0]
    except (TypeError, ValueError, OverflowError):
        return math.nan


def walk(row, artifact, index=0, path=None):
    while True:
        node = artifact["nodes"][index]
        if "recommendation" in node:
            return node["recommendation"]
        value = encoded_value(row, node["feature"], artifact)
        left = node["missing_goes_left"] if math.isnan(value) else value <= node["threshold"]
        if path is not None:
            path.append((node, value, left))
        index = node["left"] if left else node["right"]


def explain(row, artifact):
    path = []
    choice = walk(row, artifact, path=path)
    checks = []
    for node, encoded, left in path:
        other = walk(row, artifact, node["right" if left else "left"])
        feature = node["feature"]
        field = feature.partition("=")[0]
        if field not in CHECKS or (
            other == choice
            and all("recommendation" in artifact["nodes"][node[side]] for side in ("left", "right"))
        ):
            continue
        label, evidence = CHECKS[field]
        value = row["major"] if field == "major" else encoded
        is_unknown = not math.isfinite(encoded) or (
            field == "major"
            and (value is None or str(value).strip() in artifact["blank_category_values"])
        )
        if is_unknown:
            result = "This information was unavailable for the recommendation."
        elif feature == "asked_room_seats_left_at_open" and value < 0:
            result = f"{abs(value):g} seats over capacity when the form opened"
        elif feature == "course_unmet_room" and value <= 0:
            result = (
                f"Room space exceeded demand by {abs(value):g} seats"
                if value < 0
                else "Demand matched the available room space"
            )
        elif feature == "asked_section_registered_requesters":
            result = (
                "Some other requesters were already registered in this section"
                if value
                else "No other requesters were recorded in this section"
            )
        elif feature == "course_total_requests_per_seat":
            result = (
                "More requests than published seats"
                if value > 1
                else "Fewer requests than published seats"
                if value < 1
                else "Requests matched the published seat count"
            )
        elif feature == "asked_fill_rank":
            result = (
                "Among the less contested sections of the course"
                if value < 1 / 3
                else "Among the more contested sections of the course"
                if value > 2 / 3
                else "Middle of the course's section demand ranking"
            )
        elif field == "submit_rank":
            result = (
                "Submitted among the earlier requests"
                if value < 1 / 3
                else "Submitted among the later requests"
                if value > 2 / 3
                else "Submitted around the middle of the request period"
            )
        else:
            result = evidence.format(value=value)
        comparison = ""
        if other != choice and not is_unknown:
            comparison = (
                f"A different result on this check could lead to {LABELS[other].lower()}."
            )
        checks.append({"label": label, "evidence": result, "other": comparison})
    # Show the nearest fork that would change the answer, keeping one comparison per request.
    comparison = next((check for check in reversed(checks) if check["other"]), None)
    for check in checks:
        if check is not comparison:
            check["other"] = ""
    return choice, checks


def explanation_bullets(features, artifact):
    """Karen's PR70 path wording, with one clause per encoded input (deepest wins)."""
    wording = json.loads(ARTIFACT.with_name("pr70_explanation_phrases.json").read_bytes())
    if wording["source_revision"] != artifact["source_revision"]:
        raise ValueError("Explanation wording does not match the model release")
    path, picked = [], {}
    walk(features, artifact, path=path)
    for node, value, left in path:
        feature = node["feature"]
        field, separator, category = feature.partition("=")
        if not math.isfinite(value):
            label = CHECKS.get(field, (field.replace("_", " "),))[0].lower()
            clause = f"{label} was not recorded; the model followed its missing-data branch"
        elif separator:
            label = "major" if field == "major" else field.replace("_", " ")
            clause = f"the student's {label} is {'not ' if left else ''}{category}"
        else:
            alternatives = wording["phrases"].get(feature)
            clause = alternatives[0 if left else 1] if alternatives else (
                f"{field.replace('_', ' ')} was {'lower' if left else 'higher'}"
            )
            # Keep literal existence/seat-count claims true even when a learned
            # split is somewhere other than zero or one.
            if field in {"clash_free_alternatives", "n_clash_free_options"}:
                clause = ("a clash-free alternative section was available" if value > 0
                          else "no clash-free alternative section was available")
            elif field == "course_total_requests_per_seat":
                clause = ("the course had more requests than published seats" if value > 1
                          else "the course had enough published seats for its requests")
        picked[feature] = clause[0].upper() + clause[1:] + "."
    return list(picked.values())


def reason_bullets(row, run):
    key = str(row.pk)
    bullets = run.get("decision_reasons", {}).get(key)
    if bullets is None and run.get("allocator_revision") == ALLOCATOR_REVISION:
        try:
            prepared = json.loads(PREPARED_INPUTS.read_bytes())
            artifact_bytes = ARTIFACT.read_bytes()
            artifact = json.loads(artifact_bytes)
            reference = next(a["value"] for a in row.submission.answers
                             if a.get("id") == "replay_reference")
            if (prepared["allocator_revision"] != run["allocator_revision"]
                    or hashlib.sha256(artifact_bytes.replace(b"\r\n", b"\n")).hexdigest()
                    != run["artifact_sha256"]):
                raise ValueError("Explanation inputs do not match the saved run")
            bullets = explanation_bullets(prepared["requests"][reference]["features"], artifact)
        except (OSError, ValueError, KeyError, StopIteration, AttributeError):
            bullets = None
    checks = run.get("paths", {}).get(key, [])
    if bullets is None:
        return [check["evidence"] for check in checks if check.get("evidence")]
    return list(bullets) + [
        check["evidence"] for check in checks
        if check.get("label") in {"Historical class-standing guard", "Joint section allocation"}
    ]


def _usable_run(term, latest):
    # An upgrade may replace unreviewed suggestions. Once staff act, keep
    # the paired run because its sections and decisions belong together.
    return latest is not None and (
        latest.data.get("allocator_revision") == ALLOCATOR_REVISION
        or term.audit_set.filter(action=REVIEW_ACTION).exists()
    )


def has_generated(term):
    return _usable_run(term, term.audit_set.filter(action=ACTION).first())


@transaction.atomic
def generate(term, actor, *, upgrade=False):
    term = Term.objects.select_for_update().get(pk=term.pk)
    if not actor.has_perm("core.generate_suggestions") or not available(term):
        raise services.WorkflowError(
            "This decision tree run is available for the local Fall walkthrough."
        )
    if has_generated(term) and not upgrade:
        raise services.WorkflowError("Decisions have already been generated for this semester.")
    from .pr70 import ALLOCATION_POLICY, CAPACITY_POLICY

    previous = saved_run(term)
    if (upgrade and previous.get("allocator_revision") == ALLOCATOR_REVISION
            and previous.get("capacity_policy") == CAPACITY_POLICY
            and previous.get("allocation_policy") == ALLOCATION_POLICY):
        raise services.WorkflowError("This semester already uses the current model release.")

    try:
        raw_artifact = ARTIFACT.read_bytes()
        artifact = json.loads(raw_artifact)
        prepared = json.loads(PREPARED_INPUTS.read_bytes())
        artifact_hash = hashlib.sha256(raw_artifact.replace(b"\r\n", b"\n")).hexdigest()
        if (
            prepared["term"] != term.code
            or prepared["artifact_sha256"] != artifact_hash
            or prepared["allocator_revision"] != ALLOCATOR_REVISION
            or artifact["format_version"] != 1
            or artifact["source_revision"] != ALLOCATOR_REVISION
            or artifact["model_name"] != MODEL_NAME
        ):
            raise ValueError("Incompatible model inputs")
        inputs = prepared["requests"]
        roster = _roster(term)
        if not roster or roster.keys() != inputs.keys():
            raise services.WorkflowError(
                "The walkthrough requests differ from the prepared model inputs."
            )
        if {row.student.pseudonym for row in roster.values()} - reconstructed_schedules(
            term
        ).keys():
            raise services.WorkflowError(
                "Link the missing walkthrough timetables before generating decisions."
            )
        from . import pr70

        if artifact.get("fitted_artifact_sha256") != pr70.FITTED_SHA256:
            raise ValueError("Unexpected fitted model artifact")
        generated = pr70.build(term, roster, artifact, prepared)
    except services.WorkflowError:
        raise
    except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
        raise services.WorkflowError(
            "The prepared decision tree inputs could not be verified."
        ) from exc

    data = {
        "cohort": _cohort(roster),
        "artifact_sha256": artifact_hash,
        **generated,
        "model_name": artifact["model_name"],
        "allocator_revision": prepared["allocator_revision"],
    }
    services.record(actor, term, ACTION, **data)
    return generated["recommendations"]


def saved_run(term):
    if not available(term):
        return {}
    latest = term.audit_set.filter(action=ACTION).first()
    if _usable_run(term, latest) and latest.data["cohort"] == _cohort(_roster(term)):
        return latest.data
    return {}


def results(term):
    return saved_run(term).get("recommendations", {})


def review_records(term):
    if not available(term):
        return {}
    records = {}
    for entry in term.audit_set.filter(action=REVIEW_ACTION).values_list("data", flat=True):
        records.setdefault(entry["request_id"], entry)
    return records


def department_reviews(term):
    return {pk: record["agreed"] for pk, record in review_records(term).items()}


def assigned_sections(term, recommendations, records):
    agreed = {
        pk: record
        for pk, record in records.items()
        if record["agreed"] and str(pk) in recommendations
    }
    return {
        pk: agreed[pk].get("section_id") or requested
        for pk, requested in term.requests.filter(pk__in=agreed).values_list(
            "pk", "requested_section"
        )
        if agreed[pk].get("section_id")
        or (recommendations[str(pk)] == "requested section" and requested)
    }


def section_balances(term, recommendations, records, *, exclude_request=None):
    """Replay the public enrollment baseline and spend one seat per chosen section."""
    placements = assigned_sections(term, recommendations, records)
    placements.pop(exclude_request, None)
    placements = {pk: section for pk, section in placements.items()
                  if not records[pk].get("already_registered")}
    used = Counter(placements.values())
    from .physical_capacity import ledger, spend

    return spend(ledger(term, replay=True), used)


def pending_allocations(row, recommendations=None, records=None):
    """Other agreed requests for this student, still awaiting registration."""
    recommendations = results(row.term) if recommendations is None else recommendations
    records = review_records(row.term) if records is None else records
    assignments = {
        pk: section for pk, section in assigned_sections(row.term, recommendations, records).items()
        if not records[pk].get("already_registered")
    }
    others = row.term.requests.filter(student_id=row.student_id).exclude(pk=row.pk)
    ids = {other.pk for other in others}
    sections = {
        section.pk: section for section in row.term.sections.filter(
            pk__in=[section_id for pk, section_id in assignments.items() if pk in ids]
        ).select_related("course").prefetch_related("meetings")
    }
    return [
        (sections[section_id], records[pk].get("drop"))
        for pk, section_id in assignments.items() if pk in ids and section_id in sections
    ]


def section_option_issue(row, section, current, balances, pending=()):
    """Explain an unavailable requested section without offering a duplicate seat."""
    if any(held.crn == section.crn for held in current):
        return "Already in uploaded timetable"
    if any(services.overlaps(section, other) for other in pending):
        return "Conflicts with an agreed pending allocation"
    if not services.meetings(section) or not services.known_time(section):
        return "Meeting times need verification"
    available = balances[section.pk]["available"]
    if available is None:
        return "Room space needs verification"
    if not available:
        return "No additional seats currently available"
    conflicts = [held for held in current if services.overlaps(section, held)]
    if conflicts and not (section.pk in services.preferred_section_ids(row)
                          and len(conflicts) == 1):
        return "Conflicts with the uploaded timetable"
    return ""


def section_options(row, current, balances, pending=()):
    """Find direct fits and allow a single drop only for the requested section."""
    options = {}
    sections = row.term.sections.filter(course_id=row.course_id).prefetch_related("meetings")
    for section in sections:
        if section_option_issue(row, section, current, balances, pending):
            continue
        conflicts = {
            registered.crn: registered
            for registered in current
            if services.overlaps(section, registered)
        }
        if not conflicts or (
            section.pk in services.preferred_section_ids(row) and len(conflicts) == 1
        ):
            options[section.pk] = (section, next(iter(conflicts.values()), None))
    return options


@transaction.atomic
def review(term, actor, request_id, agreed, section_id=None, drop_crn="", reason=None):
    term = Term.objects.select_for_update().get(pk=term.pk)
    recommendations = results(term)
    choice = recommendations.get(str(request_id))
    if not actor.has_perm("core.decide_request") or services.latest_plan(term) or not choice:
        raise services.WorkflowError("Generate the walkthrough recommendations before reviewing.")
    row = term.requests.get(pk=request_id)
    records = review_records(term)
    current = records.get(row.pk, {})
    reason = str(reason).strip() if reason is not None else current.get("reason", "")
    if len(reason) > 1000:
        raise services.WorkflowError("Keep the department reason to 1,000 characters or fewer.")
    if not agreed:
        if current.get("agreed") is not False or reason != current.get("reason", ""):
            services.record(actor, term, REVIEW_ACTION, request_id=row.pk, agreed=False,
                            reason=reason)
        return

    if section_id is None and choice == "requested section":
        section_id = row.requested_section_id
    if not section_id:
        raise services.WorkflowError("Choose the section to approve.")
    if not term.sections.filter(pk=section_id, course_id=row.course_id).exists():
        raise services.WorkflowError("Choose a section of this course from the current semester.")
    if current.get("agreed") and (
        current.get("section_id") == section_id
        or (
            not current.get("section_id")
            and choice == "requested section"
            and row.requested_section_id == section_id
        )
    ):
        if reason != current.get("reason", ""):
            services.record(actor, term, REVIEW_ACTION, **{**current, "reason": reason})
        return

    current_sections, _, _, missing = review_schedule(row.student, term)
    if missing:
        raise services.WorkflowError("Link this student’s timetable before approving a section.")
    if any(section.pk == section_id for section in current_sections):
        if drop_crn:
            raise services.WorkflowError("No course drop is needed for this existing registration.")
        services.record(actor, term, REVIEW_ACTION, request_id=row.pk, agreed=True,
                        section_id=section_id, already_registered=True, reason=reason)
        return
    balances, _ = section_balances(term, recommendations, records, exclude_request=row.pk)
    if not balances[section_id]["available"]:
        raise services.WorkflowError("That section has no verified room space for another seat.")
    pending = pending_allocations(row, recommendations, records)
    dropped = {drop["crn"] for _, drop in pending if drop}
    current_sections = [section for section in current_sections if section.crn not in dropped]
    option = section_options(
        row, current_sections, balances, pending=[section for section, _ in pending]
    ).get(section_id)
    if option is None:
        raise services.WorkflowError(
            "That section overlaps this student’s timetable or lacks a verified meeting time."
        )
    _, drop = option
    if drop and drop.crn != drop_crn:
        raise services.WorkflowError(
            f"That section overlaps {drop.course.code}. "
            f"Confirm the student can drop CRN {drop.crn}."
        )
    if drop_crn and not drop:
        raise services.WorkflowError("The timetable changed. Review the section again.")
    placement = {"section_id": section_id}
    if drop:
        placement["drop"] = {"course": drop.course.code, "section": drop.number, "crn": drop.crn}
    services.record(actor, term, REVIEW_ACTION, request_id=row.pk, agreed=True,
                    reason=reason, **placement)


@transaction.atomic
def update_review_reason(term, actor, request_id, reason):
    term = Term.objects.select_for_update().get(pk=term.pk)
    if not actor.has_perm("core.decide_request") or services.latest_plan(term) or not results(term):
        raise services.WorkflowError("A current department decision is required.")
    current = review_records(term).get(request_id)
    if not current:
        raise services.WorkflowError("Record a department decision before adding its reason.")
    reason = reason.strip()
    if len(reason) > 1000:
        raise services.WorkflowError("Keep the department reason to 1,000 characters or fewer.")
    if reason != current.get("reason", ""):
        services.record(actor, term, REVIEW_ACTION, **{**current, "reason": reason})

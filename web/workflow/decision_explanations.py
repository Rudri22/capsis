"""Explain verified tree inputs separately from live placement evidence."""

import hashlib
import json
import math

from . import demo_tree, services


def model_factors(features, artifact, *, saved_demo=False):
    path, factors = [], {}
    demo_tree.walk(features, artifact, path=path)
    for node, _, _ in path:
        field = node["feature"].partition("=")[0]
        raw = features.get(field)
        try:
            value = float(raw)
        except (ValueError, TypeError):
            value = math.nan
        label = demo_tree.CHECKS.get(field, (field.replace("_", " "),))[0]
        if field == "major" and raw not in (None, "", "unknown"):
            text = f"Recorded major: {raw}."
        elif not math.isfinite(value):
            text = f"{label} was not recorded. The tree used its missing-information branch."
        elif field == "course_unmet_room":
            text = (
                f"At form opening, available room space exceeded course request demand by "
                f"{abs(value):g} seats."
                if value < 0
                else f"At form opening, course requests exceeded available room space by "
                f"{value:g} seats."
                if value > 0
                else "At form opening, course request demand matched available room space."
            )
        elif field == "asked_room_seats_left_at_open":
            text = (
                f"The requested section had {value:g} room seats available at form opening."
                if value >= 0
                else f"The requested section was {abs(value):g} seats over room capacity "
                "at form opening."
            )
        elif field == "course_total_requests_per_seat":
            text = (
                f"Course request demand was {value * 100:.0f}% of its combined published "
                "seat count. This describes the whole course, not a particular section."
            )
        elif field == "requested_crn_requests":
            text = f"{value:g} other requests named the same CRN."
        elif field == "higher_priority_competitors":
            text = (
                f"{value:g} competing requests were known to rank ahead under the priority rules."
            )
        elif field in {"clash_free_alternatives", "n_clash_free_options"}:
            text = (
                f"Request-time data listed {value:g} alternative sections as fitting the "
                "student's timetable. Current fit is checked separately below."
            )
        elif field == "class_level":
            standing = f"E{value:g}" if 1 <= value <= 4 else "graduate"
            text = f"Recorded class standing: {standing}."
        elif field == "asked_fill_rank":
            rank = "lower" if value < 1 / 3 else "higher" if value > 2 / 3 else "middle"
            text = f"The requested section was in the {rank} part of the course's demand ranking."
        elif field == "submit_rank":
            text = (
                f"The request was submitted about {value * 100:.0f}% through the submission order."
            )
        else:
            text = f"{label}: {value:g}."
        if saved_demo:
            text = text.replace("At form opening, ", "Saved estimate: ")
            text = text.replace("at form opening.", "in the saved demo estimate.")
            text = text.replace("Request-time data listed", "Saved inputs listed")
            if math.isfinite(value):
                if field == "course_unmet_room":
                    text = (f"Estimated room space exceeded demand by {abs(value):g} places."
                            if value < 0 else
                            f"Demand exceeded estimated room space by {value:g} places."
                            if value > 0 else "Demand matched estimated room space.")
                elif field == "asked_room_seats_left_at_open":
                    text = (f"Requested section: {value:g} places in the saved estimate."
                            if value >= 0 else f"Requested section: {abs(value):g} over capacity "
                            "in the saved estimate.")
                elif field == "course_total_requests_per_seat":
                    text = f"Course demand: {value * 100:.0f}% of published seats."
                elif field in {"clash_free_alternatives", "n_clash_free_options"}:
                    text = f"Saved timetable: {value:g} clash-free alternatives."
        factors[field] = text
    return list(factors.values())


def verified_factors(row, run):
    key = str(row.pk)
    try:
        raw_artifact = demo_tree.ARTIFACT.read_bytes()
        if (
            hashlib.sha256(raw_artifact.replace(b"\r\n", b"\n")).hexdigest()
            != run["artifact_sha256"]
        ):
            raise ValueError("The saved model differs from the installed model")
        artifact = json.loads(raw_artifact)
        features = run.get("input_features", {}).get(key)
        if features is None:
            prepared = json.loads(demo_tree.PREPARED_INPUTS.read_bytes())
            if prepared["allocator_revision"] != run["allocator_revision"]:
                raise ValueError("The prepared release differs from the saved run")
            reference = next(
                a["value"] for a in row.submission.answers if a["id"] == "replay_reference"
            )
            entry = prepared["requests"][reference]
            if (entry["student"], entry["course"]) != (row.student.pseudonym, row.course.code):
                raise ValueError("The prepared identity differs from the saved request")
            features = entry["features"]
        if demo_tree.walk(features, artifact) != run["tree_predictions"][key]:
            raise ValueError("The prepared inputs do not reproduce the saved tree decision")
        return model_factors(features, artifact, saved_demo=True)
    except (OSError, ValueError, KeyError, AttributeError, StopIteration):
        return demo_tree.reason_bullets(row, run)


def placement_status(row, run, current, missing, *, review=None):
    if review and review.get("agreed") is False:
        return {
            "title": "Department decision: disagreed",
            "message": "The saved department decision takes precedence over this model suggestion.",
            "action": "Choose a section and agree if the department wants to change its decision.",
            "warning": False,
        }
    if review and review.get("agreed"):
        registered = review.get("already_registered", False)
        return {
            "title": "Existing registration confirmed" if registered
                     else "Department agreed · pending registration",
            "message": "No additional seat is used." if registered
                       else "This agreement is already included in the shared seat totals.",
            "action": "The student's actual registration is unchanged by this decision.",
            "warning": False,
        }
    allocation = run.get("allocations", {}).get(str(row.pk), {})
    reason = allocation.get("review", "")
    requested = services.preferred_section_ids(row)
    held = [section for section in current if section.pk in requested]
    if held:
        names = "; ".join(f"Section {s.number}, CRN {s.crn}" for s in held)
        return {
            "title": "Requested section is in the uploaded timetable",
            "message": f"{names} is already listed in this student's uploaded schedule.",
            "action": "Confirm the uploaded registration, then agree without adding a seat; "
            "or review an alternative section.",
            "warning": False,
        }
    if missing:
        return {
            "title": "Timetable verification needed",
            "message": "The student's schedule is not linked, so a placement cannot be checked.",
            "action": "Link the schedule before approving a section.",
            "warning": True,
        }
    if allocation.get("section_id") and not reason:
        return {
            "title": "Allocator suggestion available",
            "message": "The allocator found a section under the generation-time constraints.",
            "action": "Review the selected section's current checks before agreeing.",
            "warning": False,
        }
    if "Same-priority competition" in reason:
        ties = [
            tie
            for tie in run.get("priority_ties", [])
            if str(row.pk) in tie["request_ids"]
            and tie["resource"].startswith("section:")
            and tie.get("remaining") is not None
        ]
        if ties:
            tie = ties[0]
            crn = tie["resource"].partition(":")[2]
            seats = "seat" if tie["remaining"] == 1 else "seats"
            message = (
                f"{len(tie['request_ids'])} equally ranked requests competed for "
                f"{tie['remaining']:g} remaining {seats} in CRN {crn} "
                "when decisions were generated."
            )
            if tie.get("missing_timestamps"):
                message += f" {tie['missing_timestamps']} requests had no usable submission time."
            elif tie.get("repeated_timestamps"):
                message += " Some requests had identical submission times."
            else:
                message += " The allocator could not verify a unique submission order."
        else:
            message = (
                "The allocator did not assign a seat because it could not establish "
                "a reliable order among equally ranked competing requests."
            )
        return {
            "title": "Department must resolve a priority tie",
            "message": message,
            "action": "Verify submission order and remaining seats, then choose a section. "
            "This is not a final rejection.",
            "warning": True,
        }
    if "Rejection prediction" in reason:
        return {
            "title": "Human intervention needed",
            "message": "The model did not provide an automatic placement for this request.",
            "action": "Review eligibility and feasible sections before deciding.",
            "warning": True,
        }
    if "New section" in reason:
        return {
            "title": "New section needs department approval",
            "message": "An additional section was recommended, but none has been opened.",
            "action": "Check staffing and room availability before creating a section.",
            "warning": True,
        }
    if "Requested section unknown" in reason or "No preferred CRN" in reason:
        return {
            "title": "Section preference needs clarification",
            "message": "No usable preferred CRN or explicit permission to use any section "
                       "was recorded for this request.",
            "action": "Confirm the student's acceptable sections before choosing a placement.",
            "warning": True,
        }
    if "Semester, class level, or clash status" in reason:
        return {
            "title": "Priority information needs verification",
            "message": "The allocator could not verify all information needed "
                       "to rank this request.",
            "action": "Check the semester, student standing and timetable before deciding.",
            "warning": True,
        }
    if "No proposed section under" in reason:
        return {
            "title": "No automatic placement was found",
            "message": "The allocator could not place this request under the supplied seat, "
                       "priority and timetable constraints.",
            "action": "Review current section checks and remaining seats. If none fit, "
                      "consider a department-approved capacity change or another section.",
            "warning": True,
        }
    if reason:
        return {
            "title": "Department review needed",
            "message": reason,
            "action": "Review the current timetable and available sections before agreeing.",
            "warning": True,
        }
    return None


def section_check(row, section, current, pending, missing, balances):
    facts = []
    held = any(s.pk == section.pk for s in current)
    known = services.known_time(section) and bool(services.meetings(section))
    conflicts = [s for s in current if s.pk != section.pk and services.overlaps(s, section)]
    pending_conflicts = [s for s in pending if services.overlaps(s, section)]
    if held:
        facts.append(
            "This section is already in the uploaded timetable. Agree confirms the "
            "request without using another seat."
        )
    if missing:
        facts.append("The uploaded timetable is missing; timetable fit cannot be confirmed.")
    elif not known:
        facts.append("Meeting times need verification before timetable fit can be confirmed.")
    elif not conflicts and not pending_conflicts:
        facts.append(
            "No time conflict with the uploaded timetable or pending agreements."
        )
    for label, rows in (("uploaded course", conflicts), ("pending allocation", pending_conflicts)):
        for other in rows:
            facts.append(
                f"Time conflict with {label}: {other.course.code}, "
                f"Section {other.number}, CRN {other.crn}."
            )
    other_held = [s for s in current if s.course_id == section.course_id and s.pk != section.pk]
    if other_held:
        facts.append(
            "The student already holds another section of this course. Choosing this "
            "alternative requires a section change, not a second registration."
        )
    if not held:
        balance = balances[section.pk]
        available = balance["available"]
        seats = "seat" if available == 1 else "seats"
        calculation = balance.get("seat_check", {})
        capacity, enrolled = calculation.get("capacity"), calculation.get("enrolled")
        if calculation and None in (capacity, enrolled):
            facts.append(
                "Room occupancy or capacity needs verification; no new place can be approved."
            )
        elif (None not in (available, capacity, enrolled)
                and calculation.get("available") == available):
            agreed = calculation["agreed"]
            if enrolled + agreed > capacity:
                facts.append(
                    "No additional places: enrollment and agreements exceed the room limit "
                    f"by {enrolled + agreed - capacity:g}."
                )
            else:
                facts.append(
                    f"{available:g} additional {seats} available: {capacity:g} physical places "
                    f"− {enrolled:g} enrolled"
                    + (f" − {agreed:g} agreed places." if agreed else ".")
                )
        else:
            facts.append(
                "Seat availability has not been verified."
                if available is None
                else f"{available:g} additional {seats} currently available "
                "under the verified limits."
            )
        if capacity is not None and capacity != balance.get("room_capacity", capacity):
            facts.append(f"Limiting room: {calculation['room']}.")
        shared = calculation.get("shared_with", balance.get("shared_with", []))
        if shared:
            facts.append("Shared seat pool with " + "; ".join(shared) + ".")
    if (len(conflicts) == 1 and section.pk in services.preferred_section_ids(row)
            and not held and not pending_conflicts):
        facts.append("Approval requires confirming the student can drop the conflicting course.")
    return {"title": f"Section {section.number} · CRN {section.crn}", "facts": facts}

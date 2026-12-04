"""Offline non-ML routing control built from operational facts, not tree features."""

from datetime import datetime, timezone

from .pr70_vendor.priority_context import priority_context, priority_score

NAME = "Department-policy rules (no allocator)"
VERSION = "current-state-greedy-routing-v1"


def _timestamp(value):
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        return None
    return (stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp).timestamp()


def route(payload):
    """Reserve a feasible witness, then return requested/alternative/review routes.

    No outcomes, fitted tree or engineered opening-capacity inputs are accepted.
    The common adapter has already excluded academic failures and timetable clashes.
    Shared and pair-conflict resources are consumed together. Provisional choices
    are not admissions: the unchanged joint allocator and staff tie checks run last.
    """
    requests = {row["request_id"]: row for row in payload["requests"]}
    resources = payload["resources"]
    used = {key: 0 for key in resources}
    options = {key: [] for key in requests}
    priorities = {}
    for option in payload["options"]:
        rid = option["request_id"]
        if rid not in requests:
            raise ValueError("Option has no matching request")
        if option.get("hard_failure") is not False or option.get("clash") is not False:
            continue
        keys = [option["section_resource"], *option["room_resources"]]
        if len(set(keys)) != len(keys) or any(key not in resources for key in keys):
            raise ValueError("Every resource needs explicit, unique evidence")
        row = requests[rid]
        context = priority_context(semester_type=row["semester_type"],
                                   class_level=row["class_level"],
                                   technical_elective=row["technical_elective"], clash=False)
        priority = priority_score(context, len(requests))
        if priority is None:
            continue
        priorities[rid] = priority
        options[rid].append((option, keys))

    def order(rid):
        stamp = _timestamp(requests[rid].get("submitted_at"))
        # Stable reference resolves planning order only, never a claimed staff priority.
        return (-priorities.get(rid, -1), stamp is None,
                stamp if stamp is not None else 0, rid)

    predictions, witness = {}, {}
    for rid in sorted(requests, key=order):
        row = requests[rid]
        preferred = {str(crn) for crn in row.get("requested_crns", [])}

        def available(item):
            return all(resources[key].get("remaining") is not None
                       and resources[key]["remaining"] - used[key] >= 1 for key in item[1])

        def preference(item, row=row, preferred=preferred):
            option, _ = item
            section = resources[option["section_resource"]]
            capacity, occupied = section.get("capacity"), section.get("occupied")
            if capacity is None or occupied is None or capacity <= 0:
                raise ValueError("Balance requires verified physical occupancy")
            fill = (occupied + used[option["section_resource"]] + 1) / capacity
            requested = row.get("any_section") or str(option["crn"]) in preferred
            return (fill, not requested, str(option["crn"]))

        feasible = [item for item in options[rid] if available(item)]
        if not feasible:
            predictions[rid] = "new section"  # Common pipeline holds this for staff review.
            continue
        selected, keys = min(feasible, key=preference)
        for key in keys:
            used[key] += 1
        predictions[rid] = ("requested section" if row.get("any_section")
                            or str(selected["crn"]) in preferred else "another section")
        witness[rid] = str(selected["crn"])
    return {"predictions": predictions, "provisional_witness": witness,
            "version": VERSION, "uses_fitted_model": False,
            "uses_opening_capacity_features": False, "uses_department_outcomes": False}

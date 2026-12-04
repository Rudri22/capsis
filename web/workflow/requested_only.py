"""Naive requested-section-only reference, with no learned model or allocator."""

from datetime import datetime, timezone

NAME = "Requested-section-only rules (no allocator)"
VERSION = "requested-only-first-come-v1"


def route(payload):
    """Give a fitting requested section if it has space; otherwise staff review."""
    resources = payload["resources"]
    used = {key: 0 for key in resources}

    def order(request):
        try:
            stamp = datetime.fromisoformat(request["submitted_at"].replace("Z", "+00:00"))
            stamp = (stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp)
            return (False, stamp.timestamp(), request["request_id"])
        except (KeyError, AttributeError, TypeError, ValueError):
            return (True, 0, request["request_id"])

    predictions, chosen = {}, {}
    for request in sorted(payload["requests"], key=order):
        rid = request["request_id"]
        preferred = {str(crn) for crn in request.get("requested_crns", [])}
        predictions[rid] = "new section"  # Internal hold-for-staff route, not a new class.
        for option in sorted(payload["options"], key=lambda item: str(item["crn"])):
            if (option["request_id"] != rid or option.get("hard_failure") is not False
                    or option.get("clash") is not False):
                continue
            if not request.get("any_section") and str(option["crn"]) not in preferred:
                continue
            keys = [option["section_resource"], *option["room_resources"]]
            if len(set(keys)) != len(keys) or any(key not in resources for key in keys):
                raise ValueError("Requested section requires verified, unique resources")
            if any(resources[key].get("remaining") is None
                   or resources[key]["remaining"] - used[key] < 1 for key in keys):
                continue
            for key in keys:
                used[key] += 1
            chosen[rid] = str(option["crn"])
            predictions[rid] = "requested section"
            break
    return {"predictions": predictions, "provisional_witness": chosen, "version": VERSION,
            "uses_fitted_model": False, "uses_department_outcomes": False}

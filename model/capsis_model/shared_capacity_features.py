"""Retrospective shared-room features without department decisions or overrides.

The archive is post-semester. Capping each registration code's enrollment at its
published limit is an explicit simulation, never evidence of actual opening counts.
All physical room users remain in the ledger, including non-requesting courses.
"""

import math
from collections import defaultdict

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

BASIS = "published-capped-retrospective-v1"
CAPACITY_INPUTS = (
    "asked_room_seats_left_at_open", "course_unmet_room", "course_total_requests_per_seat",
)


def text(value):
    return "" if pd.isna(value) else str(value).strip().removesuffix(".0")


def number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) and value >= 0 else None
    except (TypeError, ValueError):
        return None


def minute(value):
    try:
        hour, part = map(int, text(value).split(":"))
        return hour * 60 + part if 0 <= hour < 24 and 0 <= part < 60 else None
    except ValueError:
        return None


def build_inventory(sections, meetings):
    """Build overlapping room/time resources; merge course identity only for
    explicit exact-time sharing groups. Shared exam rooms still constrain seats
    but do not alone merge different registration course identities.
    """
    if sections.duplicated(["term_code", "crn"]).any():
        raise ValueError("Duplicate section identity")
    facts, slots, parents = {}, defaultdict(list), {}
    for row in sections.to_dict("records"):
        term, crn, course = text(row["term_code"]), text(row["crn"]), row["course"]
        public, enrolled = number(row["public_limit"]), number(row["enrolled"])
        facts[term, crn] = {
            "course": course, "public": public,
            "enrolled": min(public, enrolled) if None not in (public, enrolled) else None,
            "resources": {}, "issues": set(),
        }
        parents[term, course] = (term, course)

    def root(key):
        while parents[key] != key:
            key = parents[key]
        return key

    explicit_groups = defaultdict(list)
    blocked_rooms = set()
    for row in meetings.to_dict("records"):
        identity = text(row["term_code"]), text(row["crn"])
        if identity not in facts:
            raise ValueError("A room user is missing from the enrollment inventory")
        group = text(row.get("sharing_group_id"))
        if group and "exam" not in text(row.get("meeting_type")).lower():
            explicit_groups[identity[0], group].append(identity)
        status = text(row["room_capacity_status"])
        if status == "no room":
            facts[identity]["issues"].add("no fixed room resource")
            continue
        room = text(row["room"])
        start, end = minute(row["start_24"]), minute(row["end_24"])
        capacity = number(row["room_capacity"])
        days = text(row["days"])
        if (status not in {"confirmed", "from schedule"} or capacity is None
                or not room or start is None or end is None or start >= end
                or not days or set(days) - set("MTWRFSU")):
            facts[identity]["issues"].add("unverified room or meeting")
            if room:
                blocked_rooms.add((identity[0], room))
            continue
        for day in set(days):
            slots[identity[0], room, day].append((start, end, identity, capacity))
    for members in explicit_groups.values():
        keys = [(identity[0], facts[identity]["course"]) for identity in members]
        for key in keys[1:]:
            parents[root(key)] = root(keys[0])

    resources = {}
    for (term, room, day), rows in slots.items():
        bounds = sorted({value for start, end, _, _ in rows for value in (start, end)})
        for start, end in zip(bounds, bounds[1:], strict=False):
            active = {identity: capacity for a, b, identity, capacity in rows
                      if a < end and b > start}
            if not active:
                continue
            caps = set(active.values())
            known = ((term, room) not in blocked_rooms and len(caps) == 1
                     and all(facts[key]["enrolled"] is not None for key in active))
            capacity = next(iter(caps)) if len(caps) == 1 else None
            occupied = sum(facts[key]["enrolled"] or 0 for key in active)
            remaining = max(0, capacity - occupied) if known else None
            key = (term, room, day, start, end)
            resources[key] = {"members": set(active), "remaining": remaining,
                              "capacity": capacity, "enrolled": occupied}
            for identity in active:
                facts[identity]["resources"][key] = remaining
                if not known:
                    facts[identity]["issues"].add("unverified shared occupancy")
    for identity, fact in facts.items():
        limits = list(fact["resources"].values())
        fact["available"] = (
            min(limits) if limits and not fact["issues"] and all(v is not None for v in limits)
            else None
        )
        fact["family"] = root((identity[0], fact["course"]))
    return facts, resources


def maximum_places(identities, facts, resources):
    identities = sorted(set(identities))
    if not identities or any(facts[key]["available"] is None for key in identities):
        return None
    keys = sorted({pool for identity in identities for pool in facts[identity]["resources"]})
    limits = [resources[key]["remaining"] for key in keys]
    matrix = [[int(identity in resources[key]["members"]) for identity in identities]
              for key in keys]
    solution = milp(
        -np.ones(len(identities)), integrality=np.ones(len(identities)),
        bounds=Bounds(np.zeros(len(identities)), [facts[key]["available"] for key in identities]),
        constraints=LinearConstraint(np.array(matrix), np.zeros(len(keys)), limits),
        options={"time_limit": 5},
    )
    if not solution.success:
        raise ValueError("The shared course capacity calculation did not solve optimally")
    return int(round(-solution.fun))


def rebuild(table, requests, candidates, evidence, sections, meetings):
    """Replace only the three capacity inputs. Labels are carried through unchanged
    and are never consulted. Demand includes the same full source intake as the
    baseline. Only sections already enumerated by the baseline are offered.
    """
    facts, resources = build_inventory(sections, meetings)
    demand = defaultdict(int)
    courses = { (text(row.term_code), row.course) for row in requests.itertuples() }
    family_by_course = {(key[0], fact["course"]): fact["family"] for key, fact in facts.items()}
    for row in requests.itertuples():
        key = text(row.term_code), row.course
        demand[family_by_course.get(key, key)] += 1
    options = defaultdict(set)
    for row in candidates.itertuples():
        identity = text(row.term_code), text(row.option_id)
        if identity in facts:
            options[facts[identity]["family"]].add(identity)
    capacities, published = {}, defaultdict(float)
    unknown_published = set()
    for identity, fact in facts.items():
        if (identity[0], fact["course"]) not in courses:
            # Still include all codes in a known shared course family.
            if fact["family"] not in demand:
                continue
        if fact["public"] is None:
            unknown_published.add(fact["family"])
        else:
            published[fact["family"]] += fact["public"]
    for family, identities in options.items():
        capacities[family] = maximum_places(identities, facts, resources)
    result, audit = table.copy(), []
    result[list(CAPACITY_INPUTS)] = result[list(CAPACITY_INPUTS)].astype(float)
    for rid, row in table.iterrows():
        term = text(row.term_code)
        family = family_by_course.get((term, row.course), (term, row.course))
        chosen = text(evidence.loc[rid, "requested_crns"]).split() if rid in evidence.index else []
        known = [facts.get((term, crn), {}).get("available") for crn in chosen]
        # One scalar must not silently choose one of several unequal preferences.
        requested = known[0] if known and all(v == known[0] for v in known) else None
        available = capacities.get(family)
        seats = published.get(family)
        values = {
            "asked_room_seats_left_at_open": requested,
            "course_unmet_room": demand[family] - available if available is not None else None,
            "course_total_requests_per_seat": demand[family] / seats
            if seats and family not in unknown_published else None,
        }
        for field, value in values.items():
            result.at[rid, field] = np.nan if value is None else value
        audit.append({"request_id": rid, "capacity_basis": BASIS,
                      "family": family[1], "source_demand": demand[family],
                      "maximum_additional_places": available, **values})
    return result, pd.DataFrame(audit).set_index("request_id"), facts

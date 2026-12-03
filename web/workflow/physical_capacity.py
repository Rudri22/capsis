"""One physical seat ledger for live counts and the explicitly simulated replay."""

from collections import defaultdict


def ledger(term, sections=None, *, replay=False):
    sections = list(sections) if sections is not None else list(
        term.sections.select_related("headroom", "course", "workflow_restriction")
        .prefetch_related("enrolled_students")
    )
    rooms = {r.room: r for r in term.setup_rooms.all()}
    has_source = any(getattr(s, "headroom", None) for s in sections)
    facts, groups = {}, defaultdict(dict)
    for section in sections:
        source = getattr(section, "headroom", None)
        public = source.public_capacity if source else section.capacity
        room = source.room_capacity if source else section.room_capacity
        enrolled = source.enrolled if source else len(section.enrolled_students.all())
        if replay and source and None not in (public, enrolled):
            enrolled = min(public, enrolled)
        known = room is not None and enrolled is not None and (source or not has_source)
        remaining = max(0, room - enrolled) if known else None
        resources = source.resources if source else None
        if source:
            if resources == []:
                remaining = 0
            elif resources is None:
                if source.seats_left is None:
                    remaining = None
                if "?" in source.note or "check whether" in source.note.lower():
                    remaining = 0
                if "shared" in source.note.lower():
                    resources = [{"key": "legacy:" + source.room, "room": source.room,
                                  "status": "confirmed", "left": source.seats_left}]
        facts[section.pk] = {
            "starting_enrolled": enrolled, "starting_available": remaining,
            "room_capacity": room, "pools": {}, "shared_with": [],
            "shared_enrolled": None, "pool_details": {},
        }
        for resource in resources or []:
            groups[resource["key"]][section.pk] = (section, resource)
    for key, members in groups.items():
        entries = list(members.values())
        room = rooms.get(entries[0][1]["room"])
        # Setup resources identify an exact room/time segment. Imported legacy
        # pools use the tightest supplied physical capacity for their members.
        capacities = [resource.get("capacity", facts[section.pk]["room_capacity"])
                      for section, resource in entries]
        capacity = room.capacity if room and room.status == "confirmed" else (
            min(capacities) if all(v is not None for v in capacities) else None
        )
        verified = (
            capacity is not None and (room is None or room.status == "confirmed")
            and all(r.get("status") in {"confirmed", "from schedule"} and r.get("left") is not None
                    and facts[s.pk]["starting_enrolled"] is not None for s, r in entries)
        )
        occupied = sum(facts[pk]["starting_enrolled"] or 0 for pk in members)
        remaining = max(0, capacity - occupied) if verified else 0
        for pk, (_section, _) in members.items():
            fact = facts[pk]
            fact["pools"][key] = remaining
            fact["pool_details"][key] = {
                "room": entries[0][1]["room"],
                "capacity": capacity if verified else None,
                "enrolled": occupied if verified else None,
                "shared_with": [
                    f"{other.course.code} · Section {other.number} · CRN {other.crn}"
                    for other, _ in entries if other.pk != pk
                ],
            }
            if fact["starting_available"] is not None:
                fact["starting_available"] = min(fact["starting_available"], remaining)
            if len(members) > 1:
                fact["shared_with"] = sorted(set(fact["shared_with"]) | {
                    f"{other.course.code} · Section {other.number} · CRN {other.crn}"
                    for other, _ in entries if other.pk != pk
                })
                fact["shared_enrolled"] = max(fact["shared_enrolled"] or 0, occupied)
    for section in sections:
        rule = getattr(section, "workflow_restriction", None)
        if rule and rule.no_additional_students:
            facts[section.pk]["starting_available"] = 0
    return facts


def spend(facts, used):
    """An approval consumes one seat in each meeting pool, once per section."""
    pool_used = defaultdict(int)
    for pk, fact in facts.items():
        for key in fact["pools"]:
            pool_used[key] += used.get(pk, 0)
    balances, pools = {}, {}
    for pk, fact in facts.items():
        assigned = used.get(pk, 0)
        remaining = fact["starting_available"]
        if remaining is not None:
            remaining = max(0, remaining - assigned)
        pools[pk] = {key: max(0, limit - pool_used[key])
                     for key, limit in fact["pools"].items()}
        if remaining is not None and pools[pk]:
            remaining = min(remaining, *pools[pk].values())
        balances[pk] = {
            **fact, "approved": assigned, "available": remaining,
            "enrolled": None if fact["starting_enrolled"] is None
            else fact["starting_enrolled"] + assigned,
        }
        if pools[pk]:
            key = min(pools[pk], key=lambda key: pools[pk][key])
            balances[pk]["seat_check"] = {
                **fact["pool_details"][key], "agreed": pool_used[key],
                "available": pools[pk][key],
            }
        else:
            balances[pk]["seat_check"] = {
                "room": "", "capacity": fact["room_capacity"],
                "enrolled": fact["starting_enrolled"], "agreed": assigned,
                "available": remaining, "shared_with": [],
            }
    return balances, pools

"""Offline requested-first substitute for manual placement, with shared safety checks."""

from collections import Counter, defaultdict

from . import pr70, services
from .department_schedules import review_schedule
from .physical_capacity import ledger, spend

POLICIES = ("priority_requested_first", "oldest_requested_first", "priority_least_fill")


def build(term, roster, *, policy="priority_requested_first"):
    """No learned routing, optimizer calls, labels, writes or official registrations."""
    if policy not in POLICIES:
        raise ValueError("Unknown manual-rule setting")
    floors = pr70.table("pr70_standing_floors.csv", "standing_floor")
    facts = ledger(term, replay=True)
    sections = list(term.sections.select_related("course", "headroom")
                    .prefetch_related("meetings"))
    by_course = defaultdict(list)
    for section in sections:
        by_course[section.course_id].append(section)
    used, pending = Counter(), defaultdict(list)
    allocations, paths = {}, {}

    def order(item):
        reference, row = item
        priority = int(row.student.class_level == 4)
        date = row.submitted_at.isoformat() if row.submitted_at else "9999"
        return (0 if policy == "oldest_requested_first" else -priority, date, reference)

    for _, row in sorted(roster.items(), key=order):
        key = str(row.pk)
        allocations[key] = {"section_id": None, "review": ""}
        paths[key] = []
        floor = floors.get(row.course.code)
        if floor is not None and 0 < row.student.class_level < floor:
            paths[key].append({"label": "Historical class-standing guard"})
            allocations[key]["review"] = "Standing proxy requires department review."
            continue
        current, _, _, missing = review_schedule(row.student, term)
        preferred = services.preferred_section_ids(row)
        answers = {a["id"]: a.get("value") for a in getattr(
            getattr(row, "submission", None), "answers", [])}
        if missing or (not preferred and answers.get("any_section") != "yes"):
            allocations[key]["review"] = "Missing timetable or recorded section permission."
            continue
        if any(section.pk in preferred for section in current):
            allocations[key]["review"] = (
                "Requested section already appears in the uploaded timetable. "
                "Confirm the existing registration; no duplicate seat is needed."
            )
            continue
        balances, _ = spend(facts, used)
        candidates = []
        for section in by_course[row.course_id]:
            source = services.snapshot(section)
            public = source.public_capacity if source else section.capacity
            fact = facts[section.pk]
            if (None in (public, fact["starting_enrolled"], fact["room_capacity"])
                    or public <= 0 or not balances[section.pk]["available"]):
                continue
            if (not services.known_time(section) or not services.meetings(section)
                    or services.academic_issue(row, section)):
                continue
            if any(services.overlaps(section, held)
                   for held in current + pending[row.student_id]):
                continue
            candidates.append(section)

        def choose(section, preferred=preferred, balances=balances):
            check = balances[section.pk]["seat_check"]
            projected = ((check["enrolled"] + check["agreed"] + 1)
                         / check["capacity"]) if check["capacity"] else 1
            return (section.pk not in preferred,
                    projected if policy == "priority_least_fill" else 0, section.crn)

        if candidates:
            selected = min(candidates, key=choose)
            used[selected.pk] += 1
            pending[row.student_id].append(selected)
            allocations[key]["section_id"] = selected.pk
        else:
            allocations[key]["review"] = "No fitting section under the common verified constraints."
    return {"allocations": allocations, "paths": paths}

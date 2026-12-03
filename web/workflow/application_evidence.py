"""Aggregate offline evidence; request-level rows remain outside shared reports."""

import random
from collections import Counter, defaultdict

from . import services
from .department_schedules import review_schedule
from .management.commands.evaluate_capacity_model import room_fill_spread


def summarize(term, roster, result, department, facts):
    sections = {section.pk: section for section in term.sections.select_related("course")}
    additional = Counter()
    rows = []
    for reference, request in roster.items():
        item = result["allocations"][str(request.pk)]
        section = sections.get(item.get("section_id"))
        existing = False
        preferred = set(services.preferred_section_ids(request))
        if section:
            additional[section.pk] += 1
        elif "already appears in the uploaded timetable" in item.get("review", ""):
            current, *_ = review_schedule(request.student, term)
            section = next((s for s in current if s.pk in preferred), None)
            existing = section is not None
        decision = department[reference]
        accepted = decision["outcome"].startswith("placed")
        rows.append({
            "student": request.student_id,
            "major": request.student.major or "Unknown",
            "standing": (f"E{request.student.class_level}"
                         if request.student.class_level in (1, 2, 3, 4) else
                         "Graduate" if request.student.class_level in (5, 6) else "Unknown"),
            "offered": section is not None,
            "existing": existing,
            "department_accepted": accepted,
            "exact_crn": bool(section and accepted and section.crn == decision["placed_crn"]),
            "standing_guard": any(check.get("label") == "Historical class-standing guard"
                                  for check in result["paths"][str(request.pk)]),
        })
    pool_used = Counter()
    for pk, count in additional.items():
        limit = facts[pk]["starting_available"]
        if limit is None or count > limit:
            raise services.WorkflowError("Audit proposal exceeded verified section capacity.")
        for pool in facts[pk]["pools"]:
            pool_used[pool] += count
    for fact in facts.values():
        for pool, limit in fact["pools"].items():
            if pool_used[pool] and (limit is None or pool_used[pool] > limit):
                raise services.WorkflowError("Audit proposal exceeded a shared room limit.")

    def count(field):
        return sum(row[field] for row in rows)
    return {
        "requests": len(rows), "students": len({row["student"] for row in rows}),
        "offers_or_confirmations": count("offered"),
        "new_seat_suggestions": sum(additional.values()),
        "existing_confirmations": count("existing"),
        "unresolved_reviews": len(rows) - count("offered"),
        "exact_department_crn_matches": count("exact_crn"),
        "offered_by_both": sum(row["offered"] and row["department_accepted"] for row in rows),
        "offer_despite_department_rejection": sum(
            row["offered"] and not row["department_accepted"] for row in rows),
        "standing_guard_cases": count("standing_guard"),
        "projected_room_fill_spread_pp": room_fill_spread(term, facts, additional),
        "additional_physical_violations": 0,
    }, rows


def paired_student_interval(first, second, *, draws=2000, seed=0):
    """Paired cluster bootstrap of offer-rate difference; no claim of future validity."""
    if draws < 1 or len(first) != len(second) or not first:
        raise ValueError("A nonempty paired cohort and positive draw count are required.")
    grouped = defaultdict(lambda: [0, 0])
    for left, right in zip(first, second, strict=True):
        if left["student"] != right["student"]:
            raise ValueError("The two arms must keep requests in the same student order.")
        grouped[left["student"]][0] += int(left["offered"]) - int(right["offered"])
        grouped[left["student"]][1] += 1
    groups = list(grouped.values())
    rng = random.Random(seed)
    samples = []
    for _ in range(draws):
        selected = rng.choices(groups, k=len(groups))
        samples.append(100 * sum(row[0] for row in selected) / sum(row[1] for row in selected))
    samples.sort()
    return {
        "method": "paired student-cluster percentile bootstrap",
        "draws": draws, "seed": seed,
        "offer_rate_difference_pp": 100 * sum(row[0] for row in groups) / len(first),
        "interval_95_percent_pp": [samples[int(.025 * (draws - 1))],
                                   samples[int(.975 * (draws - 1))]],
        "scope": "Variation within this retrospective cohort; not prospective generalization.",
    }


def grouped_outcomes(rows, *, minimum=10):
    if minimum < 10:
        raise ValueError("Shared subgroup reports require at least ten requests per group.")
    output = {}
    for attribute in ("major", "standing"):
        groups = defaultdict(list)
        for row in rows:
            groups[row[attribute]].append(row)
        public = []
        suppressed = 0
        for name, members in sorted(groups.items()):
            if len(members) < minimum:
                suppressed += 1
                continue
            public.append({
                "group": name, "requests": len(members),
                "offers_or_confirmations": sum(row["offered"] for row in members),
                "unresolved_reviews": sum(not row["offered"] for row in members),
                "exact_department_crn_matches": sum(row["exact_crn"] for row in members),
                "standing_guard_cases": sum(row["standing_guard"] for row in members),
            })
        output[attribute] = {"groups": public, "suppressed_small_groups": suppressed}
    return {"minimum_requests_per_group": minimum, "by": output,
            "interpretation": "Descriptive rates; not proof of equal eligibility or causal bias."}

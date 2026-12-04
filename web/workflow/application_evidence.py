"""Aggregate offline evidence; request-level rows remain outside shared reports."""

import random
from collections import Counter, defaultdict
from itertools import combinations

from . import services
from .department_schedules import review_schedule
from .management.commands.evaluate_capacity_model import room_fill_spread


def audit_timetables(term, roster, result):
    """Check actual proposed sections independently of solver diagnostics."""
    sections = {s.pk: s for s in term.sections.prefetch_related("meetings")}
    groups = defaultdict(list)
    unknown = current_conflicts = pair_conflicts = pairs = 0
    for request in roster.values():
        section = sections.get(result["allocations"][str(request.pk)].get("section_id"))
        if section is None:
            continue
        current, *_ = review_schedule(request.student, term)
        unknown += int(not services.known_time(section))
        current_conflicts += sum(services.overlaps(section, held) for held in current)
        groups[request.student_id].append(section)
    for offered in groups.values():
        for first, second in combinations(offered, 2):
            pairs += 1
            pair_conflicts += int(services.overlaps(first, second))
    if unknown or current_conflicts or pair_conflicts:
        raise services.WorkflowError("Audit found an unknown or conflicting proposed timetable.")
    return {
        "new_suggestions_checked": sum(len(group) for group in groups.values()),
        "unknown_time_new_suggestions": unknown,
        "overlaps_with_supplied_existing_schedule": current_conflicts,
        "new_suggestion_pairs_checked": pairs,
        "new_suggestion_pair_overlaps": pair_conflicts,
        "scope": "Known supplied meetings only; not a prerequisite/transcript certificate",
    }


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
            "course": request.course.code,
            "section_crn": section.crn if section else None,
            "preferred_offer": bool(section and section.pk in preferred),
            "department_outcome": decision["outcome"],
            "department_crn": decision["placed_crn"] if accepted else None,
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
        "preferred_section_offers": count("preferred_offer"),
        "other_section_offers": count("offered") - count("preferred_offer"),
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


def _group_counts(rows):
    return {
        "offers_or_confirmations": sum(row["offered"] for row in rows),
        "unresolved_reviews": sum(not row["offered"] for row in rows),
        "exact_department_crn_matches": sum(row["exact_crn"] for row in rows),
        "standing_guard_cases": sum(row["standing_guard"] for row in rows),
        "department_accepted": sum(row["department_accepted"] for row in rows),
        "department_rejected": sum(not row["department_accepted"] for row in rows),
        "offered_by_both": sum(row["offered"] and row["department_accepted"] for row in rows),
        "offered_despite_department_rejection": sum(
            row["offered"] and not row["department_accepted"] for row in rows),
        "department_accepted_but_unresolved": sum(
            not row["offered"] and row["department_accepted"] for row in rows),
        "department_rejected_and_unresolved": sum(
            not row["offered"] and not row["department_accepted"] for row in rows),
    }


def _group_rate_intervals(members, fields, *, draws, seed):
    students = defaultdict(list)
    for row in members:
        students[row["student"]].append(row)
    if len(students) < 2:
        return {field: None for field in fields}
    blocks = [(len(rows), _group_counts(rows)) for rows in students.values()]
    samples = {field: [] for field in fields}
    rng = random.Random(seed)
    for _ in range(draws):
        picked = rng.choices(blocks, k=len(blocks))
        denominator = sum(size for size, _ in picked)
        for field in fields:
            samples[field].append(100 * sum(count[field] for _, count in picked) / denominator)
    for values in samples.values():
        values.sort()
    return {field: [values[int(.025 * (draws - 1))], values[int(.975 * (draws - 1))]]
            for field, values in samples.items()}


def grouped_outcomes(rows, *, minimum=10, draws=2000, seed=0):
    if minimum < 10:
        raise ValueError("Shared subgroup reports require at least ten requests per group.")
    if draws < 1:
        raise ValueError("Subgroup uncertainty needs positive bootstrap draws.")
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
            counts = _group_counts(members)
            public.append({
                "group": name, "requests": len(members),
                "students": len({row["student"] for row in members}),
                **counts,
                "rates_percent": {key: 100 * value / len(members) for key, value in counts.items()},
                "rate_intervals_95_percent": _group_rate_intervals(
                    members, counts, draws=draws, seed=seed),
            })
        output[attribute] = {"groups": public, "suppressed_small_groups": suppressed}
    return {"minimum_requests_per_group": minimum, "by": output,
            "uncertainty": {"method": "within-group student-cluster percentile bootstrap",
                            "draws": draws, "seed": seed,
                            "estimand": "request-weighted rates on the same group requests",
                            "single_student_group_interval": None},
            "interpretation": "Department-paired descriptive rates show disagreements, not "
                              "their cause. Intervals describe conditional cohort variation; "
                              "overlap does not establish equality or a significance test. "
                              "Small student-cluster counts limit uncertainty estimates."}

"""Compare concrete section plans against the department, without running a solver."""

import argparse
import json
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path


def _unique(rows, field):
    indexed = {}
    for row in rows:
        key = row.get(field)
        if not isinstance(key, str) or not key.strip() or key in indexed:
            raise ValueError(f"Every {field} must be a unique, nonempty string")
        indexed[key] = row
    return indexed


def _section_in_course(crn, course, sections):
    return isinstance(crn, str) and crn in sections and sections[crn]["course"] == course


def compare_plans(snapshot):
    """Measure access, then the largest fill-rate gap, then requested-section matches.

    The snapshot covers one term. Plans give each request's final CRN or null.
    A retained enrollment keeps the original CRN and a transfer releases that seat.
    Approved optional sections have initially_open=false and zero initial occupancy.
    The caller must establish inventory completeness, eligibility, and timetable and
    shared-room feasibility. This module checks section counts and compares outcomes.
    """
    if snapshot.get("evidence_status") not in ("synthetic", "verified_request_time"):
        raise ValueError("Comparison needs a synthetic or verified request-time snapshot")
    if not str(snapshot.get("evidence_reference") or "").strip():
        raise ValueError("Supply the source or synthetic example reference")
    if snapshot.get("complete_section_inventory") is not True:
        raise ValueError("A complete shared section inventory is required")
    if not isinstance(snapshot.get("term_code"), str) or not snapshot["term_code"].strip():
        raise ValueError("Supply one term_code as text")

    sections = _unique(snapshot["sections"], "crn")
    requests = _unique(snapshot["requests"], "request_id")
    if not sections or not requests:
        raise ValueError("Sections and requests are required")
    for section in sections.values():
        capacity = section["usable_capacity"]
        occupied = section["starting_enrollment"]
        initially_open = section.get("initially_open", True)
        if (
            type(capacity) is not int or capacity <= 0 or type(occupied) is not int
            or not 0 <= occupied <= capacity or type(initially_open) is not bool
            or not isinstance(section.get("course"), str) or not section["course"].strip()
            or (not initially_open and occupied != 0)
        ):
            raise ValueError("Invalid fixed capacity, starting enrollment or course for a section")

    initially_open = {crn for crn, s in sections.items() if s.get("initially_open", True)}
    student_courses = set()
    cohorts = defaultdict(list)
    held = Counter()
    for request_id, request in requests.items():
        student, course = request.get("student"), request.get("course")
        if not all(isinstance(value, str) and value.strip() for value in (student, course)):
            raise ValueError("Requests need a student and a course")
        if (student, course) in student_courses:
            raise ValueError("Duplicate student/course request in the comparison")
        student_courses.add((student, course))
        cohorts[course].append(request_id)
        for field in ("held_crn", "requested_crn"):
            crn = request[field]
            if crn is not None and not _section_in_course(crn, course, sections):
                raise ValueError(f"{field} is outside the request's course inventory")
        if request["held_crn"] is not None:
            held[request["held_crn"]] += 1
    if any(held[crn] > sections[crn]["starting_enrollment"] for crn in held):
        raise ValueError("Starting enrollment does not include all recorded held seats")

    def summarize(plan):
        final = plan["final_sections"]
        opened = plan["opened_sections"]
        if set(final) != set(requests):
            raise ValueError("Each plan must account for exactly the same requests")
        if (
            not isinstance(opened, list) or any(not isinstance(crn, str) for crn in opened)
            or len(set(opened)) != len(opened) or set(opened) - (sections.keys() - initially_open)
        ):
            raise ValueError("Opened sections must be unique and come from the approved inventory")
        active = initially_open | set(opened)
        enrollment = {crn: sections[crn]["starting_enrollment"] for crn in active}
        for rid, request in requests.items():
            initial, placed = request["held_crn"], final[rid]
            if placed is not None and (
                not _section_in_course(placed, request["course"], sections) or placed not in active
            ):
                raise ValueError("A final placement is outside the active course inventory")
            if initial is not None:
                enrollment[initial] -= 1
            if placed is not None:
                enrollment[placed] += 1
        if any(not 0 <= n <= sections[crn]["usable_capacity"] for crn, n in enrollment.items()):
            raise ValueError("A plan violates the starting enrollment or usable section capacity")

        by_course = defaultdict(list)
        for crn, n in sorted(enrollment.items()):
            section = sections[crn]
            by_course[section["course"]].append({
                "crn": crn, "starting_enrollment": section["starting_enrollment"],
                "capacity": section["usable_capacity"], "final_enrollment": n,
                "fill_pct": round(100 * n / section["usable_capacity"], 4),
            })
        results = {}
        for course, ids in cohorts.items():
            course_sections = by_course[course]
            fill = [Fraction(row["final_enrollment"], row["capacity"]) for row in course_sections]
            results[course] = {
                "served": sum(final[rid] is not None for rid in ids),
                "new_access": sum(
                    requests[rid]["held_crn"] is None and final[rid] is not None for rid in ids
                ),
                "lost_access": sum(
                    requests[rid]["held_crn"] is not None and final[rid] is None for rid in ids
                ),
                "requested_section_matches": sum(
                    final[rid] is not None and final[rid] == requests[rid]["requested_crn"]
                    for rid in ids
                ),
                "sections": course_sections,
                "gap": max(fill) - min(fill) if len(fill) > 1 else None,
            }
        return results

    department = summarize(snapshot["department"])
    model = summarize(snapshot["model"])
    output = []
    for course, ids in sorted(cohorts.items()):
        a, b = department[course], model[course]
        gap_a, gap_b = a.pop("gap"), b.pop("gap")
        access_change = b["served"] - a["served"]
        gap_change = gap_b - gap_a if gap_a is not None and gap_b is not None else None
        access_check = "worse" if access_change < 0 else "meets"
        if gap_change is not None:
            balance_check = "worse" if gap_change > 0 else "meets"
        elif gap_a is None and gap_b is None:
            balance_check = "not_applicable"
        else:
            balance_check = "not_comparable"
        if access_check == "worse" or balance_check == "worse":
            verdict = "falls_short"
        elif balance_check == "not_comparable":
            verdict = "needs_review"
        else:
            verdict = "meets_access_and_applicable_balance_targets"
        a["fill_gap_pp"] = None if gap_a is None else round(float(gap_a * 100), 4)
        b["fill_gap_pp"] = None if gap_b is None else round(float(gap_b * 100), 4)
        output.append({
            "course": course, "requests": len(ids),
            "requests_with_requested_crn": sum(requests[rid]["requested_crn"] is not None for rid in ids),
            "department": a, "model": b,
            "access_change": access_change,
            "fill_gap_change_pp": None if gap_change is None else round(float(gap_change * 100), 4),
            "requested_section_change": b["requested_section_matches"] - a["requested_section_matches"],
            "same_active_sections": [r["crn"] for r in a["sections"]] == [r["crn"] for r in b["sections"]],
            "access_check": access_check, "balance_check": balance_check, "verdict": verdict,
        })
    return {
        "term_code": snapshot["term_code"],
        "evidence_status": snapshot["evidence_status"],
        "evidence_reference": snapshot["evidence_reference"],
        "scope": "Access and fill-rate comparison; eligibility and shared-resource feasibility require separate validation.",
        "verdict_counts": dict(Counter(row["verdict"] for row in output)),
        "courses": output,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--out", type=Path, help="Write course-level JSON to a new file")
    args = parser.parse_args()
    report = json.dumps(compare_plans(json.loads(args.snapshot.read_text(encoding="utf-8"))), indent=2)
    if args.out is None:
        print(report)
    else:
        with args.out.open("x", encoding="utf-8") as handle:
            handle.write(report + "\n")


if __name__ == "__main__":
    main()

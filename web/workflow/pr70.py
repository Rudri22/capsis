"""Website adapter for PR70's frozen tree, standing guard and joint allocator.

The safe JSON tree is exported from the exact committed fitted artifact. The
allocation overlay preserves tree classifications. Balancing selects among
permitted sections; department agreements remain fixed pending seats.
"""

import csv
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

from . import services

REVISION = "6043ccc73be343a4e07f67b7217c367b66167574"
FITTED_SHA256 = "6145dfbcc06f988e9af6a37c3e5d97b539b4f4381aeba0973667b032d031b462"
CAPACITY_POLICY = "shared-physical-vacancies-v2"
ALLOCATION_POLICY = "tree-classification-preserved-v1"
ARTIFACTS = Path(__file__).with_name("model_artifacts")


def table(name, field):
    with (ARTIFACTS / name).open(newline="") as stream:
        return {row["course"]: int(row[field]) for row in csv.DictReader(stream)}


def build(
    term, roster, artifact, prepared, *, existing_reviews=None, existing_recommendations=None
):
    from . import demo_tree
    from .department_schedules import review_schedule

    floors = table("pr70_standing_floors.csv", "standing_floor")
    sections = list(term.sections.select_related("course").prefetch_related("meetings"))
    section_map = {section.pk: section for section in sections}
    records = demo_tree.review_records(term) if existing_reviews is None else existing_reviews
    old_recommendations = (demo_tree.results(term) if existing_recommendations is None
                           else existing_recommendations)
    fixed = demo_tree.assigned_sections(term, old_recommendations, records)
    fixed_sections = {
        row.pk: section_map[fixed[row.pk]] for row in roster.values()
        if row.pk in fixed and fixed[row.pk] in section_map
    }
    balances, shared = demo_tree.section_balances(term, old_recommendations, records)
    demand = Counter(
        section_map[pk].crn for row in roster.values()
        for pk in services.preferred_section_ids(row) if pk in section_map
    )
    capacity_plan, resources = {}, {}
    for section in sections:
        baseline = balances[section.pk]
        snapshot = services.snapshot(section)
        public = snapshot.public_capacity if snapshot else section.capacity
        occupied = baseline["starting_enrolled"]
        room = baseline["room_capacity"]
        if (None in (public, occupied, room) or public <= 0
                or baseline["starting_available"] is None):
            continue
        remaining = baseline["starting_available"]
        capacity = occupied + remaining
        if capacity <= 0:
            continue
        reserved = sum(s.pk == section.pk and not records[pk].get("already_registered")
                       for pk, s in fixed_sections.items())
        capacity_plan[section.crn] = {
            "published": public, "enrolled": occupied, "room_capacity": room,
            "capacity_policy": CAPACITY_POLICY,
            "suggested_extra_seats": min(demand[section.crn], remaining),
            "available": remaining,
        }
        key = "section:" + section.crn
        resources[key] = {"remaining": max(0, remaining - reserved),
                          "capacity": capacity, "occupied": occupied + reserved,
                          "balance_group": section.course.code}
        for pool, available in shared.get(section.pk, {}).items():
            resources.setdefault("pool:" + pool, {"remaining": max(0, available)})

    predictions, recommendations, paths, allocations, reasons = {}, {}, {}, {}, {}
    requests, options, candidates = [], [], []
    for reference, row in roster.items():
        entry = prepared["requests"][reference]
        if (row.student.pseudonym, row.course.code) != (entry["student"], entry["course"]):
            raise services.WorkflowError("Prepared model inputs do not match this request.")
        if set(entry["features"]) != set(artifact["input_columns"]):
            raise services.WorkflowError("The model's ten input fields do not match.")
        choice, checks = demo_tree.explain(entry["features"], artifact)
        key = str(row.pk)
        predictions[key] = choice
        reasons[key] = demo_tree.explanation_bullets(entry["features"], artifact)
        floor = floors.get(row.course.code)
        level = row.student.class_level
        guarded = floor is not None and level > 0 and level < floor
        if guarded:
            standing = f"E{level}" if level <= 4 else "graduate"
            minimum = f"E{floor}" if floor <= 4 else "graduate"
            checks.append({"label": "Historical class-standing guard", "other": "",
                           "evidence": f"Student standing {standing} is below the course's "
                           f"historical minimum ({minimum}). Department review is required; "
                           "this does not verify prerequisites."})
        recommendations[key], paths[key] = choice, checks
        allocations[key] = {"section_id": None, "review": ""}
        if row.pk in fixed_sections:
            selected = fixed_sections[row.pk]
            allocations[key] = {"section_id": selected.pk, "review": "",
                                "department_choice_preserved": True}
            continue
        if records.get(row.pk, {}).get("agreed") is False:
            allocations[key]["review"] = "The department's disagreement is preserved."
            continue
        if guarded:
            allocations[key]["review"] = (
                "Class standing needs department review. The tree classification is unchanged."
            )
            continue
        current, _, _, missing = review_schedule(row.student, term)
        pending = demo_tree.pending_allocations(row, old_recommendations, records)
        dropped = {drop["crn"] for _, drop in pending if drop}
        effective = [s for s in current if s.crn not in dropped]
        effective += [s for s, _ in pending]
        preferred = services.preferred_section_ids(row)
        preferred_crns = [section_map[pk].crn for pk in preferred if pk in section_map]
        answers = {a["id"]: a.get("value") for a in getattr(
            getattr(row, "submission", None), "answers", []
        )}
        any_section = answers.get("any_section") == "yes"
        if missing or (not preferred_crns and not any_section):
            allocations[key]["review"] = (
                "Link the student's timetable first." if missing
                else "No preferred CRN or explicit permission for any section is recorded."
            )
            continue
        if any(section.crn in preferred_crns for section in current):
            allocations[key]["review"] = (
                "Requested section already appears in the uploaded timetable. "
                "Confirm the existing registration; no duplicate seat is needed."
            )
            continue
        requests.append({
            "request_id": key, "term_code": term.code, "student": row.student.pseudonym,
            "course": row.course.code, "is_lab": row.course.is_lab,
            "requested_crn": preferred_crns[0] if preferred_crns else "",
            "requested_crns": preferred_crns, "any_section": any_section,
            "prediction": choice, "semester_type": term.term_type,
            "class_level": {1: "E1", 2: "E2", 3: "E3", 4: "E4", 5: "graduate",
                            6: "graduate"}.get(level),
            "technical_elective": None, "submitted_at": (
                row.submitted_at.isoformat() if row.submitted_at else None),
        })
        for section in sections:
            section_key = "section:" + section.crn
            if section.course_id != row.course_id or section_key not in resources:
                continue
            if not services.known_time(section) or not services.meetings(section):
                continue
            if services.academic_issue(row, section):
                continue
            if any(services.overlaps(section, held) for held in effective):
                continue
            room_key = "room:" + section.crn
            resources[room_key] = {"remaining": resources[section_key]["remaining"]}
            option = {"request_id": key, "term_code": term.code, "crn": section.crn,
                      "section_resource": section_key,
                      "room_resources": [room_key] + ["pool:" + pool for pool in
                                                     shared.get(section.pk, {})],
                      "hard_failure": False, "clash": False}
            options.append(option)
            candidates.append((row, section, option))
    # Two new suggestions for one student must also fit one another.
    for index, (row, section, option) in enumerate(candidates):
        for other, other_section, other_option in candidates[index + 1:]:
            if row.pk == other.pk or row.student_id != other.student_id:
                continue
            if services.overlaps(section, other_section):
                pool = f"conflict:{row.pk}:{section.pk}:{other.pk}:{other_section.pk}"
                resources[pool] = {"remaining": 1}
                option["room_resources"].append(pool)
                other_option["room_resources"].append(pool)
    result = {"proposals": [], "review": {}}
    if requests:
        try:
            process = subprocess.run(
                [sys.executable, str(Path(__file__).with_name("pr70_runner.py"))],
                input=json.dumps({"term": term.code, "requests": requests,
                                  "options": options, "resources": resources}),
                capture_output=True, text=True, timeout=180, check=True,
            )
            result = json.loads(process.stdout)
        except (subprocess.SubprocessError, ValueError) as exc:
            raise services.WorkflowError(
                "The PR70 allocator could not finish. No department decisions were changed."
            ) from exc
    rows = {str(row.pk): row for row in roster.values()}
    for proposal in result["proposals"]:
        key = proposal["request_id"]
        row = rows[key]
        section = next(s for s in sections if s.crn == proposal["crn"]
                       and s.course_id == row.course_id)
        allocations[key] = {"section_id": section.pk, "review": ""}
        # Allocation adds a section to the tree decision; it cannot reclassify it.
    for key, reason in result.get("staff_review", {}).items():
        allocations[key]["review"] = reason
    for departure in result.get("tree_category_departures", []):
        paths[departure["request_id"]].append({
            "label": "Joint section allocation", "evidence": departure["reason"], "other": "",
        })
    timestamps = {request["request_id"]: request["submitted_at"] for request in requests}
    ties = []
    for tie in result.get("priority_ties", []):
        resource = resources.get(tie["resource"], {})
        times = [timestamps.get(key) for key in tie["request_ids"]]
        present = [time for time in times if time]
        ties.append({**tie, "remaining": resource.get("remaining"),
                     "missing_timestamps": len(times) - len(present),
                     "repeated_timestamps": len(present) - len(set(present))})
    return {"recommendations": recommendations, "paths": paths,
            "allocation_policy": ALLOCATION_POLICY,
            "capacity_policy": CAPACITY_POLICY,
            "decision_reasons": reasons,
            "input_features": {str(row.pk): prepared["requests"][reference]["features"]
                               for reference, row in roster.items()},
            "priority_ties": ties,
            "tree_predictions": predictions, "allocations": allocations,
            "capacity_plan": capacity_plan, "optimizer_diagnostics": result.get(
                "optimizer_diagnostics", {}), "standing_guard": True,
            "fitted_artifact_sha256": FITTED_SHA256,
            "tree_category_departures": result.get("tree_category_departures", [])}

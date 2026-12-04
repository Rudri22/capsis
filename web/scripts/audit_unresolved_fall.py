"""Audit unresolved Fall assignments on an isolated reviewer database."""

import argparse
import json
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch

NO_SECTION = (
    "No proposed section under the supplied constraints; review seat capacity and alternatives."
)


def resources_for(option):
    return [option["section_resource"], *option["room_resources"]]


def count_preflight_blocks(term, roster, payload, baseline):
    from workflow import services
    from workflow.department_schedules import review_schedule

    option_requests = {option["request_id"] for option in payload["options"]}
    section_lists = defaultdict(list)
    for section in term.sections.select_related("course").prefetch_related("meetings"):
        section_lists[section.course_id].append(section)
    counts = Counter()
    for request in roster.values():
        key = str(request.pk)
        if key in option_requests or baseline["staff_review"].get(key) != NO_SECTION:
            continue
        current, _, _, missing = review_schedule(request.student, term)
        if missing:
            raise ValueError("Missing timetables should be reported before this stage")
        reasons = set()
        for section in section_lists[request.course_id]:
            if "section:" + section.crn not in payload["resources"]:
                reasons.add("missing_verified_section_resource")
            elif not services.known_time(section) or not services.meetings(section):
                reasons.add("missing_section_meeting")
            elif services.academic_issue(request, section):
                reasons.add("academic_eligibility_check")
            elif any(services.overlaps(section, held) for held in current):
                reasons.add("timetable_clash")
            else:
                raise ValueError("Replayed preflight found an option absent from the adapter")
        reason = next(iter(reasons)) if len(reasons) == 1 else (
            "mixed_section_blocks" if reasons else "no_catalog_sections"
        )
        counts[reason] += 1
    return dict(sorted(counts.items()))


def audit(payload, baseline, runner):
    requests = {row["request_id"]: row for row in payload["requests"]}
    options = defaultdict(list)
    by_key = {}
    for option in payload["options"]:
        request_id = option["request_id"]
        options[request_id].append(option)
        by_key[request_id, option["crn"]] = option
    used = Counter(
        key
        for proposal in baseline["proposals"]
        for key in resources_for(by_key[proposal["request_id"], proposal["crn"]])
    )
    initial = {key: resource["remaining"] for key, resource in payload["resources"].items()}
    remaining = {key: amount - used[key] for key, amount in initial.items()}
    assert all(amount >= 0 for amount in remaining.values())

    group = [key for key in requests if baseline["staff_review"].get(key) == NO_SECTION]
    stages = Counter()
    consent_candidates = []
    candidate_options = []
    for key in group:
        row = requests[key]
        preferred = set(row["requested_crns"])
        permitted = [
            option for option in options[key]
            if row["any_section"]
            or (option["crn"] in preferred) == (row["prediction"] == "requested section")
        ]
        if not options[key]:
            stages["no_option_after_website_preflight"] += 1
        elif not permitted:
            stages["no_option_in_tree_category"] += 1
        elif not any(all(initial[k] > 0 for k in resources_for(o)) for o in permitted):
            stages["permitted_options_had_no_starting_place"] += 1
        else:
            assert not any(all(remaining[k] > 0 for k in resources_for(o)) for o in permitted)
            stages["compatible_resources_consumed_by_joint_plan"] += 1

        feasible = [
            option for option in options[key]
            if option not in permitted and all(remaining[k] > 0 for k in resources_for(option))
        ]
        if feasible:
            consent_candidates.append({**row, "any_section": True})
            candidate_options.extend(feasible)

    assert len(group) == sum(stages.values()) == 18
    probe = {
        "term": payload["term"],
        "requests": consent_candidates,
        "options": candidate_options,
        "resources": {
            key: {
                **resource, "remaining": remaining[key],
                **(
                    {"occupied": resource["occupied"] + used[key]} if "occupied" in resource else {}
                ),
            }
            for key, resource in payload["resources"].items()
        },
    }
    result = runner(probe)
    added = Counter(
        key
        for proposal in result["proposals"]
        for key in resources_for(by_key[proposal["request_id"], proposal["crn"]])
    )
    assert all(amount <= remaining[key] for key, amount in added.items())
    assert set(baseline["staff_review"]).isdisjoint(
        r["request_id"] for r in baseline["proposals"]
    )
    return {
        "unresolved_reason": NO_SECTION,
        "cases": len(group),
        "baseline_new_proposals_preserved": len(baseline["proposals"]),
        "first_blocking_stages": dict(stages),
        "possible_only_outside_tree_category_after_baseline": len(consent_candidates),
        "jointly_feasible_with_hypothetical_staff_and_student_permission": len(result["proposals"]),
        "remaining_cases": len(group) - len(result["proposals"]),
        "scope": (
            "Diagnostic on residual resources. Model predictions, actual permissions "
            "and registrations stayed unchanged."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepared-inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new aggregate output path")
    web = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(web))
    import django

    django.setup()
    from core.models import Term
    from workflow import demo_tree, pr70
    from workflow.management.commands.audit_pipeline_evidence import department_state

    term = Term.objects.get(code="202710")
    roster = demo_tree._roster(term)
    prepared = json.loads(args.prepared_inputs.read_bytes())
    artifact = json.loads(demo_tree.ARTIFACT.read_bytes())
    before = department_state(term, roster)
    expected = json.loads((web.parent / "final/results/fall/results.json").read_bytes())
    captured = {}
    run = subprocess.run

    def capture(*args, **kwargs):
        captured.update(json.loads(kwargs["input"]))
        response = run(*args, **kwargs)
        captured["baseline"] = json.loads(response.stdout)
        return response

    with patch.object(pr70.subprocess, "run", side_effect=capture):
        result = pr70.build(term, roster, artifact, prepared, existing_reviews={},
                            existing_recommendations={})
    baseline = captured.pop("baseline")
    summary = expected["summary"]["tree_allocator"]
    assert len(roster) == summary["requests"]
    assert len(baseline["proposals"]) == summary["new_seat_suggestions"]
    assert result["recommendations"] == result["tree_predictions"]

    def run_probe(payload):
        response = run([sys.executable, str(web / "workflow/pr70_runner.py")],
                       input=json.dumps(payload), text=True, capture_output=True,
                       timeout=180, check=True)
        return json.loads(response.stdout)

    report = audit(captured, baseline, run_probe)
    breakdown = count_preflight_blocks(term, roster, captured, baseline)
    assert sum(breakdown.values()) == report["first_blocking_stages"][
        "no_option_after_website_preflight"
    ]
    report["no_option_preflight_breakdown"] = breakdown
    assert department_state(term, roster) == before
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()

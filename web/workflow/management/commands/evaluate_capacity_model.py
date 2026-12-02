"""Compare an offline candidate using the website's current shared seat ledger."""

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Term
from workflow import demo_tree, pr70, services
from workflow.department_schedules import review_schedule
from workflow.physical_capacity import ledger


def fingerprint(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def room_fill_spread(term, facts, additional):
    members, capacities = defaultdict(set), {}
    rooms = dict(term.setup_rooms.filter(status="confirmed").values_list("room", "capacity"))
    sections = list(term.sections.select_related("headroom", "course"))
    for pk, fact in facts.items():
        for key in fact["pools"]:
            members[key].add(pk)
    for section in sections:
        source = services.snapshot(section)
        for resource in (source.resources or []) if source else []:
            capacity = resource.get("capacity") or rooms.get(resource["room"])
            if capacity:
                capacities[resource["key"]] = capacity
    courses = defaultdict(dict)
    for section in sections:
        keys = [key for key in facts[section.pk]["pools"] if key in capacities]
        if not keys or facts[section.pk]["starting_enrolled"] is None:
            continue
        limiting = min(keys, key=lambda key: (facts[section.pk]["pools"][key], capacities[key]))
        people = members[limiting]
        if any(facts[pk]["starting_enrolled"] is None for pk in people):
            continue
        occupied = sum(facts[pk]["starting_enrolled"] + additional[pk] for pk in people)
        courses[section.course.code][tuple(sorted(people))] = occupied / capacities[limiting]
    spreads = {course: (max(values.values()) - min(values.values())) * 100
               for course, values in courses.items() if len(values) > 1}
    return sum(spreads.values()) / len(spreads) if spreads else None


def evaluate(term, candidate_path, inputs_path, decisions_path, output):
    roster = demo_tree._roster(term)
    if not roster:
        raise CommandError("The website does not contain a verified comparison cohort")
    artifact = json.loads(candidate_path.read_bytes())
    paired = json.loads(inputs_path.read_bytes())
    baseline = json.loads(demo_tree.ARTIFACT.read_bytes())
    if (paired["artifact_sha256"] != fingerprint(candidate_path)
            or set(paired["requests"]) != set(roster)
            or artifact["input_columns"] != baseline["input_columns"]):
        raise CommandError("Candidate artifact, inputs and website cohort do not match")
    if output.exists():
        raise CommandError("Choose a new private output directory")
    with decisions_path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    recorded = {row["request_id"]: row for row in rows}
    if len(recorded) != len(rows) or set(roster) - set(recorded):
        raise CommandError("Department comparison rows are missing or duplicated")
    sections = {section.pk: section for section in term.sections.select_related("course")}
    facts = ledger(term, replay=True)
    output.mkdir(parents=True)
    results = {}
    for name, model, inputs in (
        ("baseline", json.loads(demo_tree.ARTIFACT.read_bytes()),
         json.loads(demo_tree.PREPARED_INPUTS.read_bytes())),
        ("shared_capacity", artifact, paired),
    ):
        results[name] = pr70.build(term, roster, model, inputs,
                                   existing_reviews={}, existing_recommendations={})
        (output / f"{name}_website_results.json").write_text(
            json.dumps(results[name], indent=2), encoding="utf-8")
    distributions = defaultdict(lambda: {"department": Counter(), "baseline": Counter(),
                                        "shared_capacity": Counter()})
    for reference, row in roster.items():
        decision = recorded[reference]
        if decision["outcome"].startswith("placed"):
            distributions[row.course.code]["department"][decision["placed_crn"]] += 1
    summary = {}
    for name, result in results.items():
        unresolved = confirmations = grants = exact = course_match = 0
        additional = Counter()
        for reference, row in roster.items():
            item = result["allocations"][str(row.pk)]
            section = sections.get(item.get("section_id"))
            if section:
                additional[section.pk] += 1
            elif "already appears in the uploaded timetable" in item.get("review", ""):
                current, *_ = review_schedule(row.student, term)
                choices = services.preferred_section_ids(row)
                section = next((s for s in current if s.pk in choices), None)
                confirmations += 1
            else:
                unresolved += 1
            decision = recorded[reference]
            given = decision["outcome"].startswith("placed")
            course_match += bool(section) == given
            if section:
                grants += 1
                distributions[row.course.code][name][section.crn] += 1
                exact += given and section.crn == decision["placed_crn"]
        pool_used = Counter()
        for pk, count in additional.items():
            if count > facts[pk]["starting_available"]:
                raise CommandError("An allocator suggestion exceeded its section's physical seats")
            for key in facts[pk]["pools"]:
                pool_used[key] += count
        for fact in facts.values():
            for key, limit in fact["pools"].items():
                if pool_used[key] > limit:
                    raise CommandError("An allocator suggestion exceeded a shared room limit")
        l1 = sum(sum(abs(data["department"][crn] - data[name][crn]) for crn in
                     set(data["department"]) | set(data[name])) for data in distributions.values())
        summary[name] = {
            "section_offers_or_existing_confirmations": grants,
            "new_seat_suggestions": sum(additional.values()),
            "existing_registration_confirmations": confirmations,
            "unresolved_staff_review": unresolved, "same_course_grant_outcome": course_match,
            "exact_department_crn_matches": exact, "section_distribution_count_l1": l1,
            "mean_course_projected_room_fill_spread_pp": room_fill_spread(term, facts, additional),
            "additional_physical_violations": 0,
        }
    base, new = summary["baseline"], summary["shared_capacity"]
    # Course access takes precedence; agreement only breaks otherwise equal results.
    priorities = ("section_offers_or_existing_confirmations",
                  "mean_course_projected_room_fill_spread_pp",
                  "unresolved_staff_review",
                  "exact_department_crn_matches")
    signs = (-1, 1, 1, -1)
    verified = all(base[key] is not None and new[key] is not None for key in priorities)
    better = verified and (
        tuple(new[key] * sign for key, sign in zip(priorities, signs, strict=True)) < tuple(
            base[key] * sign for key, sign in zip(priorities, signs, strict=True))
    )
    report = {
        "summary": summary,
        "candidate_eligible_for_review": better,
        "deployment_decision": "requires_review" if better else "retain_current_model",
        "policy": pr70.CAPACITY_POLICY,
        "comparison_priorities": list(priorities),
        "distributions": {course: {name: dict(counts) for name, counts in data.items()}
                          for course, data in sorted(distributions.items())},
        "notes": ["No department decisions, registrations, or saved model runs were changed.",
                  "Existing-registration confirmations use no additional seat.",
                  "Section-count L1 includes accepted-total differences; lower is closer.",
                  "Room-fill spread is the mean gap between a course's fullest and emptiest "
                  "limiting physical groups; lower is more even.",
                  "Archived schedules and simulated occupancy make this retrospective evidence."],
    }
    (output / "website_comparison.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


class Command(BaseCommand):
    help = "Read-only candidate comparison; never deploys or registers students."

    def add_arguments(self, parser):
        parser.add_argument("--term", required=True)
        parser.add_argument("--candidate", required=True, type=Path)
        parser.add_argument("--inputs", required=True, type=Path)
        parser.add_argument("--department-decisions", required=True, type=Path)
        parser.add_argument("--output", required=True, type=Path)

    @transaction.atomic
    def handle(self, *args, **options):
        try:
            term = Term.objects.get(code=options["term"])
            report = evaluate(term, options["candidate"], options["inputs"],
                              options["department_decisions"], options["output"])
            transaction.set_rollback(True)
        except (Term.DoesNotExist, OSError, KeyError, ValueError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps({
            "summary": report["summary"], "deployment_decision": report["deployment_decision"],
        }, indent=2))

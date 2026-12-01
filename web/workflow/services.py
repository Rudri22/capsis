"""One coordinated plan; no operation here registers a student or reserves a seat."""

import hashlib
import json
from collections import defaultdict

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from capsis_allocation import AllocationError, Candidate, Resource, allocate
from capsis_allocation.eligibility import major_restriction_reason
from core.models import Section, Student, Term

from .models import (
    Audit,
    CourseSeatBudget,
    Item,
    Offer,
    Plan,
    ReviewFacts,
    SeatHeadroom,
    Semester,
    Verification,
    VerificationEvent,
)


class WorkflowError(ValueError):
    pass


def meetings(section):
    if getattr(section, "no_fixed_time", False):
        return []
    extra = list(section.meetings.all())
    return extra or [section]


def overlaps(a, b):
    return any(
        set(x.days) & set(y.days)
        and None not in (x.start_minute, x.end_minute, y.start_minute, y.end_minute)
        and max(x.start_minute, y.start_minute) < min(x.end_minute, y.end_minute)
        for x in meetings(a)
        for y in meetings(b)
    )


def known_time(section):
    return all(
        x.days
        and x.start_minute is not None
        and x.end_minute is not None
        and x.start_minute < x.end_minute
        for x in meetings(section)
    )


def academic_issue(request, section, facts=None):
    """A recorded major restriction is mandatory; a student petition is not an override."""
    approved = bool(
        facts
        and facts.major_exception_approved
        and facts.eligibility_verified
        and facts.eligible is True
        and facts.evidence.strip()
    )
    restriction = getattr(section, "workflow_restriction", None)
    issue = major_restriction_reason(
        request.student.major,
        restriction.allowed_majors if restriction else [],
        approved_exception=approved,
    )
    if not issue and request.error_type == "major" and not approved:
        issue = "Resolve the reported major restriction with documented official approval."
    return issue


def section_limit(section):
    """Physical ceiling; section.capacity is the regular-registration limit."""
    if section.capacity is None or section.room_capacity is None:
        return None
    return section.room_capacity


def snapshot(section):
    return getattr(section, "headroom", None)


def reserve_budget(section):
    """New placements must fit the remaining physical reserve, including shared occupancy."""
    source = snapshot(section)
    if source:
        if source.resources == []:
            return 0
        if any(
            v is None
            for v in (
                source.public_capacity,
                source.room_capacity,
                source.enrolled,
                source.seats_left,
            )
        ):
            return None
        if source.resources is not None:
            if not source.resources or any(
                r["status"] in ("uncertain", "no room") or r["left"] is None
                for r in source.resources
            ):
                return 0
        if "?" in source.note or "check whether" in source.note.lower():
            return 0
        return max(
            0,
            min(
                source.seats_left,
                source.room_capacity - max(source.public_capacity, source.enrolled),
            ),
        )
    if SeatHeadroom.objects.filter(section__term_id=section.term_id).exists():
        return None
    if (
        section.capacity is None
        or section.room_capacity is None
        or section.capacity > section.room_capacity
    ):
        return None
    return max(0, section.room_capacity - max(section.capacity, section.enrolled_students.count()))


def shared_pool(section):
    source = snapshot(section)
    return (
        source.room
        if source and source.resources is None and "shared" in source.note.lower()
        else None
    )


def resource_pools(section):
    source = snapshot(section)
    if source and source.resources is not None:
        return {r["key"]: max(0, r["left"]) for r in source.resources if r["left"] is not None}
    room = shared_pool(section)
    return {"legacy:" + room: reserve_budget(section) or 0} if room else {}


def budget_policy(term):
    rules = list(CourseSeatBudget.objects.filter(term=term))
    groups = defaultdict(list)
    for rule in rules:
        groups[rule.pool_key or str(rule.course_id)].append(rule)
    families, owners, limits = {}, {}, {}
    for group in groups.values():
        ids = [r.course_id for r in group]
        for course_id in ids:
            families[course_id] = ids
            owners[course_id] = min(ids)
            limits[course_id] = min(r.seats for r in group)
    return families, owners, limits


def budget_family(term, course_id):
    return budget_policy(term)[0].get(course_id, [course_id])


def budget_owner(term, course_id):
    return budget_policy(term)[1].get(course_id, course_id)


def course_budget(term, course_id):
    return budget_policy(term)[2].get(course_id, 0)


def seat_balances(term):
    """Each new approved placement spends one reserve seat, never a regular-registration vacancy."""
    commitments = defaultdict(set)
    _, owners, course_limits = budget_policy(term)
    plan = latest_plan(term)
    if plan:
        for item in plan.items.filter(approval="approved", section__isnull=False).select_related(
            "request", "section"
        ):
            baseline = item.original.get("baseline_sections")
            already_enrolled = (
                item.section_id in baseline
                if baseline is not None
                else item.section.enrolled_students.filter(pk=item.request.student_id).exists()
            )
            if not already_enrolled:
                commitments[item.section_id].add(item.request.student_id)
    balances = {}
    has_source = SeatHeadroom.objects.filter(section__term=term).exists()
    sections = list(
        term.sections.select_related("workflow_restriction", "headroom").prefetch_related(
            "enrolled_students"
        )
    )
    for section in sections:
        enrolled = {student.pk for student in section.enrolled_students.all()}
        assigned = len(commitments[section.pk])
        source = snapshot(section)
        public = source.public_capacity if source else section.capacity
        physical = source.room_capacity if source else section.room_capacity
        baseline = source.enrolled if source else len(enrolled)
        if has_source and not source:
            public = physical = baseline = None
        verified = all(v is not None for v in (public, physical, baseline))
        total = max(0, physical - public) if verified else None
        baseline_used = max(0, baseline - public) if verified else 0
        used = baseline_used + assigned
        budget = reserve_budget(section)
        remaining = max(0, budget - assigned) if budget is not None else None
        restriction = getattr(section, "workflow_restriction", None)
        balances[section.pk] = {
            "enrolled": baseline,
            "public_capacity": public,
            "room_capacity": physical,
            "already_given": baseline_used if verified else None,
            "source": source,
            "approved": assigned,
            "reserve_total": total,
            "reserve_used": used if verified else None,
            "reserve_remaining": remaining,
            "available": 0 if restriction and restriction.no_additional_students else remaining,
        }
    course_used, shared_used = defaultdict(int), defaultdict(int)
    pool_limits = {}
    for section in sections:
        count = balances[section.pk]["approved"]
        course_used[owners.get(section.course_id, section.course_id)] += count
        for key, limit in resource_pools(section).items():
            shared_used[key] += count
            pool_limits[key] = min(pool_limits.get(key, limit), limit)
    for section in sections:
        balance = balances[section.pk]
        for key in resource_pools(section):
            if balance["reserve_remaining"] is not None:
                balance["reserve_remaining"] = min(
                    balance["reserve_remaining"], max(0, pool_limits[key] - shared_used[key])
                )
        source = snapshot(section)
        balance["physical_remaining"] = (
            max(0, source.seats_left - balance["approved"])
            if source and source.seats_left is not None
            else balance["reserve_remaining"]
        )
        for key in resource_pools(section):
            if balance["physical_remaining"] is not None:
                balance["physical_remaining"] = min(
                    balance["physical_remaining"], max(0, pool_limits[key] - shared_used[key])
                )
        if balance["available"] is not None:
            balance["available"] = min(
                balance["available"],
                balance["reserve_remaining"],
                max(
                    0,
                    course_limits.get(section.course_id, 0)
                    - course_used[owners.get(section.course_id, section.course_id)],
                ),
            )
    return balances


def source_digest(term):
    """Detect changed requests, constraints or enrollment before approval or sending offers."""
    data = {
        "allocation_policy": "shared-lexicographic-v2",
        "department_schedules": list(term.department_schedules.order_by("pk").values()),
        "custom_google_copies": list(
            term.google_intake.copies.order_by("pk").values("pk", "digest", "state", "request_id")
        )
        if hasattr(term, "google_intake")
        else [],
        "resis_observation": term.resis_snapshots.values_list("courses", flat=True).first(),
        "google_copies": list(
            term.google_form.copies.order_by("pk").values("pk", "digest", "state", "request_id")
        )
        if hasattr(term, "google_form")
        else [],
        "student_roster": list(term.student_roster.order_by("pk").values()),
        "course_budgets": list(CourseSeatBudget.objects.filter(term=term).order_by("pk").values()),
        "headroom": list(SeatHeadroom.objects.filter(section__term=term).order_by("pk").values()),
        "requests": list(term.requests.order_by("pk").values()),
        "sections": list(term.sections.order_by("pk").values()),
        "meetings": list(
            term.sections.order_by("pk", "meetings__pk").values_list(
                "pk", "meetings__days", "meetings__start_minute", "meetings__end_minute"
            )
        ),
        "restrictions": list(
            term.sections.order_by("pk").values_list(
                "pk",
                "workflow_restriction__no_additional_students",
                "workflow_restriction__reason",
                "workflow_restriction__allowed_majors",
            )
        ),
        "students": list(
            Student.objects.filter(requests__term=term)
            .order_by("pk")
            .values("pk", "major", "class_code", "class_level")
            .distinct()
        ),
        "enrollments": list(
            Section.objects.filter(term=term)
            .order_by("pk", "enrolled_students__pk")
            .values_list("pk", "enrolled_students__pk")
        ),
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def assignable_capacity(term, sections, balances, budget_left, *, remaining_pools=None):
    """Maximum additional seats across these sections, respecting every room meeting."""
    if not sections or not budget_left:
        return 0
    limits, used = {}, defaultdict(int)
    if remaining_pools is None:
        remaining_pools = {}
        for section in term.sections.select_related("headroom"):
            pools = resource_pools(section)
            remaining_pools[section.pk] = pools
            for key, limit in pools.items():
                limits[key] = min(limits.get(key, limit), limit)
                used[key] += balances[section.pk]["approved"]
    else:
        for pools in remaining_pools.values():
            limits.update(pools)
    resources = {("course", term.pk): Resource(budget_left)}
    for key, limit in limits.items():
        resources[("room", key)] = Resource(max(0, limit - used[key]))
    candidates = []
    for section in sections:
        for seat in range(min(budget_left, balances[section.pk]["available"] or 0)):
            consumption = {("course", term.pk): 1}
            consumption.update({("room", key): 1 for key in remaining_pools.get(section.pk, {})})
            candidates.append(Candidate((section.pk, seat), consumption))
    try:
        result = allocate(candidates, resources, time_limit=3, stable_order=False)
    except AllocationError:
        return 0
    return len(result.chosen) if result.optimal else 0


def latest_plan(term):
    return term.plans.filter(active=True).first()


def setup_locked(term):
    setup = getattr(term, "setup", None)
    return bool(
        setup
        and setup.onboarding_complete
        and term.audit_set.filter(action="semester_onboarding_completed").exists()
    )


def replay_review_available(term):
    return settings.DEBUG and term.audit_set.filter(action="historical_requests_replayed").exists()


def record(actor, term, action, item=None, **data):
    Audit.objects.create(actor=actor, term=term, item=item, action=action, data=data)


def generate(term, actor):
    if hasattr(term, "setup") and term.setup.intake_provider == "google_app":
        from .google_client import GoogleError
        from .google_intake import readiness, sync

        connection = getattr(term, "google_intake", None)
        if not connection or not connection.deployment_url:
            raise WorkflowError("Connect the Google-hosted student form first.")
        try:
            sync(connection)
        except GoogleError as exc:
            raise WorkflowError(str(exc)) from exc
        ready, detail = readiness(term)
        if not ready:
            raise WorkflowError(detail)
    if hasattr(term, "setup") and term.setup.intake_provider == "google":
        from .google_client import GoogleError
        from .google_forms import readiness, sync

        connection = getattr(term, "google_form", None)
        if not connection or not connection.form_id or not connection.account:
            raise WorkflowError(
                "Connect the Google form and copy its responses before finding a solution."
            )
        try:
            sync(connection)
        except GoogleError as exc:
            raise WorkflowError(str(exc)) from exc
        ready, detail = readiness(term)
        if not ready:
            raise WorkflowError(detail)
    return _generate_locked(term, actor)


@transaction.atomic
def _generate_locked(term, actor):
    from .department_schedules import resolved_for_term, student_sections
    from .history_models import HistoricalBatch
    from .intake_lifecycle import generation_blocker

    if HistoricalBatch.objects.filter(term=term, active=True).exists():
        raise WorkflowError(
            "This semester displays imported historical records, not a new placement plan."
        )
    term = Term.objects.select_for_update().get(pk=term.pk)
    latest_resis = term.resis_snapshots.first()
    if latest_resis and not latest_resis.applied:
        raise WorkflowError("Review the latest RESIS snapshot before generating another solution.")
    setup, _ = Semester.objects.get_or_create(term=term)
    if setup.forms_open:
        raise WorkflowError("Close the request forms before generating solutions.")
    if blocker := generation_blocker(term, setup):
        raise WorkflowError(blocker)
    if hasattr(term, "setup"):
        from .setup_data import setup_checks

        if not all(ready for ready, _, _ in setup_checks(term)):
            raise WorkflowError(
                "Complete the semester setup checklist before generating solutions."
            )
    schedule_cache = resolved_for_term(term)
    requires_schedules = (
        hasattr(term, "setup") and term.setup.form_schema.get("department_schedules")
    )
    requests = list(
        term.requests.select_related("student", "course", "requested_section").order_by(
            "submitted_at", "pk"
        )
    )
    if not requests:
        raise WorkflowError("Load requests before generating a plan.")
    missing_budgets = sorted(
        {
            r.course.code
            for r in requests
            if not CourseSeatBudget.objects.filter(term=term, course_id=r.course_id).exists()
        }
    )
    if missing_budgets:
        raise WorkflowError("Set course extra-seat budgets first: " + ", ".join(missing_budgets))
    from .section_data import section_issues

    digest = source_digest(term)
    sections = list(
        term.sections.select_related("workflow_restriction", "headroom").prefetch_related(
            "meetings", "enrolled_students"
        )
    )
    if not sections:
        raise WorkflowError("Complete the data checklist: load sections before finding a solution.")
    problems = []
    for section in sections:
        problems.extend(
            f"{section.course.code}, section {section.number}: {issue}"
            for issue in section_issues(section)
        )
    if problems:
        raise WorkflowError(
            "Complete the data checklist before finding a solution. " + " ".join(problems[:3])
        )
    families, owners, course_limits = budget_policy(term)
    room_limits = {}
    for section in sections:
        for key, limit in resource_pools(section).items():
            room_limits[key] = min(room_limits.get(key, limit), limit)
    by_course = defaultdict(list)
    offered_crns = {row["crn"] for row in latest_resis.courses} if latest_resis else None
    for section in sections:
        if offered_crns is None or section.crn in offered_crns:
            by_course[section.course_id].append(section)
    facts = {
        f.request_id: f
        for f in ReviewFacts.objects.filter(request__term=term).select_related("drop_section")
    }
    options = []
    schedule_issues = {}
    rejected_clashes = defaultdict(set)
    for request in requests:
        fact = facts.get(request.pk)
        if fact and fact.eligibility_verified and fact.eligible is False:
            continue
        if requires_schedules and request.student_id not in schedule_cache:
            schedule_issues[request.pk] = "A verified student timetable is required."
            continue
        current = [
            s
            for s in student_sections(request.student, term, schedule_cache)
            if s.course.code != request.course.code
        ]
        if any(not known_time(section) for section in current):
            schedule_issues[request.pk] = "A current enrollment has unverified meeting times."
            continue
        candidates = [
            s
            for cid in families.get(request.course_id, [request.course_id])
            for s in by_course[cid]
        ]
        for section in candidates:
            if academic_issue(request, section, fact):
                continue
            clashes = [s for s in current if overlaps(section, s)]
            drop = None
            if clashes:
                if (
                    not fact
                    or not fact.drop_section_id
                    or not fact.graduation_checked
                    or not fact.evidence
                    or any(s.pk != fact.drop_section_id for s in clashes)
                ):
                    rejected_clashes[request.pk].update(s.course.code for s in clashes)
                    continue
                drop = fact.drop_section
            # Unknown capacities cannot safely produce an offered seat.
            if reserve_budget(section) is None or not known_time(section):
                continue
            restriction = getattr(section, "workflow_restriction", None)
            if (
                restriction
                and restriction.no_additional_students
                and not any(
                    student.pk == request.student_id for student in section.enrolled_students.all()
                )
            ):
                continue
            options.append((request, section, drop))
    if options:
        resources = {}
        for section in sections:
            remaining = reserve_budget(section)
            source = snapshot(section)
            capacity = section_limit(section)
            resources[("section", section.pk)] = Resource(
                remaining or 0,
                balance_group=owners.get(section.course_id, section.course_id)
                if capacity and remaining is not None
                else None,
                capacity=capacity if capacity else None,
                occupied=source.enrolled
                if source and source.enrolled is not None
                else section.enrolled_students.count(),
            )
        for course, limit in course_limits.items():
            resources[("course", course)] = Resource(limit)
        for key in room_limits:
            resources[("room", key)] = Resource(room_limits[key])
        candidates = []
        students = defaultdict(list)
        conflicts = []
        for index, (request, section, drop) in enumerate(options):
            consumption = {}
            if not any(s.pk == request.student_id for s in section.enrolled_students.all()):
                owner = owners.get(section.course_id, section.course_id)
                consumption[("section", section.pk)] = 1
                consumption[("course", owner)] = 1
                consumption.update({("room", key): 1 for key in resource_pools(section)})
            priority = min(facts[request.pk].priority, 100) if request.pk in facts else 0
            candidates.append(
                Candidate(
                    request.pk,
                    consumption,
                    priority=priority,
                    value=(5 if section.pk == request.requested_section_id else 0)
                    - (2 if drop else 0),
                    major=request.student.major,
                    allowed_majors=tuple(
                        getattr(
                            getattr(section, "workflow_restriction", None), "allowed_majors", []
                        )
                    ),
                    major_exception_approved=bool(
                        facts.get(request.pk)
                        and facts[request.pk].major_exception_approved
                        and facts[request.pk].eligibility_verified
                        and facts[request.pk].eligible is True
                        and facts[request.pk].evidence.strip()
                    ),
                )
            )
            students[request.student_id].append(index)
        for entries in students.values():
            for offset, i in enumerate(entries):
                a, sa, da = options[i]
                for j in entries[offset + 1 :]:
                    b, sb, db = options[j]
                    if a.pk != b.pk and (
                        overlaps(sa, sb) or (da and da.pk == sb.pk) or (db and db.pk == sa.pk)
                    ):
                        conflicts.append((i, j))
        try:
            result = allocate(candidates, resources, conflicts=conflicts, time_limit=15)
        except AllocationError as exc:
            raise WorkflowError(str(exc)) from exc
        chosen = {options[i][0].pk: (options[i][1], options[i][2]) for i in result.chosen}
        solver_status = result.status
        solver_diagnostics = result.diagnostics
    else:
        chosen, solver_status = {}, "No feasible assignments from loaded data"
        solver_diagnostics = {"status": solver_status, "placements": 0}
    if source_digest(term) != digest:
        raise WorkflowError("Input data changed during generation. Generate the plan again.")
    previous = term.plans.first()
    Plan.objects.filter(term=term, active=True).update(active=False)
    Offer.objects.filter(item__plan__term=term, active=True).update(active=False)
    plan = Plan.objects.create(
        term=term,
        version=(previous.version + 1 if previous else 1),
        actor=actor,
        solver_status=solver_status,
        input_digest=digest,
    )
    for request in requests:
        section, drop = chosen.get(request.pk, (None, None))
        outcome = (
            Item.Outcome.CANNOT
            if not section
            else Item.Outcome.CONDITIONAL
            if drop
            else Item.Outcome.ACCEPTED
            if not request.requested_section_id or section.pk == request.requested_section_id
            else Item.Outcome.ALTERNATIVE
        )
        reason = (
            "No compatible seat in the coordinated plan using the loaded constraints."
            if not section
            else "Placement chosen jointly under shared seat and timetable limits."
        )
        fact = facts.get(request.pk)
        if not section and course_limits.get(request.course_id) == 0:
            reason = "The department set this course's extra-seat allowance to zero."
        if not section and rejected_clashes[request.pk]:
            conflicts = ", ".join(sorted(rejected_clashes[request.pk]))
            reason += f" Timetable conflicts ruled out sections because of {conflicts}."
        if request.pk in schedule_issues:
            reason = schedule_issues[request.pk]
        if not section and fact and fact.eligibility_verified and fact.eligible is False:
            reason = "Recorded eligibility review does not permit this placement. " + fact.evidence
        if drop:
            reason += f" Conditional on dropping {drop.course.code} section {drop.number}."
        original = {
            "allocation_engine": "shared-lexicographic-v2",
            "allocation_diagnostics": solver_diagnostics,
            "solver_status": solver_status,
            "recorded_priority": fact.priority if fact else 0,
            "baseline_sections": [
                s.pk for s in student_sections(request.student, term, schedule_cache)
            ],
            "outcome": outcome,
            "section": section.pk if section else None,
            "drop_section": drop.pk if drop else None,
            "reason": reason,
        }
        Item.objects.create(
            plan=plan,
            request=request,
            original=original,
            outcome=outcome,
            section=section,
            drop_section=drop,
            reason=reason,
        )
    revalidate(plan)
    record(actor, term, "generate_plan", version=plan.version, allocation=solver_diagnostics)
    return plan


def revalidate(plan):
    from .department_schedules import resolved_for_term, student_sections

    schedule_cache = resolved_for_term(plan.term)
    requires_schedules = (
        hasattr(plan.term, "setup") and plan.term.setup.form_schema.get("department_schedules")
    )
    plan.refresh_from_db()
    setup, _ = Semester.objects.get_or_create(term=plan.term)
    items = list(
        plan.items.select_related("request__student", "request__course", "section", "drop_section")
    )
    common = []
    latest_resis = plan.term.resis_snapshots.first()
    offered_crns = {row["crn"] for row in latest_resis.courses} if latest_resis else None
    if latest_resis and not latest_resis.applied:
        common.append("Review the latest RESIS snapshot before approving placements.")
    if not plan.active:
        common.append("This plan has been superseded.")
    if plan.input_digest != source_digest(plan.term):
        common.append("Source requests, timetable or enrollment changed. Regenerate the plan.")
    if setup.forms_open:
        common.append("Request forms are open.")
    from .section_data import section_issues

    for section in plan.term.sections.select_related(
        "course", "workflow_restriction"
    ).prefetch_related("meetings", "enrolled_students"):
        for issue in section_issues(section):
            common.append(f"{section.course.code}, section {section.number}: {issue}")
    errors = {item.pk: list(common) for item in items}
    seats = defaultdict(list)
    students = defaultdict(list)
    facts = {f.request_id: f for f in ReviewFacts.objects.filter(request__term=plan.term)}
    for item in items:
        if item.approval == Item.Approval.REJECTED:
            continue
        fact = facts.get(item.request_id)
        if not fact or not fact.eligibility_verified or fact.eligible is None or not fact.evidence:
            errors[item.pk].append("Record eligibility and priority evidence for this request.")
        if item.outcome == Item.Outcome.CANNOT:
            if item.section_id:
                errors[item.pk].append("Cannot Accommodate must not grant a section.")
            continue
        section = item.section
        if section:
            issue = academic_issue(item.request, section, fact)
            if issue:
                errors[item.pk].append(issue)
        if section and offered_crns is not None and section.crn not in offered_crns:
            errors[item.pk].append("This section is not in the latest RESIS catalog.")
        if fact and fact.eligible is False:
            errors[item.pk].append("Eligibility evidence does not permit this placement.")
        if (
            not section
            or section.term_id != plan.term_id
            or section.course_id not in budget_family(plan.term, item.request.course_id)
        ):
            errors[item.pk].append("Choose a section of the requested course in this term.")
            continue
        restriction = getattr(section, "workflow_restriction", None)
        if (
            restriction
            and restriction.no_additional_students
            and not section.enrolled_students.filter(pk=item.request.student_id).exists()
        ):
            errors[item.pk].append("This section is closed to additional students.")
        if not known_time(section):
            errors[item.pk].append("Meeting times are unverified.")
        if (
            item.outcome == Item.Outcome.ACCEPTED
            and item.request.requested_section_id
            and section.pk != item.request.requested_section_id
        ):
            errors[item.pk].append("An alternative section must use the Alternative outcome.")
        if item.outcome == Item.Outcome.CONDITIONAL:
            if not item.drop_section_id or not fact or not fact.graduation_checked:
                errors[item.pk].append("Record the conditional change and graduation review.")
        elif item.drop_section_id:
            errors[item.pk].append("Dropping a course requires a Conditional outcome.")
        if (
            item.drop_section_id
            and not item.request.student.current_sections.filter(
                pk=item.drop_section_id, term_id=plan.term_id
            ).exists()
        ):
            errors[item.pk].append("The proposed drop is not in this student's current term.")
        if requires_schedules and item.request.student_id not in schedule_cache:
            errors[item.pk].append("A verified student timetable is required.")
        current = [
            s
            for s in student_sections(item.request.student, plan.term, schedule_cache)
            if s.course.code != item.request.course.code
        ]
        for existing in current:
            if not known_time(existing):
                errors[item.pk].append("A current enrollment has unverified meeting times.")
            if existing.pk != item.drop_section_id and overlaps(section, existing):
                errors[item.pk].append(f"Clashes with {existing.course.code}.")
        if not section.enrolled_students.filter(pk=item.request.student_id).exists():
            seats[section.pk].append(item)
        students[item.request.student_id].append(item)
    course_seats, room_seats = defaultdict(list), defaultdict(list)
    for assignments in seats.values():
        section = assignments[0].section
        course_seats[budget_owner(plan.term, section.course_id)].extend(assignments)
        for key in resource_pools(section):
            room_seats[key].extend(assignments)
        budget = reserve_budget(section)
        if budget is None:
            message = "Registration limit or room capacity needs verification."
        elif len(assignments) > budget:
            message = "The coordinated plan exceeds the department reserve for this section."
        else:
            continue
        for item in assignments:
            errors[item.pk].append(message)
    for course_id, assignments in course_seats.items():
        if len(assignments) > course_budget(plan.term, course_id):
            for item in assignments:
                errors[item.pk].append("The plan exceeds this course's extra-seat budget.")
    for room, assignments in room_seats.items():
        limits = [
            resource_pools(s)[room] for s in plan.term.sections.all() if room in resource_pools(s)
        ]
        if len(assignments) > min(limits):
            for item in assignments:
                errors[item.pk].append("The plan exceeds shared room headroom.")
    for assignments in students.values():
        for index, a in enumerate(assignments):
            for b in assignments[index + 1 :]:
                if (
                    overlaps(a.section, b.section)
                    or a.drop_section_id == b.section_id
                    or b.drop_section_id == a.section_id
                ):
                    for item in (a, b):
                        errors[item.pk].append("Conflicts with another request for this student.")
    for item in items:
        item.validation_errors = list(dict.fromkeys(errors[item.pk]))
        item.save(update_fields=["validation_errors"])
    plan.warnings = list(dict.fromkeys(common))
    plan.save(update_fields=["warnings"])
    return errors


@transaction.atomic
def revise(
    item,
    actor,
    section,
    drop,
    outcome,
    reason,
    priority,
    eligible,
    graduation,
    eligibility_result=None,
    major_exception_approved=False,
):
    Term.objects.select_for_update().get(pk=item.plan.term_id)
    item.refresh_from_db()
    if not item.plan.active:
        raise WorkflowError("This plan has been superseded.")
    if not reason.strip():
        raise WorkflowError("Explain the change and the supporting eligibility/priority evidence.")
    if major_exception_approved and (not eligible or eligibility_result is not True):
        raise WorkflowError(
            "A major exception requires verified eligibility and approval evidence."
        )
    previous = {
        "outcome": item.outcome,
        "section": item.section_id,
        "drop": item.drop_section_id,
        "reason": item.reason,
        "revision": item.revision,
    }
    ReviewFacts.objects.update_or_create(
        request=item.request,
        defaults={
            "priority": priority,
            "eligibility_verified": eligible,
            "eligible": eligibility_result,
            "graduation_checked": graduation,
            "major_exception_approved": major_exception_approved,
            "drop_section": drop,
            "evidence": reason,
        },
    )
    # A coordinated-plan edit can affect peers: reopen review and invalidate every old offer.
    for peer in item.plan.items.all():
        peer.revision += 1
        peer.approval = Item.Approval.PENDING
        peer.reviewed_at = None
        peer.reviewed_by = None
        peer.save(update_fields=["revision", "approval", "reviewed_at", "reviewed_by"])
        if Verification.objects.filter(item=peer).exists():
            verification_change(
                peer,
                "needs_review",
                {"reason": "Coordinated plan revised", "revision": peer.revision},
            )
    Offer.objects.filter(item__plan=item.plan, active=True).update(active=False)
    item.refresh_from_db()
    item.section, item.drop_section, item.outcome, item.reason = section, drop, outcome, reason
    item.save(update_fields=["section", "drop_section", "outcome", "reason"])
    record(
        actor,
        item.plan.term,
        "revise_plan",
        item,
        before=previous,
        priority=priority,
        eligibility_verified=eligible,
        eligible=eligibility_result,
        graduation_checked=graduation,
        major_exception_approved=major_exception_approved,
        outcome=outcome,
        section=section.pk if section else None,
        drop=drop.pk if drop else None,
        reason=reason,
    )
    return revalidate(item.plan)


@transaction.atomic
def approve(plan, actor, item_ids=None):
    Term.objects.select_for_update().get(pk=plan.term_id)
    errors = revalidate(plan)
    # Every part of the shared plan must be valid, even for individual approval.
    active = plan.items.exclude(approval=Item.Approval.REJECTED)
    if any(errors[item.pk] for item in active):
        raise WorkflowError("Resolve the plan's validation issues before approval.")
    selected = active.filter(pk__in=item_ids) if item_ids is not None else active
    for item in selected.filter(approval=Item.Approval.PENDING):
        item.approval, item.reviewed_by, item.reviewed_at = (
            Item.Approval.APPROVED,
            actor,
            timezone.now(),
        )
        item.save(update_fields=["approval", "reviewed_by", "reviewed_at"])
        record(actor, plan.term, "approve", item, revision=item.revision)


@transaction.atomic
def reject(item, actor, reason):
    Term.objects.select_for_update().get(pk=item.plan.term_id)
    item.refresh_from_db()
    if not item.plan.active or not reason.strip():
        raise WorkflowError("Use the current plan and give a rejection reason.")
    item.approval, item.reviewed_by, item.reviewed_at = (
        Item.Approval.REJECTED,
        actor,
        timezone.now(),
    )
    item.save(update_fields=["approval", "reviewed_by", "reviewed_at"])
    item.offers.filter(active=True).update(active=False)
    record(actor, item.plan.term, "reject", item, reason=reason)
    revalidate(item.plan)


def verification_change(item, status, evidence, batch=None):
    current, _ = Verification.objects.get_or_create(item=item)
    previous = current.status
    if previous == "resolved" and status not in ("resolved", "unverified"):
        status = "needs_review"
        evidence["contradicts_resolution"] = True
    if status != "unverified" or previous == "unverified":
        current.status, current.evidence = status, evidence
        current.save()
    VerificationEvent.objects.create(
        item=item, batch=batch, previous=previous, current=current.status, evidence=evidence
    )
    return previous != current.status

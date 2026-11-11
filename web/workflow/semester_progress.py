"""Department-facing order; readiness is derived from saved data, not a Next click."""

from django.urls import reverse


def progress(term, setup, semester, checks, connection, selected=None):
    latest = term.resis_snapshots.first()
    catalog_ready = bool(latest and latest.applied and term.sections.exists())
    external = setup.intake_provider in {"google", "google_app"}
    connected = (
        bool(
            connection
            and (
                connection.deployment_url
                if setup.intake_provider == "google_app"
                else connection.form_id
            )
        )
        if external
        else True
    )
    form_ready = bool(setup.request_types and connected)
    if external and form_ready:
        if setup.intake_provider == "google_app":
            from .google_intake import definition

            current_version = definition(term)["version"]
        else:
            from .google_client import digest
            from .google_forms import definition

            current_version = digest(definition(term))
        form_ready = connection.definition_digest == current_version
    collected = not semester.forms_open and bool(
        connection.closed_at
        if external and connection
        else setup.published
        if not external
        else False
    )
    synced = bool(connection and connection.last_sync_at and not connection.last_sync_error)
    if external:
        collected = collected and synced
    review = [{"ready": ready, "title": title, "detail": detail} for ready, title, detail in checks]
    review[:0] = [
        {
            "ready": catalog_ready,
            "title": "Semester catalog synced",
            "detail": "Use this semester's RESIS catalog.",
        },
        {
            "ready": form_ready,
            "title": "Student form up to date",
            "detail": "Send saved questions and current course choices to the student form.",
        },
    ]
    review.append(
        {
            "ready": not semester.forms_open,
            "title": "Request form closed",
            "detail": "Close collection before finding a solution.",
        }
    )
    if external:
        if setup.intake_provider == "google_app":
            from .google_intake import readiness
        else:
            from .google_forms import readiness
        ready, detail = readiness(term)
        review.append({"ready": ready, "title": "Student response copies", "detail": detail})
    ready = (
        catalog_ready
        and form_ready
        and collected
        and term.requests.exists()
        and all(c["ready"] for c in review)
    )
    definitions = [
        (
            "catalog",
            "Sync semester courses",
            catalog_ready,
            f"{len(latest.courses)} RESIS sections synced"
            if catalog_ready
            else "Start with the RESIS extension",
        ),
        (
            "form",
            "Prepare the student form",
            form_ready,
            "Form connected" if form_ready else "Edit questions, preview and connect the form",
        ),
        (
            "collect",
            "Collect student requests",
            collected,
            "Collection closed and responses synced"
            if collected
            else "Collecting requests"
            if semester.forms_open
            else "Open, share, then close the form",
        ),
        (
            "schedules",
            "Match student schedules",
            bool(checks[3][0]),
            checks[3][2] if checks[3][0] else "After requests close: upload the department Excel",
        ),
        (
            "capacity",
            "Set rooms and seat budgets",
            bool(checks[0][0] and checks[1][0]),
            "Limits and budgets checked"
            if checks[0][0] and checks[1][0]
            else "Confirm room limits and the extra seats allowed for each course",
        ),
        (
            "review",
            "Review inputs and find a solution",
            bool(term.plans.exists()),
            "Solution available for review"
            if term.plans.exists()
            else "Inputs ready"
            if ready
            else "Complete the required checks",
        ),
    ]
    steps = [
        dict(key=key, title=title, complete=done, detail=detail, number=i)
        for i, (key, title, done, detail) in enumerate(definitions, 1)
    ]
    current = next((s["key"] for s in steps if not s["complete"]), "review")
    active = next(
        (s for s in steps if s["key"] == selected), next(s for s in steps if s["key"] == current)
    )
    index = steps.index(active)
    return {
        "steps": steps,
        "step": active,
        "previous_step": steps[index - 1] if index else None,
        "next_step": steps[index + 1] if index < len(steps) - 1 else None,
        "completed_steps": sum(s["complete"] for s in steps),
        "input_checks": review,
        "inputs_ready": ready,
        "catalog_snapshot": latest,
        "form_controls_url": reverse(
            "workflow:google_intake"
            if setup.intake_provider == "google_app"
            else "workflow:google_form",
            args=[term.pk],
        )
        if external
        else "",
    }

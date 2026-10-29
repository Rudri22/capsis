"""Request review screen logic (SCRUM-24): options, weekly preview and staff decisions.

Kept apart from the views so the rules (what each action may do, when a clash blocks it, what
the audit log records) can be read and tested without HTTP.
"""

from dataclasses import dataclass, field

from django.db import transaction

from core.models import Decision, Request, Section, Suggestion
from engine.feasibility import other_current_sections
from engine.scoring import get_scorer

OPEN_STATUSES = (Request.Status.PENDING, Request.Status.SUGGESTED)
DAYS = [("M", "Mon"), ("T", "Tue"), ("W", "Wed"), ("R", "Thu"), ("F", "Fri"), ("S", "Sat")]
DEFAULT_HOURS = (8, 17)  # grid shown when nothing has a scheduled time
REASON_MAX = 1000


class DecisionError(Exception):
    """A decision the rules do not allow; the message is shown to staff as is."""


# --- options --------------------------------------------------------------------------------


@dataclass
class Option:
    """One section of the requested course, with its ranking (if scored) and clash minutes."""

    section: Section
    suggestion: Suggestion | None
    clash_minutes: int
    clashes_with: list[Section] = field(default_factory=list)

    @property
    def rank(self):
        return self.suggestion.rank if self.suggestion else None

    @property
    def clashes(self):
        return self.clash_minutes > 0


def options_for(request: Request) -> list[Option]:
    """All sections of the requested course: ranked suggestions first, then the rest by number."""
    current = other_current_sections(request)
    suggestions = {
        s.section_id: s
        for s in Suggestion.objects.filter(request=request, model_version=get_scorer().version)
    }
    options = []
    for section in request.candidate_sections().order_by("number", "crn"):
        clashing = [other for other in current if section.overlaps(other)]
        options.append(
            Option(
                section=section,
                suggestion=suggestions.get(section.pk),
                clash_minutes=sum(section.overlaps(other) for other in clashing),
                clashes_with=clashing,
            )
        )
    return sorted(options, key=lambda o: (o.rank is None, o.rank or 0))


def top_option(options: list[Option]) -> Option | None:
    return options[0] if options and options[0].suggestion else None


def default_option(request: Request, options: list[Option]) -> Option | None:
    """Preselect the top suggestion, else the student's requested section, else the first one."""
    if not options:
        return None
    if top := top_option(options):
        return top
    for option in options:
        if option.section.pk == request.requested_section_id:
            return option
    return options[0]


# --- weekly preview -------------------------------------------------------------------------


@dataclass
class Block:
    label: str
    time: str
    kind: str  # "current", "leaving" or "proposed"
    clash: bool
    top: float  # percentages of the grid height
    height: float
    half: str = ""  # "" full width, "left" or "right" when a clash shares the slot


def _fmt(minute):
    return f"{minute // 60}:{minute % 60:02d}"


def _overlap_on_day(a: Section, b: Section) -> bool:
    return a.start_minute < b.end_minute and b.start_minute < a.end_minute


def week_preview(request: Request, proposed: Section | None) -> dict:
    """Blocks for a Mon-Sat grid: current sections, the proposed one, and same-day clashes."""
    current = other_current_sections(request)
    leaving = [
        s
        for s in request.student.current_sections.filter(
            term_id=request.term_id, course_id=request.course_id
        )
        if proposed is None or s.pk != proposed.pk
    ]
    entries = [(s, "current") for s in current] + [(s, "leaving") for s in leaving]
    if proposed is not None:
        entries.append((proposed, "proposed"))

    timed = [
        (s, kind)
        for s, kind in entries
        if s.start_minute is not None and s.end_minute is not None and s.days
    ]
    untimed = [(s, kind) for s, kind in entries if (s, kind) not in timed]
    if timed:
        start = min(s.start_minute for s, _ in timed) // 60 * 60
        end = -(-max(s.end_minute for s, _ in timed) // 60) * 60
    else:
        start, end = DEFAULT_HOURS[0] * 60, DEFAULT_HOURS[1] * 60
    span = max(end - start, 60)

    days = [(code, name) for code, name in DAYS if code != "S"]
    if any("S" in s.days for s, _ in timed):
        days.append(DAYS[-1])

    columns = []
    for code, name in days:
        on_day = [(s, kind) for s, kind in timed if code in s.days]
        prop = [s for s, kind in on_day if kind == "proposed"]
        blocks = []
        for s, kind in on_day:
            if kind == "proposed":
                clash = any(
                    _overlap_on_day(s, o) for o, k in on_day if k == "current"
                )
            elif kind == "current":
                clash = any(_overlap_on_day(s, p) for p in prop)
            else:
                clash = False
            blocks.append(
                Block(
                    label=f"{s.course.code} · sec {s.number}",
                    time=f"{_fmt(s.start_minute)}–{_fmt(s.end_minute)}",
                    kind=kind,
                    clash=clash,
                    top=round((s.start_minute - start) / span * 100, 3),
                    height=round((s.end_minute - s.start_minute) / span * 100, 3),
                    half=("right" if kind == "proposed" else "left") if clash else "",
                )
            )
        columns.append({"code": code, "name": name, "blocks": blocks})

    hours = [
        {"label": f"{m // 60}:00", "top": round((m - start) / span * 100, 3)}
        for m in range(start, end + 1, 60)
    ]
    clashing = [s for s in current if proposed is not None and proposed.overlaps(s)]
    return {
        "columns": columns,
        "hours": hours,
        "untimed": untimed,
        "current": current,
        "leaving": leaving,
        "proposed": proposed,
        "clashing": clashing,
        "clash_minutes": sum(proposed.overlaps(s) for s in clashing) if proposed else 0,
        "height_rem": max(span / 60 * 3.75, 15),
    }


# --- decisions ------------------------------------------------------------------------------

ACTION_STATUS = {
    Decision.Action.APPROVE: Request.Status.APPROVED,
    Decision.Action.REVISE: Request.Status.REVISED,
    Decision.Action.REJECT: Request.Status.REJECTED,
}


def decide(request_id: int, actor, action: str, section_id, reason: str) -> Decision:
    """Apply one staff decision atomically and write it to the audit log.

    approve  grants the top-ranked suggestion
    revise   grants another section of the requested course (staff override)
    reject   grants nothing; a reason is required
    Approve and revise are refused if the section clashes with the student's other sections.
    Only pending or suggested requests can be decided, so a decision is never silently replaced.
    """
    if action not in ACTION_STATUS:
        raise DecisionError("Choose approve, revise or reject.")
    reason = (reason or "").strip()
    if len(reason) > REASON_MAX:
        raise DecisionError(f"Keep the reason under {REASON_MAX} characters.")

    with transaction.atomic():
        # Lock the row so two staff deciding at once cannot both succeed.
        req = (
            Request.objects.select_for_update()
            .select_related("student", "course", "term")
            .get(pk=request_id)
        )
        if req.status not in OPEN_STATUSES:
            raise DecisionError(
                f"This request was already decided ({req.get_status_display()}). "
                "Reload the page to see the latest decision."
            )

        section = None
        if action == Decision.Action.REJECT:
            if not reason:
                raise DecisionError("Give a reason to reject the request.")
        else:
            options = options_for(req)
            chosen = next((o for o in options if str(o.section.pk) == str(section_id)), None)
            if chosen is None:
                raise DecisionError("Choose one of the sections listed for this course.")
            top = top_option(options)
            if action == Decision.Action.APPROVE:
                if top is None:
                    raise DecisionError(
                        "There is no suggestion to approve. Pick a section and use Revise."
                    )
                if chosen.section.pk != top.section.pk:
                    raise DecisionError(
                        "Approve grants the top suggestion. To grant another section, use Revise."
                    )
            elif top is not None and chosen.section.pk == top.section.pk:
                raise DecisionError(
                    "That is the top suggestion. Use Approve, or pick a different section."
                )
            if chosen.clashes:
                names = ", ".join(f"{s.course.code} sec {s.number}" for s in chosen.clashes_with)
                raise DecisionError(
                    f"Section {chosen.section.number} clashes with {names} "
                    f"({chosen.clash_minutes} minutes per week). Pick a section without a clash."
                )
            section = chosen.section

        previous = req.status
        req.status = ACTION_STATUS[action]
        req.granted_section = section
        req.save(update_fields=["status", "granted_section"])
        return Decision.objects.create(
            request=req,
            actor=actor,
            action=action,
            section=section,
            previous_status=previous,
            new_status=req.status,
            reason=reason,
        )

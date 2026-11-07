"""Semester-scoped student choices from the most recent RESIS observation."""

from core.models import Section


def sections_for_form(term):
    if term is None:
        return Section.objects.none()
    sections = term.sections.select_related("course").prefetch_related("meetings")
    latest = term.resis_snapshots.first()
    if latest:
        sections = sections.filter(crn__in=[row["crn"] for row in latest.courses])
    return sections.order_by("course__code", "number", "crn")


def section_label(section):
    meetings = list(section.meetings.all())
    times = []
    for meeting in meetings:
        start, end = meeting.start_minute, meeting.end_minute
        if start is not None and end is not None:
            times.append(
                f"{meeting.days} {start // 60:02d}:{start % 60:02d}–"
                f"{end // 60:02d}:{end % 60:02d}"
            )
    if not times:
        times = [section.time_label]
    return (
        f"{section.course.code} · Section {section.number} · CRN {section.crn} · {'; '.join(times)}"
    )


def section_options(term):
    return [{"id": s.pk, "course": s.course_id} for s in sections_for_form(term)]

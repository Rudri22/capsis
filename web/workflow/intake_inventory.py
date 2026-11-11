"""Semester-scoped student choices from the most recent RESIS observation."""

from core.models import Section


def sections_for_form(term):
    if term is None:
        return Section.objects.none()
    sections = (
        term.sections.filter(course__code__startswith="EECE ")
        .select_related("course")
        .prefetch_related("meetings")
    )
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
    options = []
    for section in sections_for_form(term):
        meetings = [
            {"days": m.days, "start": m.start_minute, "end": m.end_minute}
            for m in section.meetings.all()
        ]
        if not meetings:
            meetings = [
                {
                    "days": section.days,
                    "start": section.start_minute,
                    "end": section.end_minute,
                }
            ]
        options.append(
            {
                "id": section.pk,
                "course": section.course_id,
                "code": section.course.code,
                "title": section.course.title,
                "number": section.number,
                "crn": section.crn,
                "room": section.room,
                "label": section_label(section),
                "meetings": meetings,
            }
        )
    latest = term.resis_snapshots.first() if term else None
    if latest and latest.applied:
        for row in latest.courses:
            if row["course"].startswith("EECE "):
                continue
            times = (
                "; ".join(
                    f'{m["days"]} {m["start"] // 60:02d}:{m["start"] % 60:02d}–'
                    f'{m["end"] // 60:02d}:{m["end"] % 60:02d}'
                    for m in row["meetings"]
                )
                or "TBA"
            )
            options.append(
                {
                    "id": f'resis:{row["crn"]}',
                    "course": None,
                    "code": row["course"],
                    "title": row["title"],
                    "number": row["number"],
                    "crn": row["crn"],
                    "room": row["meetings"][0]["room"] if row["meetings"] else "",
                    "label": (
                        f'{row["course"]} · Section {row["number"]} · '
                        f'CRN {row["crn"]} · {times}'
                    ),
                    "meetings": [
                        {"days": m["days"], "start": m["start"], "end": m["end"]}
                        for m in row["meetings"]
                    ],
                }
            )
    return options

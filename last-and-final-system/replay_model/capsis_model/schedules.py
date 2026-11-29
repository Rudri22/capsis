"""Students' schedules at request time, as inputs for the models.

The copies come from the pipeline (python -m capsis_data.request_time): final schedules without
the sections granted by override decisions. The department supplied this reconstruction rule
on 2 November 2026. It is an explicit historical assumption, not a verified complete snapshot:
later additions, drops and moves cannot be reconstructed. Counts and observed clashes are
conditional proxies. The export covers requesting students only, never full section occupancy.

Gradient boosting with graph features gets two columns (they count as graph features, so plain
gradient boosting does not get them).
Students without a schedule are unknown (NaN), not empty.

The same copies also replace clash_minutes (request_time_clashes). The pipeline's clash_minutes in
options.csv compares each section with the student's final schedule minus the requested course,
so it still contains sections staff granted for the student's other requests. With --schedules,
clashes are recomputed from the copied meetings before any feature is derived from them, so the
clash-free counts, the optimizer's no-clash rule and the metrics all use the request-time schedule.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

PROVENANCE = "partial_reconstruction_from_final"  # tag written by capsis_data.request_time
SCHEDULE_FEATURES = ["section_registered_requesters", "student_registered_sections"]


def validate_copy_provenance(frame, kind="schedule"):
    accepted = {PROVENANCE, "organized_fall_grants_removed"}
    if "schedule_provenance" not in frame or not frame.schedule_provenance.isin(accepted).all():
        raise ValueError(f"expected the request-time {kind} copies from capsis_data.request_time")


def load_schedules(path: str | Path) -> pd.DataFrame:
    """The copied schedules (term_code, student, crn); refuses any other schedule table."""
    s = pd.read_csv(
        Path(path) / "schedules_without_granted_sections.csv", dtype=str, keep_default_na=False
    )
    validate_copy_provenance(s)
    cols = ["term_code", "student", "crn", "schedule_provenance"] + (
        ["course"] if "course" in s else []
    )
    return s[cols].drop_duplicates()


def _true(value):
    return (isinstance(value, (bool, np.bool_)) and bool(value)) or (
        isinstance(value, str) and value.strip().lower() == "true"
    )


def load_known_students(path: str | Path, requests=None) -> set[tuple[str, str, str]] | None:
    """Only explicitly verified, complete empty snapshots dated before the requests.

    Final rows minus grants can become empty without establishing a truly empty
    request-time schedule. Never propagate one request's verification to other
    requests by the same student/term.
    """
    p = Path(path) / "request_schedule_coverage.csv"
    if not p.exists():
        return None
    c = pd.read_csv(p, dtype=str, keep_default_na=False)
    required = {
        "request_time_verified",
        "schedule_complete",
        "as_of",
        "request_submitted_at",
        "retained_candidate_rows",
        "term_code",
        "student",
        "request_id",
    }
    if not required <= set(c):
        return set()
    if not c.request_id.is_unique:
        raise ValueError("Duplicate request IDs in schedule coverage")
    if requests is not None:
        active = requests.set_index("request_id")
        if not active.index.is_unique:
            raise ValueError("Active request IDs must be unique")
        c = c[c.request_id.isin(active.index)].copy()
        for column in ("term_code", "student"):
            if c[column].ne(c.request_id.map(active[column].astype(str))).any():
                raise ValueError("Coverage identity disagrees with its active request")
    asof = pd.to_datetime(c.as_of, errors="coerce", utc=True, format="mixed")
    submitted = pd.to_datetime(c.request_submitted_at, errors="coerce", utc=True, format="mixed")
    if requests is not None:
        actual = active.get("start_time", pd.Series("", index=active.index))
        actual = pd.to_datetime(c.request_id.map(actual), errors="coerce", utc=True, format="mixed")
        submitted = submitted.where(submitted.eq(actual))
    c["known_empty"] = (
        c.request_time_verified.map(_true)
        & c.schedule_complete.map(_true)
        & pd.to_numeric(c.retained_candidate_rows, errors="coerce").eq(0)
        & asof.notna()
        & submitted.notna()
        & asof.le(submitted)
    )
    return set(
        c.loc[c.known_empty, ["request_id", "term_code", "student"]].itertuples(
            index=False, name=None
        )
    )


def load_schedule_meetings(path: str | Path) -> pd.DataFrame:
    """Meeting times of the copied schedules (term_code, student, crn, course, days, start_minute,
    end_minute); refuses any other meeting table, such as the final enrollment_meetings.csv."""
    m = pd.read_csv(
        Path(path) / "meetings_without_granted_sections.csv", dtype=str, keep_default_na=False
    )
    validate_copy_provenance(m, "meeting")
    cols = ["term_code", "student", "crn", "course", "days", "start_minute", "end_minute"]
    m = m[cols + [c for c in ("meeting_mode", "meeting_mode_verified") if c in m]].copy()
    for c in ("start_minute", "end_minute"):
        m[c] = pd.to_numeric(m[c], errors="coerce")
    return m.drop_duplicates()


def load_section_meetings(
    clean_dir: str | Path, resis_dir: str | Path | None = None
) -> pd.DataFrame:
    """Published meeting times of every section (clean meetings.csv)."""
    m = pd.read_csv(Path(clean_dir) / "meetings.csv", dtype={"crn": str, "days": str})
    m["term_code"] = m["term_code"].astype(str)
    cols = ["term_code", "crn", "days", "start_minute", "end_minute"]
    m = m[cols + [c for c in ("meeting_mode", "meeting_mode_verified") if c in m]]
    resis = (
        pd.read_csv(Path(resis_dir) / "meetings.csv", dtype=str, keep_default_na=False)
        if resis_dir
        else None
    )
    return merge_section_meetings(m, resis)


def clock_minutes(value):
    match = re.fullmatch(r"(\d{1,2}):(\d{2})(?::00)?", str(value))
    if not match:
        return np.nan
    hour, minute = map(int, match.groups())
    return 60 * hour + minute if hour < 24 and minute < 60 else np.nan


def merge_section_meetings(clean, resis=None):
    """Retain every observed mandatory meeting; expose incompatible exports.

    A fuller source can add meetings. Incompatible timing sets cannot be silently
    resolved by picking one source or treating both alternatives as mandatory.
    """
    clean = clean.copy()
    clean["meeting_source"] = "clean"
    frames = [clean]
    if resis is not None:
        resis = resis.copy()
        resis["start_minute"] = resis.start_24.map(clock_minutes)
        resis["end_minute"] = resis.end_24.map(clock_minutes)
        resis["meeting_source"] = "resis"
        frames.append(resis)
    for frame in frames:
        for c in ("term_code", "crn"):
            frame[c] = frame[c].astype(str).str.replace(r"\.0$", "", regex=True)
    result = pd.concat(frames, ignore_index=True, sort=False)
    result["meeting_evidence_issue"] = ""
    for key, rows in result.groupby(["term_code", "crn"]):
        sources = {source: timed_meetings(g) for source, g in rows.groupby("meeting_source")}
        if len(sources) == 2:
            a, b = sources.values()
            if a is not None and b is not None and not (set(a) <= set(b) or set(b) <= set(a)):
                mask = result.term_code.eq(key[0]) & result.crn.eq(key[1])
                result.loc[mask, "meeting_evidence_issue"] = "conflicting_meeting_exports"
    return result


def _overlap(da, sa, ea, db, sb, eb) -> float:
    """Weekly minutes two meetings overlap; back-to-back is not a clash (same rule as the pipeline)."""
    if not isinstance(da, str) or not isinstance(db, str) or not da or not db:
        return 0.0
    if any(pd.isna(v) for v in (sa, ea, sb, eb)):
        return 0.0
    return max(0.0, min(ea, eb) - max(sa, sb)) * len(set(da) & set(db))


def timed_meetings(rows: pd.DataFrame):
    """Timed rows, or None when any mandatory meeting has unknown timing.

    A verified asynchronous row needs no fixed time. Blank/TBA/online labels alone
    do not establish that a course is asynchronous.
    """
    if rows.empty:
        return None
    if "meeting_evidence_issue" in rows and rows.meeting_evidence_issue.fillna("").ne("").any():
        return None
    times = []
    for row in rows.to_dict("records"):
        if row.get("meeting_mode") == "asynchronous" and _true(row.get("meeting_mode_verified")):
            continue
        days = row.get("days")
        start = pd.to_numeric(row.get("start_minute"), errors="coerce")
        end = pd.to_numeric(row.get("end_minute"), errors="coerce")
        if (
            not isinstance(days, str)
            or not days
            or not set(days) <= set("MTWRFSU")
            or pd.isna(start)
            or pd.isna(end)
            or not 0 <= start < end <= 1440
        ):
            return None
        times.extend((day, float(start), float(end)) for day in sorted(set(days)))
    return list(dict.fromkeys(times))


def request_time_clashes(
    options: pd.DataFrame,
    requests: pd.DataFrame,
    schedules: pd.DataFrame,
    schedule_meetings: pd.DataFrame,
    section_meetings: pd.DataFrame,
    known_students: set | None = None,
) -> pd.Series:
    """Observed weekly overlaps in the supplied schedule copies, not certified feasibility.

    NaN means unknown: missing candidate meetings, any incomplete mandatory held
    meeting, missing registrations, or orphan meeting records. Zero from a partial
    reconstruction only means no observed overlap under that reconstruction.
    """

    def normalized(frame):
        frame = frame.copy()
        for c in ("term_code", "student", "crn"):
            if c in frame:
                frame[c] = frame[c].astype(str)
        return frame

    sched = normalized(schedules)
    held = normalized(schedule_meetings)
    section = normalized(section_meetings)
    req = requests.set_index("request_id")
    if not req.index.is_unique:
        raise ValueError("Request IDs must be unique before deriving schedule evidence")
    by_student = {key: rows for key, rows in sched.groupby(["term_code", "student"])}
    by_held = {key: rows for key, rows in held.groupby(["term_code", "student", "crn"])}
    held_crns = held.groupby(["term_code", "student"]).crn.agg(set).to_dict()
    by_section = {key: timed_meetings(rows) for key, rows in section.groupby(["term_code", "crn"])}
    out = pd.Series(np.nan, index=options.index, dtype=float)
    for index, row in options.iterrows():
        term, student, oid = str(row.term_code), str(row.student), str(row.option_id)
        if not oid.isdigit() or row.request_id not in req.index:
            continue
        candidate = by_section.get((term, oid))
        if candidate is None:
            continue
        registrations = by_student.get((term, student))
        identity = (str(row.request_id), term, student)
        if (
            str(req.loc[row.request_id, "term_code"]) != term
            or str(req.loc[row.request_id, "student"]) != student
        ):
            raise ValueError("Option identity disagrees with its active request")
        if registrations is None and identity not in (known_students or set()):
            continue
        registered = set(registrations.crn) if registrations is not None else set()
        if held_crns.get((term, student), set()) - registered:
            continue
        request = req.loc[row.request_id]
        excluded = {request.get("course"), request.get("cross_listed_as")}
        others, complete = [], True
        for crn in registered:
            meetings = by_held.get((term, student, crn), pd.DataFrame())
            entry = registrations[registrations.crn.eq(crn)]
            courses = set(entry.course) if "course" in entry else set()
            if not courses and "course" in meetings:
                courses = set(meetings.course)
            if courses and courses <= excluded:
                continue
            times = timed_meetings(meetings)
            if times is None:
                complete = False
                break
            if (term, crn) in by_section:
                published = by_section[(term, crn)]
                if published is None or not (
                    set(times) <= set(published) or set(published) <= set(times)
                ):
                    complete = False
                    break
                times = list(dict.fromkeys(times + published))
            others.extend(times)
        if complete:
            out.at[index] = sum(_overlap(*a, *b) for a in candidate for b in others)
    return out


def schedule_features(
    frame: pd.DataFrame,
    schedules: pd.DataFrame,
    requests: pd.DataFrame | None = None,
    known_students: set | None = None,
) -> pd.DataFrame:
    """Add SCHEDULE_FEATURES: other requesting students registered in the option's section at
    request time, per 100 requesting students with a known schedule that term (NaN for a new
    section), and sections in the student's own schedule (NaN if unknown).

    The student's count leaves out the requested course and its cross-listed twin (as the clash
    inputs do): a section of the course they are asking for was usually registered later, after
    the request, and for a section change it does not change their workload."""
    f = frame.copy()
    term = f["term_code"].astype(str)
    per_section = schedules.groupby(["term_code", "crn"]).size()
    sec = pd.MultiIndex.from_arrays([term, f["option_id"].astype(str)])
    n_sec = per_section.reindex(sec).fillna(0).to_numpy(dtype=float)
    # the student is not one of the others already in the section
    own = set(
        zip(
            schedules["term_code"].astype(str),
            schedules["student"].astype(str),
            schedules["crn"].astype(str),
            strict=True,
        )
    )
    n_sec = n_sec - np.array(
        [
            (t, s, c) in own
            for t, s, c in zip(
                term, f["student"].astype(str), f["option_id"].astype(str), strict=True
            )
        ],
        dtype=float,
    )
    # per 100 requesting students whose request-time schedule is known that term: the export
    # covers 59% of Spring 2024-25 requesters and 97% of Fall 2025-26, so a raw count tracks the
    # term (Karen, 15 Nov 2026)
    known = set(
        zip(schedules["term_code"].astype(str), schedules["student"].astype(str), strict=True)
    ) | {
        (t, s)
        for rid, t, s in (known_students or ())
        if ((f.request_id.astype(str) == rid) & term.eq(t) & f.student.astype(str).eq(s)).any()
    }
    n_known = pd.Series([k[0] for k in known], dtype=object).value_counts()
    per100 = 100 * n_sec / term.map(n_known).astype(float).clip(lower=1).to_numpy()
    is_new = ~f["option_id"].astype(str).str.fullmatch(r"\d+")
    f["section_registered_requesters"] = np.where(is_new, np.nan, per100)
    per_student = schedules.groupby(["term_code", "student"]).size()
    stu = pd.MultiIndex.from_arrays([term, f["student"].astype(str)])
    total = per_student.reindex(stu).to_numpy(dtype=float)
    if "course" in schedules and "course" in f:
        held = schedules.groupby(["term_code", "student", "course"]).size()
        twin = pd.Series("", index=f.index)
        if requests is not None and "cross_listed_as" in requests:
            twin = f["request_id"].map(requests.set_index("request_id")["cross_listed_as"])
            twin = twin.fillna("").astype(str)
        same = [
            held.get((t, s, c), 0) + (held.get((t, s, w), 0) if w else 0)
            for t, s, c, w in zip(
                term, f["student"].astype(str), f["course"].astype(str), twin, strict=True
            )
        ]
        total = total - np.asarray(same, dtype=float)
    if known_students:
        empty = np.isnan(total) & np.array(
            [
                (rid, t, s) in known_students
                for rid, t, s in zip(
                    f.request_id.astype(str), term, f["student"].astype(str), strict=True
                )
            ]
        )
        total = np.where(empty, 0.0, total)
    f["student_registered_sections"] = total
    return f


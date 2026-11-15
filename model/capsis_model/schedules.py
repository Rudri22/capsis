"""Students' schedules at request time, as inputs for the models.

The copies come from the pipeline (python -m capsis_data.request_time): final schedules without
the sections granted by override decisions. The department confirmed on 2 November 2026 that
these are the schedules at request time. The export covers requesting students only, so a
section's count is the number of requesting students already in it, not its full occupancy.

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

from pathlib import Path

import numpy as np
import pandas as pd

PROVENANCE = "partial_reconstruction_from_final"  # tag written by capsis_data.request_time
SCHEDULE_FEATURES = ["section_registered_requesters", "student_registered_sections"]


def load_schedules(path: str | Path) -> pd.DataFrame:
    """The copied schedules (term_code, student, crn); refuses any other schedule table."""
    s = pd.read_csv(Path(path) / "schedules_without_granted_sections.csv", dtype=str,
                    keep_default_na=False)
    if "schedule_provenance" not in s or not s["schedule_provenance"].eq(PROVENANCE).all():
        raise ValueError("expected the request-time schedule copies from capsis_data.request_time")
    cols = ["term_code", "student", "crn", "schedule_provenance"] + (["course"] if "course" in s else [])
    return s[cols].drop_duplicates()


def load_known_students(path: str | Path) -> set[tuple[str, str]] | None:
    """(term_code, student) pairs whose final schedule was in the department's file, from the
    request-time coverage report. A student here with no copied rows had every section granted by
    staff: their schedule at request time was empty (0), not unknown."""
    p = Path(path) / "request_schedule_coverage.csv"
    if not p.exists():
        return None
    c = pd.read_csv(p, dtype=str, keep_default_na=False)
    rows = pd.to_numeric(c["final_enrollment_rows"], errors="coerce").fillna(0)
    return set(zip(c.loc[rows > 0, "term_code"], c.loc[rows > 0, "student"], strict=True))


def load_schedule_meetings(path: str | Path) -> pd.DataFrame:
    """Meeting times of the copied schedules (term_code, student, crn, course, days, start_minute,
    end_minute); refuses any other meeting table, such as the final enrollment_meetings.csv."""
    m = pd.read_csv(Path(path) / "meetings_without_granted_sections.csv", dtype=str,
                    keep_default_na=False)
    if "schedule_provenance" not in m or not m["schedule_provenance"].eq(PROVENANCE).all():
        raise ValueError("expected the request-time meeting copies from capsis_data.request_time")
    m = m[["term_code", "student", "crn", "course", "days", "start_minute", "end_minute"]].copy()
    for c in ("start_minute", "end_minute"):
        m[c] = pd.to_numeric(m[c], errors="coerce")
    return m.drop_duplicates()


def load_section_meetings(clean_dir: str | Path) -> pd.DataFrame:
    """Published meeting times of every section (clean meetings.csv)."""
    m = pd.read_csv(Path(clean_dir) / "meetings.csv", dtype={"crn": str, "days": str})
    m["term_code"] = m["term_code"].astype(str)
    return m[["term_code", "crn", "days", "start_minute", "end_minute"]]


def _overlap(da, sa, ea, db, sb, eb) -> float:
    """Weekly minutes two meetings overlap; back-to-back is not a clash (same rule as the pipeline)."""
    if not isinstance(da, str) or not isinstance(db, str) or not da or not db:
        return 0.0
    if any(pd.isna(v) for v in (sa, ea, sb, eb)):
        return 0.0
    return max(0.0, min(ea, eb) - max(sa, sb)) * len(set(da) & set(db))


def request_time_clashes(options: pd.DataFrame, requests: pd.DataFrame, schedules: pd.DataFrame,
                         schedule_meetings: pd.DataFrame, section_meetings: pd.DataFrame,
                         known_students: set | None = None) -> pd.Series:
    """clash_minutes for every option row (same index as `options`), from the request-time copies.

    Weekly minutes the option's meetings overlap the student's other courses at request time,
    leaving out the requested course and its cross-listed twin, as the pipeline does. NaN for the
    new-section option and for students with no copied schedule that term (unknown, not empty).
    """
    o = options[["term_code", "student", "request_id", "option_id"]].copy()
    o["term_code"], o["option_id"] = o["term_code"].astype(str), o["option_id"].astype(str)
    req = requests.set_index("request_id")
    o["course"] = o["request_id"].map(req["course"])
    twin = req["cross_listed_as"] if "cross_listed_as" in req else pd.Series(dtype=str)
    o["twin"] = o["request_id"].map(twin)
    known = set(zip(schedules["term_code"].astype(str), schedules["student"].astype(str), strict=True))
    known |= set(known_students or ())  # an empty request-time schedule clashes with nothing
    is_new = ~o["option_id"].str.fullmatch(r"\d+")
    has_schedule = pd.Series([(t, s) in known for t, s in zip(o["term_code"], o["student"], strict=True)],
                             index=o.index)

    sec = section_meetings.rename(columns={"crn": "option_id", "days": "d1", "start_minute": "s1",
                                           "end_minute": "e1"})
    stu = schedule_meetings.assign(term_code=schedule_meetings["term_code"].astype(str)).rename(
        columns={"crn": "other_crn", "course": "other_course", "days": "d2",
                 "start_minute": "s2", "end_minute": "e2"})
    pairs = (o[~is_new & has_schedule].rename_axis("row").reset_index()
             .merge(sec, on=["term_code", "option_id"])
             .merge(stu, on=["term_code", "student"]))
    pairs = pairs[(pairs["other_course"] != pairs["course"]) & (pairs["other_course"] != pairs["twin"])]
    mins = pd.Series([_overlap(*v) for v in pairs[["d1", "s1", "e1", "d2", "s2", "e2"]].itertuples(index=False)],
                     index=pairs.index, dtype=float)
    per_row = mins.groupby(pairs["row"]).sum()
    out = pd.Series(np.nan, index=o.index, dtype=float)
    out[~is_new & has_schedule] = 0.0
    out.loc[per_row.index] = per_row
    return out


def schedule_features(frame: pd.DataFrame, schedules: pd.DataFrame,
                      requests: pd.DataFrame | None = None,
                      known_students: set | None = None) -> pd.DataFrame:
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
    own = set(zip(schedules["term_code"].astype(str), schedules["student"].astype(str),
                  schedules["crn"].astype(str), strict=True))
    n_sec = n_sec - np.array([(t, s, c) in own for t, s, c in zip(
        term, f["student"].astype(str), f["option_id"].astype(str), strict=True)], dtype=float)
    # per 100 requesting students whose request-time schedule is known that term: the export
    # covers 59% of Spring 2024-25 requesters and 97% of Fall 2025-26, so a raw count tracks the
    # term (Karen, 15 Nov 2026)
    known = set(zip(schedules["term_code"].astype(str), schedules["student"].astype(str),
                    strict=True)) | set(known_students or ())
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
        same = [held.get((t, s, c), 0) + (held.get((t, s, w), 0) if w else 0)
                for t, s, c, w in zip(term, f["student"].astype(str), f["course"].astype(str),
                                      twin, strict=True)]
        total = total - np.asarray(same, dtype=float)
    if known_students:
        empty = np.isnan(total) & np.array([(t, s) in known_students for t, s in
                                            zip(term, f["student"].astype(str), strict=True)])
        total = np.where(empty, 0.0, total)
    f["student_registered_sections"] = total
    return f

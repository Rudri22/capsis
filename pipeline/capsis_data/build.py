"""Build the common tables for one term, then combine terms.

Tables (same columns for every term; every row carries term_code, academic_year, term_type):
  sections      one row per section (CRN) offered
  meetings      one row per weekly meeting of a section (lecture, recitation, lab)
  requests      one row per student x course request (latest submission kept)
  enrollments   one row per student x section in the final student schedule (post-decision)
  enrollment_meetings  weekly meetings of those enrollments, for clash checks
  overrides     overrides granted (post-decision)
  decisions     one row per request: outcome, where the student was placed, source, confidence
  options       one row per request x candidate section: model features + label
"""

import os
import re
from collections import Counter

import pandas as pd

from . import normalize as nz
from .readers import col, find, read_sheet, sheet_names
from .terms import Term

# Columns that are the student's own form answers (never staff decisions).
FORM_FIELDS = {
    "id",
    "start time",
    "completion time",
    "email",
    "name",
    "total points",
    "quiz feedback",
    "id number",
    "major",
    "class",
    "course no.",
    "crn",
    "type of restriction error",
    "for pre-requisite error petition no. is required",
    "last modified time",
    "notes",
}
STUDENT_NOTE = "Notes"  # the form's free-text question, written by the student
_COMPONENT = re.compile(r"(\d{3}[A-Za-z]?)\s*(r\b|lab\b|el\b|experi\w*|rec\w*)", re.I)


def _term_cols(df: pd.DataFrame, term: Term) -> pd.DataFrame:
    df.insert(0, "term_type", term.term_type)
    df.insert(0, "academic_year", term.academic_year)
    df.insert(0, "term_code", term.code)
    return df


# ------------------------------------------------------------------------------ sections
def build_sections(term: Term, folder: str, issues: list) -> tuple[pd.DataFrame, pd.DataFrame]:
    path = find(folder, term.schedule)
    raw = read_sheet(path, sheet_names(path)[0], header_row=term.schedule_header_row)
    c_crn = col(raw, "CRN", "CRNs")
    c_course = col(raw, "Course #")
    c_title = col(raw, "Title")
    c_sec = col(raw, "Sec.")
    c_time = col(raw, "Time")
    # The days column has no header; it sits just before "Time".
    c_days = raw.columns[list(raw.columns).index(c_time) - 1]
    c_room = col(raw, "Room")
    c_cap = col(raw, "Cap On Nexus", "Minimum Cap")
    c_enrol = col(raw, "Enrollment", "Enrol", "Enrollement")
    c_roomcap = col(raw, "Room Cap", "Actual Room Cap", "Actual room")
    c_instr = col(raw, "Instructor")
    c_cr = col(raw, "Cr.")

    sections, meetings = {}, []
    current = None  # last main section seen (recitation/lab rows below it belong to it)
    for _, r in raw.iterrows():
        text = nz.clean_text(r[c_course])
        if not text:
            continue
        comp = _COMPONENT.search(text)
        code, other = nz.course(text)
        if not code:
            continue
        sec = re.sub(r"\.0+$", "", nz.clean_text(r[c_sec]) or "") or None
        crn = nz.crn(r[c_crn])
        raw_crn = nz.clean_text(r[c_crn])
        start, end = nz.time_range(r[c_time])
        dys = nz.days(r[c_days])
        if comp:  # a recitation / lab / experiential meeting of the section above
            kind = comp[2].lower()
            kind = (
                "recitation"
                if kind == "r" or kind.startswith("rec")
                else ("lab" if kind == "lab" else "experiential")
            )
            owner = crn or (
                current
                if current
                and sections[current]["course"] == code
                and sections[current]["section"] == sec
                else None
            )
            if owner:
                meetings.append(
                    {
                        "crn": owner,
                        "component": kind,
                        "days": dys,
                        "start_minute": start,
                        "end_minute": end,
                        "room": nz.clean_text(r[c_room]),
                    }
                )
            continue
        if not crn:
            if raw_crn:
                issues.append(
                    ("sections", f"{code} sec {sec}: CRN '{raw_crn}' is not 5 digits; skipped")
                )
            continue
        cap, cap_edited = nz.first_int(r[c_cap]) if c_cap else (None, False)
        room_cap, _ = nz.first_int(r[c_roomcap]) if c_roomcap else (None, False)
        enrol, _ = nz.first_int(r[c_enrol]) if c_enrol else (None, False)
        if crn in sections:  # same CRN listed again (e.g. second meeting written as a main row)
            meetings.append(
                {
                    "crn": crn,
                    "component": "lecture",
                    "days": dys,
                    "start_minute": start,
                    "end_minute": end,
                    "room": nz.clean_text(r[c_room]),
                }
            )
            continue
        sections[crn] = {
            "crn": crn,
            "course": code,
            "cross_listed_as": other,
            "section": sec,
            "title": nz.clean_text(r[c_title]),
            "credits": nz.clean_text(r[c_cr]) if c_cr else None,
            "is_lab_course": nz.is_lab_code(code),
            "course_level": (nz.course_number(code) or 0) // 100 * 100,
            "days": dys,
            "start_minute": start,
            "end_minute": end,
            "duration": (end - start) if start is not None and end is not None else None,
            "room": nz.clean_text(r[c_room]),
            "capacity": cap,
            "capacity_cell_edited": cap_edited,
            "room_capacity": room_cap,
            "instructor": nz.clean_text(r[c_instr]),
            # Post-decision: label/diagnostics only, never a model feature (leakage rule 2).
            "enrollment_post_decision": enrol,
        }
        meetings.append(
            {
                "crn": crn,
                "component": "lecture",
                "days": dys,
                "start_minute": start,
                "end_minute": end,
                "room": nz.clean_text(r[c_room]),
            }
        )
        current = crn
    sec_df = pd.DataFrame(list(sections.values()))
    if not sec_df.empty:
        sec_df["room_slack"] = sec_df["room_capacity"] - sec_df["capacity"]
        sec_df["capacity_missing"] = sec_df["capacity"].isna()
        sec_df["sections_of_course"] = sec_df.groupby("course")["crn"].transform("count")
    return _term_cols(sec_df, term), _term_cols(pd.DataFrame(meetings), term)


# ------------------------------------------------------------------------------ requests
def _staff_texts(row: pd.Series) -> list[tuple[str, str]]:
    out = []
    for c, v in row.items():
        if c.startswith("_") or c.lower() in FORM_FIELDS or c == STUDENT_NOTE:
            continue
        text = nz.clean_text(v)
        if not text:
            continue
        if re.search(r"[A-Za-z]{2}", text) or nz.crn(text):
            out.append((c, text))
    return out


def _note_flags(note: str | None) -> dict:
    low = (note or "").lower()
    return {
        "has_student_note": bool(low),
        "note_time_conflict": bool(re.search(r"conflict|clash|coincid|same time|overlap", low)),
        "note_graduating": bool(
            re.search(r"graduat|last (semester|term|fall|spring)|final (semester|year)", low)
        ),
        "note_focus_area": bool(re.search(r"focus|track|concentration|elective|minor", low)),
        "note_required_course": bool(
            re.search(r"required|requirement|core course|major course", low)
        ),
    }


def _form_rows(df: pd.DataFrame, source: str, is_lab: bool, tab_course: str | None) -> list[dict]:
    c_id, c_course, c_crn = col(df, "ID number"), col(df, "Course no."), col(df, "CRN")
    c_major, c_class, c_err = (
        col(df, "Major", "Column1"),
        col(df, "Class"),
        col(df, "Type of restriction error"),
    )
    c_pet = col(df, "For pre-requisite error petition no. is required")
    c_start, c_end = col(df, "Start time"), col(df, "Completion time")
    rows = []
    for _, r in df.iterrows():
        sid = nz.student_id(r[c_id]) if c_id else None
        if not sid:
            continue
        code, other = nz.course(r[c_course]) if c_course else (None, None)
        code = code or tab_course
        if not code:
            continue
        cls, lvl = nz.class_code(r[c_class]) if c_class else (None, None)
        note = nz.clean_text(r[STUDENT_NOTE]) if STUDENT_NOTE in df.columns else None
        rows.append(
            {
                "_sid": sid,
                "course": code,
                "cross_listed_as": other,
                "is_lab": is_lab or nz.is_lab_code(code),
                "requested_crn": nz.crn(r[c_crn]) if c_crn else None,
                "requested_crn_raw": nz.clean_text(r[c_crn]) if c_crn else None,
                "major": nz.major(r[c_major]) if c_major else None,
                "class_raw": nz.clean_text(r[c_class]) if c_class else None,
                "class_code": cls,
                "class_level": lvl,
                "error_type": nz.error_type(r[c_err]) if c_err else None,
                "has_petition": bool(c_pet and nz.clean_text(r[c_pet])),
                "start_time": pd.to_datetime(r[c_start], errors="coerce") if c_start else pd.NaT,
                "completion_time": pd.to_datetime(r[c_end], errors="coerce") if c_end else pd.NaT,
                "staff_texts": _staff_texts(r),
                "source": source,
                **_note_flags(note),
            }
        )
    return rows


def build_requests(term: Term, folder: str, pseudo, issues: list) -> pd.DataFrame:
    all_rows = []
    for form in term.forms:
        path = find(folder, form.file)
        form_open = None
        for sheet in sheet_names(path):
            if sheet in form.skip:
                continue
            df = read_sheet(path, sheet)
            if col(df, "ID number") is None:
                issues.append(
                    (
                        "requests",
                        f"{os.path.basename(path)} / {sheet}: no 'ID number' column; skipped",
                    )
                )
                continue
            is_master = sheet == form.master
            tab_course, _ = nz.course(sheet if re.search(r"\d{3}", sheet) else "")
            rows = _form_rows(
                df, "master" if is_master else f"tab:{sheet}", form.is_lab, tab_course
            )
            for r in rows:
                r["form"] = "labs" if form.is_lab else "courses"
            if is_master:
                starts = [r["start_time"] for r in rows if pd.notna(r["start_time"])]
                form_open = min(starts) if starts else None
            all_rows += rows
        for r in all_rows:
            if r["form"] == ("labs" if form.is_lab else "courses") and form_open is not None:
                r.setdefault("_form_open", form_open)
    if not all_rows:
        return pd.DataFrame()
    raw = pd.DataFrame(all_rows)

    out = []
    for _key, g in raw.groupby(["_sid", "course"], sort=False):
        masters = g[g["source"] == "master"].sort_values("completion_time")
        tabs = g[g["source"] != "master"]
        base = (masters.iloc[-1] if len(masters) else tabs.iloc[0]).to_dict()
        if not base["requested_crn"]:
            base["requested_crn"] = next((c for c in g["requested_crn"] if c), None)
        texts = [t for ts in tabs["staff_texts"] for t in ts] + [
            t for ts in masters["staff_texts"] for t in ts
        ]
        base.update(
            {
                "n_submissions": len(masters),
                "staff_added": len(masters) == 0,
                "tabs": ";".join(sorted({s[4:] for s in tabs["source"]})),
                "staff_texts": texts,
                "hours_since_form_open": (
                    (base["start_time"] - base["_form_open"]).total_seconds() / 3600
                    if pd.notna(base.get("start_time")) and pd.notna(base.get("_form_open"))
                    else None
                ),
            }
        )
        for flag in (
            "has_student_note",
            "note_time_conflict",
            "note_graduating",
            "note_focus_area",
            "note_required_course",
            "has_petition",
        ):
            base[flag] = bool(g[flag].any())
        out.append(base)
    req = pd.DataFrame(out)
    req["student"] = req["_sid"].map(pseudo)
    req["requests_this_term"] = req.groupby("_sid")["course"].transform("count")
    req = req.drop(columns=[c for c in req.columns if c.startswith("_")] + ["source"])
    req = req.sort_values(["start_time", "student"], na_position="last").reset_index(drop=True)
    req.insert(0, "request_id", [f"{term.code}-{i + 1:04d}" for i in range(len(req))])
    return _term_cols(req, term)


# ------------------------------------------------------------------------------ enrollments
def id_column(df: pd.DataFrame) -> str:
    """The column whose values are 9-digit student IDs. Exports name it 'ID', 'ID number',
    'Sheet2_ID' ... while 'ID1' can be a row counter, so pick by content, not by name."""
    best, share = None, 0.0
    for c in df.columns:
        if c.startswith("_"):
            continue
        vals = df[c].dropna()
        s = vals.map(lambda v: nz.student_id(v) is not None).mean() if len(vals) else 0
        if s > share:
            best, share = c, s
    if best is None or share < 0.9:
        raise ValueError("No column of 9-digit student IDs found")
    return best


_DAYS = [
    ("MONDAY", "M"),
    ("TUESDAY", "T"),
    ("WEDNESDAY", "W"),
    ("THURSDAY", "R"),
    ("FRIDAY", "F"),
    ("SATURDAY", "S"),
    ("SUNDAY", "U"),
]


def build_enrollments(term: Term, folder: str, pseudo) -> tuple[pd.DataFrame, pd.DataFrame, set]:
    path = find(folder, term.student_schedule)
    df = read_sheet(path, sheet_names(path)[0], header_row=0)
    model_ids = df["ID"].dropna().map(nz.clean_text) if "ID" in df else pd.Series(dtype=str)
    pseudonyms = model_ids.str.fullmatch(r"S-[A-Za-z0-9-]{4,18}")
    use_model_ids = pseudonyms.any()
    if use_model_ids and not pseudonyms.all():
        raise ValueError("Use one ID format per schedule file.")
    c_id = "ID" if use_model_ids else id_column(df)
    rows, meets, ids = [], [], set()
    for _, r in df.iterrows():
        sid = nz.clean_text(r[c_id]) if use_model_ids else nz.student_id(r[c_id])
        crn = nz.crn(r.get("CRN_KEY"))
        if not sid:
            continue
        student = sid if use_model_ids else pseudo(sid)
        ids.add(student)
        if not crn:
            continue
        code = f"{nz.clean_text(r.get('SUBJ_CODE'))} {nz.clean_text(r.get('CRSE_NUMBER'))}".upper()
        rows.append(
            {
                "student": student,
                "crn": crn,
                "course": code,
                "class_code_registrar": nz.clean_text(r.get("CLASS")),
                "major_registrar": nz.clean_text(r.get("MAJOR")),
            }
        )
        for k in range(1, 6):
            start, end = (
                nz.banner_time(r.get(f"BEGIN_TIME{k}")),
                nz.banner_time(r.get(f"END_TIME{k}")),
            )
            dys = "".join(
                letter for name, letter in _DAYS if nz.clean_text(r.get(f"{name}_IND{k}"))
            )
            if start is not None and dys:
                meets.append(
                    {
                        "student": student,
                        "crn": crn,
                        "course": code,
                        "days": dys,
                        "start_minute": start,
                        "end_minute": end,
                    }
                )
    enr = pd.DataFrame(rows).drop_duplicates(["student", "crn"])
    met = pd.DataFrame(meets).drop_duplicates()
    return _term_cols(enr, term), _term_cols(met, term), ids


def build_overrides(term: Term, folder: str, pseudo) -> pd.DataFrame:
    path = find(folder, term.overrides)
    df = read_sheet(path, sheet_names(path)[0], header_row=0)
    rows = []
    for _, r in df.iterrows():
        sid = nz.student_id(r.get("ID"))
        if not sid:
            continue
        rows.append(
            {
                "student": pseudo(sid),
                "course": " ".join(
                    [
                        nz.clean_text(r.get("SUBJ_CODE")) or "",
                        nz.clean_text(r.get("CRSE_NUMB")) or "",
                    ]
                ).upper(),
                "crn": nz.crn(r.get("CRN")),
                "section": nz.clean_text(r.get("SEC_NUMBER")),
                "override_code": nz.clean_text(r.get("ROVR_CODE")),
                "used": nz.clean_text(r.get("USED")) == "Y",
                "class_code_registrar": nz.clean_text(r.get("CLAS_CODE")),
                "activity_date": pd.to_datetime(r.get("ACTIVITY_DATE"), errors="coerce"),
            }
        )
    ov = pd.DataFrame(rows).drop_duplicates(["student", "course", "override_code", "crn"])
    return _term_cols(ov, term)


# ------------------------------------------------------------------------------ unlisted sections
_NOTE_SEC_CRN = re.compile(r"sec(?:tion)?\.?\s*(\d{1,2})\D{0,15}?(?<!\d)([12]\d{4})(?!\d)", re.I)


def augment_sections(
    sections: pd.DataFrame,
    meetings: pd.DataFrame,
    requests: pd.DataFrame,
    overrides: pd.DataFrame,
    enrollments: pd.DataFrame,
    enr_meetings: pd.DataFrame,
    term: Term,
    issues: list,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Add sections that requests, staff notes, overrides or final schedules name but the
    exported schedule does not list (cancelled, renumbered or opened after the export).

    They are flagged listed_in_schedule=False. Section numbers come from notes ("give sec 2
    crn 11389") or overrides; meeting times from the students' final schedules when known.
    """
    sections = sections.copy()
    sections["listed_in_schedule"] = True
    known = set(sections["crn"])
    wanted_courses = set(requests["course"])
    found: dict[str, dict] = {}

    def add(crn, course, section=None, source=""):
        crn = term.crn_aliases.get(crn, crn)
        if not crn or crn in known or course not in wanted_courses:
            return
        rec = found.setdefault(
            crn, {"crn": crn, "course": course, "section": None, "sources": set()}
        )
        rec["section"] = rec["section"] or section
        rec["sources"].add(source)

    for r in requests.itertuples():
        add(r.requested_crn, r.course, source="request")
        for _, text in r.staff_texts:
            for sec, crn in _NOTE_SEC_CRN.findall(text):
                add(crn, r.course, str(int(sec)), "staff_note")
    for r in overrides.itertuples():
        add(r.crn, r.course, re.sub(r"^0+", "", r.section or "") or None, "override")
    for r in enrollments.itertuples():
        add(r.crn, r.course, None, "final_schedule")
    if not found:
        return sections, meetings
    new_rows, new_meets = [], []
    times = (
        enr_meetings.drop_duplicates(["crn", "days", "start_minute", "end_minute"])
        if len(enr_meetings)
        else None
    )
    for rec in found.values():
        m = times[times["crn"] == rec["crn"]] if times is not None else pd.DataFrame()
        first = m.iloc[0] if len(m) else None
        new_rows.append(
            {
                "term_code": term.code,
                "academic_year": term.academic_year,
                "term_type": term.term_type,
                "crn": rec["crn"],
                "course": rec["course"],
                "section": rec["section"],
                "is_lab_course": nz.is_lab_code(rec["course"]),
                "course_level": (nz.course_number(rec["course"]) or 0) // 100 * 100,
                "days": None if first is None else first["days"],
                "start_minute": None if first is None else first["start_minute"],
                "end_minute": None if first is None else first["end_minute"],
                "duration": None if first is None else first["end_minute"] - first["start_minute"],
                "capacity_missing": True,
                "listed_in_schedule": False,
                "unlisted_sources": ";".join(sorted(rec["sources"])),
            }
        )
        for row in m.itertuples():
            new_meets.append(
                {
                    "term_code": term.code,
                    "academic_year": term.academic_year,
                    "term_type": term.term_type,
                    "crn": rec["crn"],
                    "component": "from_final_schedule",
                    "days": row.days,
                    "start_minute": row.start_minute,
                    "end_minute": row.end_minute,
                    "room": None,
                }
            )
    by_course = Counter(r["course"] for r in new_rows)
    issues.append(
        (
            "sections",
            f"{len(new_rows)} section(s) named in requests/notes/overrides/schedules but "
            f"missing from the exported schedule were added as unlisted: "
            + ", ".join(f"{c} {n}" for c, n in by_course.most_common(8)),
        )
    )
    sections = pd.concat([sections, pd.DataFrame(new_rows)], ignore_index=True)
    sections["sections_of_course"] = sections.groupby("course")["crn"].transform("count")
    meetings = (
        pd.concat([meetings, pd.DataFrame(new_meets)], ignore_index=True) if new_meets else meetings
    )
    return sections, meetings

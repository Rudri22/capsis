"""Cleaning decisions for the decision-tree inputs, applied one feature at a time.

See DATA_CLEANING.md. ``DROPPED_INPUTS`` names inputs left out of the trees (the columns stay in
the option frame, where the checklist labels still read them); ``apply`` changes values.
"""

from pathlib import Path

import numpy as np
import pandas as pd

# Any course that is not a required course of the student's major counts as an elective (Karen,
# 12 Nov 2026): the major's electives and restricted labs, graduate courses and another major's
# courses taken as technical electives. The catalogue gives them no planned year; students take
# them in years 3-4 (247 of 252 elective requests, 88 of 99 graduate-course requests and all 31
# another-major requests in the development terms).
ELECTIVE_YEARS = (3, 4)
EECE_MAJORS = ("CCE", "ECE", "CSE")  # the majors with study plans in the catalogue

DROPPED_INPUTS = {
    "rule_requested_own_prerequisite": "3 of 645 requests, fewer than a leaf needs; kept in the "
                                       "checklist labels as prerequisites_met = 0",
    "rule_violations": "a copy of rule_below_standing (87 of its 88 nonzero values)",
    "rule_in_catalogue": "every course is in the catalogue: special topics fall under the EECE "
                         "503 / 798 entries, with each topic's rules from Banner "
                         "(special_topics_rules)",
    "n_existing_options": "an exact copy of sections_of_course (identical for all 645 requests)",
    "asked_opt_clash_free": "an exact copy of asked_clash_minutes = 0 (all 552 known requests); "
                            "the tree splits clash_minutes <= 0 itself",
    "asked_is_only_clash_free": "only adds fits vs clashes inside asked_n_clash_free_alternatives "
                                "= 0, where decisions do not differ (77% vs 78% requested); two "
                                "near-equal splits would make the rules unstable",
    "asked_capacity_rel": "1 for 520 of 627 requests; 90 of the other 102 come from five courses "
                          "(EECE 490, 693, 331, 340, 660) that never got a new section, so it acts "
                          "as a course label; to be replaced by how full the section was at form "
                          "open (with the free-seats fix)",
    "asked_cap_overrides_before": "0 for 602 of 626 requests; the other 24 come only from overrides "
                                  "staff gave while the form was open (this same round, as in "
                                  "decision 27); counted before the form opened it is 0 for all",
    "asked_section_listed": "0 for exactly the 14 requests whose asked inputs are all blank and "
                            "for no other: a copy of what the blanks already tell the tree",
    # decided 10-12 Nov 2026, coded 15 Nov 2026
    "course_extra_seats_prev_term": "missing for all of Spring 2024-25: a term label (decision 8)",
    "course_capacity_requests_prev_term": "missing for all of Spring 2024-25: a term label "
                                          "(decision 8)",
    "is_cross_listed": "10 requests, all one course (EECE 798K / MECH 798M), fewer than a leaf "
                       "needs (decision 9)",
    "has_student_note": "the new form has no free-text box, and the Spring form had none "
                        "(decision 12)",
    "note_time_conflict": "decoded from free-text notes the new form does not have (decision 12)",
    "note_graduating": "decoded from free-text notes the new form does not have (decision 12)",
    "note_focus_area": "decoded from free-text notes the new form does not have (decision 12)",
    "note_required_course": "decoded from free-text notes the new form does not have "
                            "(decision 12)",
    "term_type": "Spring or Fall: training has two Springs and one Fall, so 'Fall' names Fall "
                 "2025-26, a term label (decision 66)",
}


def _other_major(f: pd.DataFrame) -> pd.Series:
    """A known major outside CCE / ECE / CSE (e.g. MECH); blank majors are not 'other'."""
    if "major" not in f:
        return pd.Series(False, index=f.index)
    major = f["major"].astype(str).str.strip()
    return f["major"].notna() & major.ne("") & ~major.isin(
        list(EECE_MAJORS) + ["nan", "None", "NA", "<NA>", "unknown"])


PROGRAM_INPUTS = ["rule_counts_for_major", "rule_required_for_major", "rule_focus_area"]


def other_major_program(frame: pd.DataFrame) -> pd.DataFrame:
    """A student outside CCE / ECE / CSE (e.g. MECH) has no EECE study plan, so an EECE course is
    outside their program: counts / required / focus area = 0 instead of blank."""
    f = frame.copy()
    other = _other_major(f)
    for col in PROGRAM_INPUTS:
        if col in f:
            f.loc[other & f[col].isna(), col] = 0.0
    return f


def elective_year_gap(frame: pd.DataFrame) -> pd.DataFrame:
    """rule_plan_year_gap for every course that is not required in the student's major (the
    catalogue gives it no planned year): 0 inside the years 3-4 window, negative before it
    (E2 = -1), never late. A student from outside CCE / ECE / CSE (e.g. MECH) takes EECE courses
    as electives too. Required courses keep their planned year; a blank major or a blank year
    stays missing."""
    f = frame.copy()

    def num(col):
        return pd.to_numeric(f[col], errors="coerce")

    gap, level = num("rule_plan_year_gap"), num("class_level").clip(upper=4)
    elective = num("rule_required_for_major").eq(0) | _other_major(f)
    window = (level - ELECTIVE_YEARS[0]).clip(upper=0)
    fill = elective & gap.isna() & level.notna()
    f["rule_plan_year_gap"] = gap.where(~fill, window)
    return f


BANNER_FILE = Path(__file__).resolve().parents[1] / "rules" / "special_topics_banner.csv"
TOPIC = r"EECE (503|798)[A-Z]+"
# Banner classifications count terms, three per academic year (Fall, Spring, Summer):
# Engineering 6,7,8 = third year (E3), Engineering 9,10,11 = fourth year (E4) (Karen, 12 Nov 2026).
CLASSIFICATION_LEVEL = {"Engineering 9,10,11": 4, "Engineering 6,7,8": 3, "Graduate": 5,
                        "Ph.D": 6}


def lowest_allowed_level(restriction: str) -> float | None:
    """The lowest class level a Banner "Must be enrolled in ... Classifications" restriction allows;
    0 when there is no such restriction; None when it names a classification not mapped yet."""
    if "Must be enrolled in" not in restriction or "Classifications:" not in restriction:
        return 0
    rest = restriction.split("Classifications:", 1)[1]
    levels = []
    for name, level in CLASSIFICATION_LEVEL.items():  # longest names first
        if name in rest:
            levels.append(level)
            rest = rest.replace(name, "")
    return min(levels) if levels and not rest.strip(" ,") else None


def special_topics_rules(frame: pd.DataFrame, banner_file: Path = BANNER_FILE) -> pd.DataFrame:
    """Special topics (EECE 503X, 798X) take their rules from AUB Banner's course detail page for
    that topic and term (rules/special_topics_banner.csv): the catalogue only has the umbrella
    entries "EECE 503 / 798 Special Topics", whose topics change every term.

    - rule_n_prerequisites: prerequisite groups (AND-ed) on Banner; no corequisites are listed.
    - rule_needs_senior: 1 when Banner allows only E4 or graduate students (Engineering 9,10,11,
      Graduate, Ph.D), else 0; rule_below_standing: 1 when it needs senior and the student is
      below E4. Blank for a classification not mapped yet, or an unknown student year.
    - A topic or term missing from the file stays blank, never 0."""
    f = frame.copy()
    if "course" not in f or "term_code" not in f:
        return f
    banner = pd.read_csv(banner_file, dtype={"term_code": int}).fillna("")
    banner = banner.set_index(["term_code", "course"])
    topic = f["course"].astype(str).str.fullmatch(TOPIC)
    if "rule_in_catalogue" in f:
        topic &= pd.to_numeric(f["rule_in_catalogue"], errors="coerce").ne(1)
    cols = ["rule_n_prerequisites", "rule_has_corequisite", "rule_needs_senior",
            "rule_below_standing"]
    for i in f.index[topic]:
        key = (int(f.at[i, "term_code"]), str(f.at[i, "course"]))
        values = dict.fromkeys(cols, float("nan"))
        if key in banner.index:
            row = banner.loc[key]
            lowest = lowest_allowed_level(str(row["restrictions"]))
            values["rule_n_prerequisites"] = float(row["n_prerequisite_groups"])
            values["rule_has_corequisite"] = 0.0
            if lowest is not None:
                senior = lowest >= 4
                values["rule_needs_senior"] = float(senior)
                level = pd.to_numeric(f.at[i, "class_level"], errors="coerce") \
                    if "class_level" in f else float("nan")
                if not pd.isna(level):
                    values["rule_below_standing"] = float(senior and level < 4)
        for col, v in values.items():
            if col in f:
                f.at[i, col] = v
        if "rule_in_catalogue" in f:
            f.at[i, "rule_in_catalogue"] = 1.0
    return f


def apply(frame: pd.DataFrame) -> pd.DataFrame:
    """Every value change decided so far, in order."""
    return hand_entered_rank(elective_year_gap(other_major_program(special_topics_rules(frame))))


LEVEL_OF = {"E1": 1, "E2": 2, "E3": 3, "E4": 4, "GR": 5, "PhD": 6}
REGISTRAR_MAJOR = {"EECE": "ECE", "CCE": "CCE", "ECE": "ECE", "CSE": "CSE"}  # ECMP = CCE or CSE


def _blank(s: pd.Series) -> pd.Series:
    return s.isna() | s.astype(str).str.strip().isin(["", "nan", "None", "NA", "<NA>"])


PROGRAMS_FILE = Path(__file__).resolve().parents[1] / "rules" / "program_courses.csv"


def _ecmp_major(course: str, programs: pd.DataFrame | None) -> str | None:
    """ECMP covers CCE and CSE: the one of the two whose study plan has the requested course, if
    exactly one does (EECE 340 is in the CCE plan, not CSE's: CCE)."""
    if programs is None:
        return None
    has = {m for m in ("CCE", "CSE") if ((programs["major"] == m) & (programs["course"] == course)).any()}
    return has.pop() if len(has) == 1 else None


def fill_staff_typed(requests: pd.DataFrame, enrollments: pd.DataFrame | None,
                     programs: pd.DataFrame | None = None,
                     overrides: pd.DataFrame | None = None) -> pd.DataFrame:
    """Fill the blank major and year of requests staff typed in themselves (staff_added), only
    from records of the same student, never by guessing:

    - the student's own form answer in a later term: same major, year minus the academic years
      between the two terms (E4 in Fall 2025-26 = E3 in Spring 2024-25);
    - the registrar's class code and major in the same term's schedule, else the class code in
      the term's override log (``overrides``). EECE = ECE; ECMP covers
      CCE and CSE, so it is resolved only when exactly one of their study plans has the requested
      course (``programs``, rules/program_courses.csv); otherwise the major stays blank.

    The form answer comes first; when it and the registrar disagree on the year, the year stays
    blank. Rows keep staff_added, so they are still left out in the with/without test."""
    r = requests.copy()
    needed = {"staff_added", "major", "class_code", "class_level", "academic_year", "student"}
    if not needed <= set(r.columns):
        return r
    typed = r["staff_added"].astype(str).str.lower().eq("true")
    todo = typed & (_blank(r["major"]) | _blank(r["class_code"]))
    if not todo.any():
        return r
    start = r["academic_year"].astype(str).str[:4].astype(int)
    form = r[~typed & ~_blank(r["class_code"])].assign(start=start)
    reg = {}
    if enrollments is not None and len(enrollments):
        e = enrollments.dropna(subset=["class_code_registrar"])
        reg = {(t, s): (c, m) for t, s, c, m in zip(e["term_code"], e["student"],
               e["class_code_registrar"], e["major_registrar"], strict=True)}
    if overrides is not None and "class_code_registrar" in overrides:
        # the override log also carries the registrar's class code; used when the student has no
        # final schedule (0268: E1 in Spring 2024-25), and only when it is one code that term
        o = overrides.dropna(subset=["class_code_registrar"])
        one = o.groupby(["term_code", "student"])["class_code_registrar"].agg(
            lambda v: v.iloc[0] if v.nunique() == 1 else None).dropna()
        for (t, st), code in one.items():
            reg.setdefault((t, st), (code, None))
    for i in r.index[todo]:
        later = form[(form["student"] == r.at[i, "student"]) & (form["start"] > start[i])]
        later = later.sort_values("start").head(1)
        year_form = major_form = None
        if len(later) and later["class_code"].iloc[0] in ("E1", "E2", "E3", "E4"):
            years = int(later["start"].iloc[0] - start[i])
            n = LEVEL_OF[later["class_code"].iloc[0]] - years
            year_form = f"E{n}" if 1 <= n <= 4 else None
            major_form = later["major"].iloc[0] if not _blank(later["major"]).iloc[0] else None
        code, maj = reg.get((r.at[i, "term_code"], r.at[i, "student"]), (None, None))
        year_reg = code if code in LEVEL_OF else None
        if _blank(r.loc[[i], "class_code"]).iloc[0]:
            year = year_form or year_reg
            if year_form and year_reg and year_form != year_reg:
                year = None
            if year:
                r.at[i, "class_code"], r.at[i, "class_level"] = year, LEVEL_OF[year]
        if _blank(r.loc[[i], "major"]).iloc[0]:
            major = major_form or REGISTRAR_MAJOR.get(str(maj).strip())
            if not major and str(maj).strip() == "ECMP" and "course" in r:
                major = _ecmp_major(str(r.at[i, "course"]), programs)
            if major:
                r.at[i, "major"] = major
    return r


def fill_options(options: pd.DataFrame, requests: pd.DataFrame) -> pd.DataFrame:
    """Copy the filled major and year from the requests onto their option rows."""
    o = options.copy()
    by = requests.set_index("request_id")
    for col in ("major", "class_level"):
        if col in o and col in by:
            filled = o["request_id"].map(by[col])
            o[col] = o[col].where(~_blank(o[col]) | _blank(filled), filled)
    return o


# EECE 442 sections 5-8 (Fall 2025-26) show a RESIS limit of 0, but students got in with no
# capacity override: they replaced sections 1-4, the ones students asked for on the form, so the 0
# is not a published capacity. They keep the department schedule's capacity (decision 2).
KEEP_SCHEDULE_CAPACITY = {(202610, "13651"), (202610, "13652"), (202610, "13653"), (202610, "13654")}


def fill_capacity(options: pd.DataFrame, resis_sections: pd.DataFrame | None) -> pd.DataFrame:
    """Section capacity = the RESIS public limit (the number after the slash in "22/20"): the
    official capacity published before and during registration, which stays fixed (Karen, 15 Nov
    2026). It replaces the department schedule's number wherever RESIS lists the section (they agree
    for 274 of 294 classroom sections), a limit of 0 included (sections published with no seats and
    filled one by one by override), except KEEP_SCHEDULE_CAPACITY. A section RESIS does not list
    keeps the schedule's capacity. EECE 798R in Fall 2025-26, missing from the schedule: 19 and 10."""
    o = options.copy()
    if resis_sections is None or not {"capacity", "candidate_crn", "term_code"} <= set(o.columns):
        return o
    rs = resis_sections.assign(crn=lambda d: d["crn"].astype(str).str.replace(r"\.0$", "",
                                                                            regex=True))
    rs = rs.assign(public_limit=pd.to_numeric(rs["public_limit"], errors="coerce"))
    rs = rs[rs["public_limit"].notna()]
    limit = rs.drop_duplicates(["term_code", "crn"]).set_index(["term_code", "crn"])["public_limit"]
    crn = o["candidate_crn"].astype(str).str.replace(r"\.0$", "", regex=True)
    term = o["term_code"].astype(int)
    key = pd.MultiIndex.from_arrays([term, crn])
    found = pd.Series(limit.reindex(key).to_numpy(), index=o.index, dtype=float)
    keep = pd.Series([k in KEEP_SCHEDULE_CAPACITY for k in zip(term, crn, strict=True)],
                     index=o.index)
    schedule = pd.to_numeric(o["capacity"], errors="coerce")
    o["capacity"] = found.where(found.notna() & ~keep, schedule)
    return o


# Room sizes the department's room list corrects (RESIS rooms.csv notes): ARCH 101 is "35 on the
# system, but it's 45; schedule files also list 45".
ROOM_SIZE_FIXES = {"ARCH 101": 45}


def fix_room_sizes(meetings: pd.DataFrame) -> pd.DataFrame:
    """RESIS meetings with ROOM_SIZE_FIXES applied (and seats_left_in_room recomputed)."""
    m = meetings.copy()
    if "room" not in m or "room_capacity" not in m:
        return m
    fix = m["room"].astype(str).str.strip().map(ROOM_SIZE_FIXES)
    m["room_capacity"] = fix.where(fix.notna(), m["room_capacity"])
    if {"seats_left_in_room", "group_enrolled"} <= set(m.columns):
        m["seats_left_in_room"] = pd.to_numeric(m["room_capacity"], errors="coerce") - pd.to_numeric(
            m["group_enrolled"], errors="coerce")
    return m


def room_space(options: pd.DataFrame, resis_sections: pd.DataFrame | None,
               resis_meetings: pd.DataFrame | None) -> pd.DataFrame:
    """room_slack = seats the section's rooms hold beyond the published capacities of every section
    in them: for each meeting (lecture, lab, recitation), the room's capacity minus the capacities
    of all sections in that room at that time (RESIS sharing groups: the other sections of the
    course taught together, and a graduate twin such as EECE 690 next to 490); the tightest meeting
    counts, since an added student needs a seat in each. Capacities are the published ones (the
    RESIS limit, as fill_capacity). Blank when RESIS gives no room size for any meeting. Replaces
    the schedule's room minus this section's capacity, which ignored the other sections in the room
    and used one room per section (Karen, 15 Nov 2026)."""
    o = options.copy()
    if (resis_sections is None or resis_meetings is None
            or not {"candidate_crn", "term_code"} <= set(o.columns)):
        return o

    def _c(s):
        return s.astype(str).str.replace(r"\.0$", "", regex=True)

    def _seats(v):  # an unknown or negative capacity takes no seats
        return max(float(v), 0.0) if v is not None and pd.notna(v) else 0.0

    rs = resis_sections.assign(crn=_c(resis_sections["crn"]),
                               term_code=resis_sections["term_code"].astype(int))
    cap = rs.drop_duplicates(["term_code", "crn"]).set_index(["term_code", "crn"])["public_limit"]
    cap = pd.to_numeric(cap, errors="coerce").to_dict()
    crn = _c(o["candidate_crn"])
    term = o["term_code"].astype(int)
    for key, value in zip(zip(term, crn, strict=True), pd.to_numeric(o.get(
            "capacity", pd.Series(np.nan, index=o.index)), errors="coerce"), strict=True):
        if key in KEEP_SCHEDULE_CAPACITY and pd.notna(value):
            cap[key] = value
    resis_meetings = fix_room_sizes(resis_meetings)
    rm = resis_meetings.assign(crn=_c(resis_meetings["crn"]),
                               term_code=resis_meetings["term_code"].astype(int),
                               room_capacity=pd.to_numeric(resis_meetings["room_capacity"],
                                                           errors="coerce"))
    rm = rm[rm["room_capacity"].notna()]
    space = {}
    for (t, c), g in rm.groupby(["term_code", "crn"]):
        left = []
        for room, group in zip(g["room_capacity"], g["group_crns"], strict=True):
            members = str(group).split() if pd.notna(group) else [c]
            left.append(room - sum(_seats(cap.get((t, m))) for m in members))
        space[(t, c)] = min(left)
    o["room_slack"] = [space.get(k, np.nan) for k in zip(term, crn, strict=True)]
    return o


def opened_after_form(decisions: pd.DataFrame, requests: pd.DataFrame,
                      resis_sections: pd.DataFrame | None,
                      overrides: pd.DataFrame | None) -> pd.DataFrame:
    """A placement in a section staff opened after the form is a new section: the section was
    published with 0 seats (RESIS / Banner), no student asked for it on the form, and every
    override into it is dated after the term's last form submission. In Spring 2024-25 and Fall
    2025-26 this finds exactly the four sections staff notes call new (EECE 290-5, 321L-13, 455-4,
    482-2); in Fall 2026-27 it finds EECE 435L-5, whose 7 placements came from overrides labelled
    "another section" (Karen, 15 Nov 2026). EECE 380-4 (also 0 seats) had overrides before the
    form opened: it existed already."""
    d = decisions.copy()
    if resis_sections is None or overrides is None or not len(d):
        return d

    def _c(s):
        return s.astype(str).str.replace(r"\.0$", "", regex=True)

    when = pd.to_datetime(requests["start_time"], errors="coerce")
    closed = when.groupby(requests["term_code"].astype(int)).max()
    asked = set(zip(requests["term_code"].astype(int), _c(requests["requested_crn"]), strict=True))
    rs = resis_sections.assign(crn=_c(resis_sections["crn"]),
                               term_code=resis_sections["term_code"].astype(int))
    zero = rs[pd.to_numeric(rs["public_limit"], errors="coerce").eq(0)
              & pd.to_numeric(rs["enrolled"], errors="coerce").gt(0)]
    ov = overrides.assign(crn=_c(overrides["crn"]), term_code=overrides["term_code"].astype(int),
                          date=pd.to_datetime(overrides["activity_date"], errors="coerce"))
    first = ov.groupby(["term_code", "crn"])["date"].min()
    opened = set()
    for t, c in zip(zero["term_code"], zero["crn"], strict=True):
        if t not in closed.index or (t, c) in asked or (t, c) not in first.index:
            continue
        if first[(t, c)] > closed[t]:
            opened.add((t, c))
    placed = d["outcome"].isin(["placed_requested", "placed_alternative"])
    key = list(zip(d["term_code"].astype(int), _c(d["placed_crn"]), strict=True))
    hit = placed & pd.Series([k in opened for k in key], index=d.index)
    d.loc[hit, "outcome"] = "placed_new_section"
    if "placed_in_new_section" in d:
        d.loc[hit, "placed_in_new_section"] = True
    return d


def mark_hand_entered(requests: pd.DataFrame) -> pd.DataFrame:
    """A request with no start or completion time was typed into the department's sheet by staff,
    not submitted through the form: all 15 such rows in Spring 2024-25 read "New" in the raw
    sheet's time cells (Karen, 15 Nov 2026), 5 of them not marked staff_added by the pipeline
    (0264, 0265, 0267, 0271, 0273). They get staff_added; there is no lost time to recover."""
    r = requests.copy()
    if not {"start_time", "completion_time", "staff_added"} <= set(r.columns):
        return r
    none = _blank(r["start_time"]) & _blank(r["completion_time"])
    r.loc[none, "staff_added"] = True
    return r


def hand_entered_rank(frame: pd.DataFrame) -> pd.DataFrame:
    """submit_rank 0.5 (the middle of the term's submissions) for requests staff typed in, which
    have no submission time to rank (decided 12 Nov 2026, coded 15 Nov 2026)."""
    f = frame.copy()
    if "submit_rank" in f:
        f["submit_rank"] = pd.to_numeric(f["submit_rank"], errors="coerce").fillna(0.5)
    return f


def staff_typed_submissions(requests: pd.DataFrame) -> pd.DataFrame:
    """Requests staff typed in have no form submission to count (n_submissions = 0). Each is still
    one request, and with the Google Form every request has at least one submission, so 0 -> 1.
    The rows keep staff_added for the with/without test."""
    r = requests.copy()
    if not {"staff_added", "n_submissions"} <= set(r.columns):
        return r
    typed = r["staff_added"].astype(str).str.lower().eq("true")
    zero = pd.to_numeric(r["n_submissions"], errors="coerce").eq(0)
    r.loc[typed & zero, "n_submissions"] = 1
    return r

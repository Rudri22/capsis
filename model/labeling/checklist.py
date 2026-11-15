"""Label the development-term requests with the department's checklist (November 2026).

Run from model/:  python -m labeling.checklist
Writes outputs/labeling/checklist_labels_dev.csv and .xlsx (git-ignored: they hold pseudonymous
rows). Only 202520 and 202610 are read (trees.load_frame drops every other term).

One row per request x candidate section (NEW = open a new section). Blank = unknown or not
applicable, never 0. Reason labels stay blank: past decisions were made orally and not recorded.
Columns ending in _inferred are estimates from the request-time schedule and the catalogue, kept
apart from the evidence-only checklist columns; nothing is inferred from staff decisions.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd

from capsis_model.data import DEV_TERMS, TERM_NAMES
from capsis_model.trees import load_frame

RULES = Path(__file__).resolve().parents[1] / "rules"
B = np.nan  # blank: unknown or not applicable
REASONS = ("graduation", "progression", "class_year", "required_for_major", "repeat_need",
           "schedule_fit", "section_balance", "capacity_limit", "eligibility")


def _true(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().str.lower().isin(["true", "1", "1.0"])


def _bit(cond, known=None) -> pd.Series:
    """1/0 where known, blank elsewhere."""
    out = pd.Series(cond).astype(bool).astype(float)
    return out if known is None else out.where(pd.Series(known).astype(bool), B)


def _codes(text) -> list[str]:
    return re.findall(r"[A-Z]{3,4} \d{3}[A-Z]?", str(text))


def build_labels(clean: str | Path = "data/clean", resis: str | Path = "data/resis",
                 schedules: str | Path = "data/request_time",
                 repeat_notes: str | Path | None = None) -> pd.DataFrame:
    """The checklist table for the usable development-term requests."""
    clean, resis, schedules = Path(clean), Path(resis), Path(schedules)
    f, _ = load_frame(str(clean), str(resis), str(schedules), department=True)
    assert set(f["term_code"]) <= set(DEV_TERMS)
    f = f.reset_index(drop=True)
    req = pd.read_csv(clean / "requests.csv", low_memory=False).set_index("request_id")
    existing = ~f["is_new_section_option"].astype(bool)
    crn = pd.to_numeric(f["candidate_crn"], errors="coerce")
    pairs = list(zip(f["term_code"], f["student"], strict=True))

    L = pd.DataFrame({
        "student_key": f["student"], "term_code": f["term_code"],
        "term": f["term_code"].map(TERM_NAMES), "request_id": f["request_id"],
        "course": f["course"],
        "candidate_crn": np.where(existing, crn.astype("Int64").astype(str), "NEW"),
    })

    # 1. Student priority
    L["graduating_this_term"] = np.where(_true(f["note_graduating"]), 1.0, B)
    L["course_required_for_graduation"] = B
    L["missing_course_delays_graduation"] = B
    # major and year from the frame: staff-typed blanks are already filled from the student's
    # own records (cleaning.fill_staff_typed)
    major = f["major"].where(~f["major"].astype(str).str.strip().isin(["", "nan", "NA", "None"]))
    in_program = major.isin(["CCE", "ECE", "CSE"])
    required = pd.to_numeric(f["rule_required_for_major"], errors="coerce").where(in_program)
    L["course_required_for_major"] = required

    rules = pd.read_csv(RULES / "course_rules.csv")
    prog = pd.read_csv(RULES / "program_courses.csv")
    needs = {r.course: set(_codes(r.prerequisites)) | set(_codes(r.pre_or_corequisites))
             for r in rules.itertuples()}

    def unlocks(course, maj):
        if maj not in ("CCE", "ECE", "CSE") or course not in needs:
            return B
        p = prog[prog["major"].eq(maj)]
        dependents = {c for c in p["course"] if course in needs.get(c, set())}
        if dependents & set(p.loc[p["role"].eq("required"), "course"]):
            return 1.0  # a required course of the major needs it: the student still needs that one
        return 0.0 if not dependents else B  # only electives depend on it: not known

    L["course_unlocks_later_courses"] = [unlocks(c, m) for c, m in
                                         zip(f["course"], major, strict=True)]
    L["missing_course_delays_progression"] = B

    noted = set()
    if repeat_notes and Path(repeat_notes).exists():  # hand-checked notes, kept local
        noted = set(pd.read_csv(repeat_notes)["request_id"])
    enr = pd.read_csv(clean / "enrollments.csv", low_memory=False)
    # took the course in an earlier development term (final schedules of past terms)
    past = enr[enr["term_code"].isin(DEV_TERMS)]
    took = {}
    for t, s, c in zip(past["term_code"].astype(int), past["student"], past["course"], strict=True):
        took.setdefault((s, c), set()).add(t)
    earlier = [any(t < int(tc) for t in took.get((s, c), ()))
               for (tc, s), c in zip(pairs, f["course"], strict=True)]
    L["repeating_course"] = np.where(f["request_id"].isin(noted) | pd.Series(earlier), 1.0, B)
    L["repeat_required_for_progression"] = B

    # 1b. Inferred priority. EECE 501 / 502 are the two halves of the Final Year Project (502
    # requires 501): holding 502 = final term, holding 501 = one term to go.
    sched = pd.read_csv(schedules / "schedules_without_granted_sections.csv", low_memory=False)
    sched = sched[sched["term_code"].isin(DEV_TERMS)]
    fyp = sched[sched["course"].isin(["EECE 501", "EECE 502"])]
    fyp = set(zip(fyp["term_code"], fyp["student"], fyp["course"], strict=True))
    grad_now = pd.Series([(tc, s, "EECE 502") in fyp for tc, s in pairs])
    grad_next = pd.Series([(tc, s, "EECE 501") in fyp for tc, s in pairs])
    counts = pd.to_numeric(f["rule_counts_for_major"], errors="coerce").where(in_program)
    gap = pd.to_numeric(f["rule_plan_year_gap"], errors="coerce")
    L["graduating_this_term_inferred"] = np.where(grad_now, 1.0, B)
    L["graduating_next_term_inferred"] = np.where(grad_next, 1.0, B)
    # graduating now: a required course is needed; a course outside the degree is not; an elective
    # may or may not be (blank)
    L["course_required_for_graduation_inferred"] = np.select(
        [grad_now & required.eq(1), grad_now & counts.eq(0)], [1.0, 0.0], B)
    L["missing_course_delays_graduation_inferred"] = L["course_required_for_graduation_inferred"]
    # progression: a required course, at or past its study-plan year, that later required
    # courses need
    L["missing_course_delays_progression_inferred"] = np.select(
        [required.eq(1) & gap.ge(0) & L["course_unlocks_later_courses"].eq(1),
         counts.eq(0) | (required.eq(1) & gap.lt(0))], [1.0, 0.0], B)

    # 2. Class/year and major: one-hot, the whole group blank when unknown
    codes_of = {1: "E1", 2: "E2", 3: "E3", 4: "E4", 5: "GR", 6: "PhD"}
    cls = pd.to_numeric(f["class_level"], errors="coerce").map(codes_of)
    years = {"year_e1": ["E1"], "year_e2": ["E2"], "year_e3": ["E3"], "year_e4": ["E4"],
             "year_graduate": ["GR", "PhD"]}
    known_year = cls.isin(sum(years.values(), []))
    for col, codes in years.items():
        L[col] = _bit(cls.isin(codes), known_year)
    known_major = major.notna() & major.astype(str).str.strip().ne("")
    for col, val in (("major_cce", "CCE"), ("major_ece", "ECE"), ("major_cse", "CSE")):
        L[col] = _bit(major.eq(val), known_major)
    L["major_other"] = _bit(~in_program, known_major)

    # 3. Eligibility and evidence (student-reported errors are claims, not verification)
    err = f["error_type"].astype(str)
    own = pd.to_numeric(f["rule_requested_own_prerequisite"], errors="coerce").eq(1)
    L["prerequisites_met"] = np.where(err.eq("prereq") | own, 0.0, B)
    L["major_restriction_met"] = np.where(err.eq("major"), 0.0, B)
    below = pd.to_numeric(f["rule_below_standing"], errors="coerce").eq(1)
    senior_ok = (pd.to_numeric(f["rule_needs_senior"], errors="coerce").eq(1)
                 & pd.to_numeric(f["class_level"], errors="coerce").ge(4) & err.ne("class"))
    L["class_restriction_met"] = np.select([err.eq("class") | below, senior_ok], [0.0, 1.0], B)
    staff_added = _true(f["request_id"].map(req["staff_added"]))
    L["petition_submitted"] = _true(f["has_petition"]).astype(float).where(~staff_added, B)
    for col in ("relevant_exception_approved", "eligibility_verified", "graduation_need_verified"):
        L[col] = B

    # 4. Request and timetable. Section change / already registered stay blank: the
    # reconstructed schedules pick up later changes in the requested course itself.
    known_s = pd.Series([p in set(zip(sched["term_code"], sched["student"], strict=True))
                         for p in pairs])
    L["request_is_section_change"] = B
    L["already_registered_in_course"] = B
    L["candidate_is_requested_section"] = f["is_requested_section"].astype(bool).astype(float)
    L["schedule_verified"] = known_s.astype(float)
    clash = pd.to_numeric(f["clash_minutes"], errors="coerce")
    fits = clash.eq(0).astype(float).where(clash.notna() & existing, B)
    L["candidate_fits_schedule"] = fits
    n_free = pd.to_numeric(f["n_clash_free_options"], errors="coerce")
    others = n_free - fits.eq(1).astype(int).where(existing, 0)
    L["another_section_fits"] = (others >= 1).astype(float).where(clash.notna() | ~existing, B)
    L.loc[~known_s, "another_section_fits"] = B
    L["equivalent_course_available"] = B
    L["requires_schedule_change"] = (1 - fits).where(fits.notna(), B)

    # 5. Capacity and section balance (balances at request time: final minus granted)
    rs = pd.read_csv(resis / "sections.csv")
    rs = rs[rs["term_code"].isin(DEV_TERMS)].drop_duplicates(["term_code", "crn"])
    lookup = rs.set_index(["term_code", "crn"])["public_limit"].to_dict()
    limit = pd.Series([lookup.get((tc, c), B) for tc, c in zip(f["term_code"], crn, strict=True)],
                      dtype=float)
    L["candidate_offered_this_term"] = limit.notna().astype(float).where(existing, B)
    L["course_budget_available"] = B
    room_left = pd.to_numeric(f["room_seats_left_at_open"], errors="coerce").where(existing)
    L["section_room_available"] = (room_left > 0).astype(float).where(room_left.notna(), B)
    L["shared_room_available"] = L["section_room_available"]
    L["section_allows_additions"] = B
    free = pd.to_numeric(f["free_seats_at_open"], errors="coerce")
    cap = limit.where(limit > 0, pd.to_numeric(f["capacity"], errors="coerce"))  # RESIS 0: schedule
    taken = limit - free
    rate = (taken / cap).where((cap > 0) & existing & taken.notna())
    L["candidate_occupancy_rate"] = rate.round(3)

    def less_full(rows):
        out = pd.Series(B, index=rows)
        for i in rows:
            if not existing[i] or np.isnan(rate[i]):
                continue
            alt = [j for j in rows if j != i and existing[j] and fits[j] == 1
                   and not np.isnan(rate[j])]
            if alt:
                out[i] = float(rate[i] < min(rate[j] for j in alt))
        return out

    L["candidate_less_full_than_alternatives"] = pd.concat(
        [less_full(list(g.index)) for _, g in f.groupby("request_id")]).reindex(f.index)
    L["course_budget_remaining"] = B
    L["section_room_places_remaining"] = room_left
    L["shared_room_places_remaining"] = room_left

    # 6. Outcome and recorded reasons: labels only, never inputs
    L["request_approved"] = f["outcome"].astype(str).str.startswith("placed").astype(float)
    L["candidate_section_assigned"] = pd.to_numeric(f["label"], errors="coerce")
    for name in REASONS:
        L[f"reason_{name}"] = B

    # companion metadata
    L["staff_typed_request"] = staff_added.astype(int)
    L["label_source"] = f["label_source"]
    L["label_confidence"] = f["label_confidence"]
    L["reviewer"] = ""
    L["review_date"] = ""
    return L


def main(argv=None):
    from .excel import write_workbook

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--clean", default="data/clean")
    ap.add_argument("--resis", default="data/resis")
    ap.add_argument("--schedules", default="data/request_time")
    ap.add_argument("--repeat-notes", default="outputs/data_review/note_repeat_status.csv",
                    help="hand-checked repeat notes (local); skipped when missing")
    ap.add_argument("--out", default="outputs/labeling")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    labels = build_labels(a.clean, a.resis, a.schedules, a.repeat_notes)
    labels.to_csv(out / "checklist_labels_dev.csv", index=False)
    write_workbook(labels, out / "checklist_labels_dev.xlsx")
    print(f"{labels['request_id'].nunique()} requests, {len(labels)} rows -> {out}")


if __name__ == "__main__":
    main()

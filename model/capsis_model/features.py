"""Feature matrix for (request, option) rows, including the graph-derived features (SCRUM-35)
and the catalogue-rule features (course restrictions and the student's program).

Leakage rule (SCRUM-8): only information known when the request arrived. Post-decision columns
(enrollment, labels, label provenance) are never features; build_features asserts it.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

LEAKAGE_COLS = {
    "label",
    "label_source",
    "label_confidence",
    "train_default",
    "enrollment_post_decision",
    "outcome",
    "placed_crn",
    "enrolled_crns",
    "has_override",
    "staff_status",
    "true_choice",
    "student_in_schedule_file",
}

CATEGORICAL = ["term_type", "major", "error_type", "course", "days"]
OPT_IN_CATEGORICAL = ["instructor"]  # department data (capsis_model.department), in no default set
BOOLEAN = [
    "is_new_section_option",
    "has_petition",
    "is_lab",
    "is_cross_listed",
    "has_student_note",
    "note_time_conflict",
    "note_graduating",
    "note_focus_area",
    "is_requested_section",
]
NUMERIC = [
    "class_level",
    "course_level",
    "hours_since_form_open",
    "requests_this_term",
    "section",
    "start_minute",
    "duration",
    "capacity",
    "room_capacity",
    "room_slack",
    "sections_of_course",
    "earlier_requests_for_section",
    "demand_pressure",
    "clash_minutes",
]
GRAPH = [
    "opt_clash_free",
    "n_existing_options",
    "n_clash_free_options",
    "n_clash_free_alternatives",
    "is_only_clash_free",
    "course_requests_before",
    "course_seats_published",
    "course_requests_per_seat",
    "section_requests_per_seat",
    "coreq_pair_requested",
]
RULES = [
    "rule_in_catalogue",
    "rule_n_prerequisites",
    "rule_has_corequisite",
    "rule_needs_senior",
    "rule_below_standing",
    "rule_requested_own_prerequisite",
    "rule_violations",
    "rule_counts_for_major",
    "rule_required_for_major",
    "rule_plan_year_gap",
    "rule_focus_area",
]
FEATURES = CATEGORICAL + BOOLEAN + NUMERIC + GRAPH  # the default set, unchanged; RULES are opt-in

# Transferable feature set (--features transfer). Training on one term and testing on another
# showed the model learning which section of which timetable staff picked, not why. These
# columns identify a term's timetable or scale with its size, so the transfer set drops them...
TERM_SPECIFIC = [  # term_type (fall/spring) stays: the season is a feature by design
    "course",
    "days",
    "section",
    "start_minute",
    "duration",
    "capacity",
    "room_capacity",
    "hours_since_form_open",
    "earlier_requests_for_section",
    "course_requests_before",
    "course_seats_published",
]
# ...and replaces them with the same information relative to the request's other options.
RELATIVE = ["time_rank", "fill_rank", "capacity_rel", "submit_rank"]
RELATIVE_GRAPH = ["course_total_requests_per_seat"]  # uses other students' requests: graph
TRANSFER_FEATURES = [f for f in FEATURES if f not in TERM_SPECIFIC] + RELATIVE + RELATIVE_GRAPH
TRANSFER_GRAPH = [f for f in GRAPH if f not in TERM_SPECIFIC] + RELATIVE_GRAPH
FEATURE_SETS = {"full": (FEATURES, GRAPH), "transfer": (TRANSFER_FEATURES, TRANSFER_GRAPH)}


def feature_set(name: str = "full", catalogue: bool = False) -> tuple[list[str], list[str]]:
    """(features, graph features) for both gradient-boosting scorers; catalogue adds RULES."""
    features, graph = FEATURE_SETS[name]
    return (features + RULES if catalogue else list(features)), list(graph)


RELATIVE_DEFINITIONS = {
    "time_rank": "start time rank among the request's listed sections (0 earliest, 1 latest; "
                 "ties share the middle; blank for a single section)",
    "fill_rank": "earlier requests per seat, ranked among the request's listed sections (0 least, "
                 "1 most contested; ties share the middle; blank for a single section)",
    "capacity_rel": "section capacity / mean capacity of the request's listed sections",
    "submit_rank": "submission time rank within the term (0 first, 1 last)",
    "course_total_requests_per_seat": "all requests for the course this term / its published seats",
}

GRAPH_DEFINITIONS = {
    "opt_clash_free": "1 if the option's meetings do not overlap the student's other courses (clash_minutes = 0); empty for NEW",
    "n_existing_options": "number of listed sections the request could go to",
    "n_clash_free_options": "number of listed sections with clash_minutes = 0",
    "n_clash_free_alternatives": "n_clash_free_options minus this option (how many clash-free places are left if this one is refused)",
    "is_only_clash_free": "1 if this option is the request's single clash-free section",
    "course_requests_before": "requests for any section of the course submitted earlier in the same term (competing requesters)",
    "course_seats_published": "sum of published capacities over the course's sections",
    "course_requests_per_seat": "course_requests_before / course_seats_published",
    "section_requests_per_seat": "earlier_requests_for_section / capacity of this section",
    "coreq_pair_requested": "1 if the student also requested, this term, a course linked to this one by a pre/corequisite (catalogue, confirmed on Banner: rules/corequisite_pairs_banner.csv)",
}

# From the AUB catalogue 2025-26 (rules/): public, known before any request, so no leakage.
# Course rules are empty (NaN) for courses outside the catalogue (special topics, EECE 466/610);
# program rules are empty for majors other than CCE, CSE and ECE.
RULE_DEFINITIONS = {
    "rule_in_catalogue": "1 if the course has an entry in the 2025-26 catalogue rules",
    "rule_n_prerequisites": "number of prerequisite groups (AND-ed) the course requires",
    "rule_has_corequisite": "1 if the course has a pre- or corequisite that may be taken in the same term",
    "rule_needs_senior": "1 if the course requires senior (or senior or graduate) standing",
    "rule_below_standing": "1 if the course requires senior standing and the student is below E4",
    "rule_requested_own_prerequisite": "1 if the student requested one of the course's prerequisites this same term (so has not completed it)",
    "rule_violations": "rule_below_standing + rule_requested_own_prerequisite",
    "rule_counts_for_major": "1 if the course is required, a focus-area elective or a restricted lab of the student's major",
    "rule_required_for_major": "1 if the course is required in the student's major",
    "rule_plan_year_gap": "student's class level minus the study-plan year of a required course (>0: behind plan)",
    "rule_focus_area": "1 if the course is a focus-area elective of the student's major",
}

# Courses that may be taken in the same term as the course they depend on: every EECE-to-EECE
# "Pre/corequisite" of the 2025-26 catalogue, each confirmed on AUB Banner for the term (Karen,
# 14 Nov 2026). Replaces the old guess "every lecture <-> its lab, plus EECE 230 <-> EECE 290":
# 430L and 655L are separate courses, and 230 / 290 are only in the same study-plan semester.
COREQ_FILE = Path(__file__).resolve().parents[1] / "rules" / "corequisite_pairs_banner.csv"


@lru_cache(maxsize=1)
def _coreq_pairs() -> dict:
    """{term_code: {course: partners}} in both directions; key None = every term together, used
    for a term not in the file."""
    if not COREQ_FILE.exists():
        return {None: {}}
    out: dict = {None: {}}
    for r in pd.read_csv(COREQ_FILE).itertuples():
        for term in (int(r.term_code), None):
            d = out.setdefault(term, {})
            d.setdefault(r.course, set()).add(r.partner)
            d.setdefault(r.partner, set()).add(r.course)
    return out


def _norm_course(c: str) -> str:
    return re.sub(r"\s+", " ", str(c).upper().split("/")[0]).strip()


def _paired(c: str, term: int | None = None) -> set[str]:
    """The courses linked to c by a Banner-confirmed pre/corequisite (COREQ_FILE)."""
    pairs = _coreq_pairs()
    try:
        key = int(term) if term is not None else None
    except (TypeError, ValueError):  # synthetic terms ("SYN-EVAL-01"): every term's links
        key = None
    return set(pairs.get(key, pairs[None]).get(_norm_course(c), set()))


def graph_features(opts: pd.DataFrame, requests: pd.DataFrame) -> pd.DataFrame:
    o = opts.copy()
    is_new = o["is_new_section_option"].astype(bool)
    clash = pd.to_numeric(o["clash_minutes"], errors="coerce")
    # An unknown clash (no schedule for the student) stays unknown: it is not "clash-free".
    o["opt_clash_free"] = np.where(is_new | clash.isna(), np.nan, (clash == 0).astype(float))
    g = o.groupby("request_id")
    o["n_existing_options"] = g["is_new_section_option"].transform(
        lambda s: (~s.astype(bool)).sum()
    )
    unknown = (~is_new & clash.isna()).groupby(o["request_id"]).transform("any")
    o["n_clash_free_options"] = g["opt_clash_free"].transform(lambda s: np.nansum(s))
    o.loc[unknown, "n_clash_free_options"] = np.nan
    o["n_clash_free_alternatives"] = o["n_clash_free_options"] - o["opt_clash_free"].fillna(0)
    o["is_only_clash_free"] = (
        (o["opt_clash_free"] == 1) & (o["n_clash_free_options"] == 1)
    ).astype(float).where(o["n_clash_free_options"].notna() & (is_new | clash.notna()))

    # competing requesters for the course, counted only among requests submitted earlier
    r = requests[["term_code", "request_id", "student", "course", "hours_since_form_open"]].copy()
    r["c"] = r["course"].map(_norm_course)
    r["h"] = pd.to_numeric(r["hours_since_form_open"], errors="coerce")
    before = {}
    for (_, _), grp in r.groupby(["term_code", "c"]):
        hs = grp["h"].to_numpy()
        for rid, h in zip(grp["request_id"], hs, strict=False):
            before[rid] = int(np.sum(hs < h)) if not np.isnan(h) else np.nan
    o["course_requests_before"] = o["request_id"].map(before)

    secs = o[~is_new].drop_duplicates(["request_id", "candidate_crn"])
    seats = secs.groupby("request_id")["capacity"].sum(min_count=1)
    o["course_seats_published"] = o["request_id"].map(seats)
    o["course_requests_per_seat"] = o["course_requests_before"] / o["course_seats_published"].clip(
        lower=1
    )
    o["section_requests_per_seat"] = pd.to_numeric(
        o["earlier_requests_for_section"], errors="coerce"
    ) / pd.to_numeric(o["capacity"], errors="coerce").clip(lower=1)

    taken = r.groupby(["term_code", "student"])["c"].apply(set).to_dict()
    req_course = r.set_index("request_id")[["term_code", "student", "c"]]
    pair = {}
    for rid, (t, s, c) in req_course.iterrows():
        pair[rid] = float(bool(_paired(c, t) & taken.get((t, s), set())))
    o["coreq_pair_requested"] = o["request_id"].map(pair)
    return o


@lru_cache(maxsize=1)
def _catalogue() -> tuple[pd.DataFrame, pd.DataFrame]:
    """(course rules indexed by course, program rows) parsed from rules/catalog_2025_26.txt."""
    from rules.build_rules import course_rows, program_rows

    return pd.DataFrame(course_rows()).set_index("course"), pd.DataFrame(program_rows())


def rule_features(opts: pd.DataFrame, requests: pd.DataFrame) -> pd.DataFrame:
    courses, programs = _catalogue()
    o = opts.copy()
    c = o["course"].map(_norm_course)
    major = o["major"].astype(str).str.upper().str.strip()
    level = pd.to_numeric(o["class_level"], errors="coerce")
    in_cat = c.isin(courses.index)
    known_major = major.isin(set(programs["major"]))

    def course_rule(col):
        return c.map(courses[col]).fillna("")

    def known(values, mask):
        return pd.Series(values, index=o.index).astype(float).where(mask)

    prereq = course_rule("prerequisites")
    o["rule_in_catalogue"] = in_cat.astype(float)
    o["rule_n_prerequisites"] = known(
        prereq.map(lambda s: len(s.split(" AND ")) if s else 0), in_cat
    )
    o["rule_has_corequisite"] = known(course_rule("pre_or_corequisites") != "", in_cat)
    senior = course_rule("standing") != ""
    o["rule_needs_senior"] = known(senior, in_cat)
    o["rule_below_standing"] = known(senior & (level < 4), in_cat & level.notna())

    # a prerequisite requested in the same term has not been completed yet
    r = requests[["term_code", "student", "course"]].copy()
    taken = (
        r.assign(c=r["course"].map(_norm_course)).groupby(["term_code", "student"])["c"].apply(set)
    )
    needs = prereq.map(lambda s: set(re.findall(r"[A-Z]{4} \d{3}[A-Z]?", s)))
    own = [
        bool(n & taken.get((t, s), set()))
        for n, t, s in zip(needs, o["term_code"], o["student"], strict=True)
    ]
    o["rule_requested_own_prerequisite"] = known(own, in_cat)
    o["rule_violations"] = o["rule_below_standing"].fillna(0) + o[
        "rule_requested_own_prerequisite"
    ].fillna(0)

    key = major + "|" + c
    prog = programs.assign(key=programs["major"] + "|" + programs["course"])
    required = prog[prog["role"] == "required"].drop_duplicates("key").set_index("key")
    o["rule_counts_for_major"] = known(key.isin(set(prog["key"])), known_major)
    o["rule_required_for_major"] = known(key.isin(required.index), known_major)
    plan_year = key.map(required["curriculum_year"]).astype(float)
    o["rule_plan_year_gap"] = level.clip(upper=4) - plan_year
    o["rule_focus_area"] = known(
        key.isin(set(prog.loc[prog["role"] == "focus_area", "key"])), known_major
    )
    return o


def relative_features(opts: pd.DataFrame, requests: pd.DataFrame) -> pd.DataFrame:
    o = opts.copy()
    listed = ~o["is_new_section_option"].astype(bool)
    g = o[listed].groupby("request_id")

    def num(col):
        return pd.to_numeric(o.loc[listed, col], errors="coerce")

    def scaled_rank(values):
        """0 = lowest .. 1 = highest among the request's listed sections, the same scale whatever
        the number of sections; tied sections share the middle of their ranks (all tied = 0.5);
        blank for a single section (nothing to compare) or an unknown value."""
        grp = values.groupby(o.loc[listed, "request_id"])
        n = grp.transform("count")
        return (grp.rank(method="average") - 1) / (n - 1).where(n > 1)

    o["time_rank"] = scaled_rank(num("start_minute"))
    per_seat = num("earlier_requests_for_section") / num("capacity").clip(lower=1)
    o["fill_rank"] = scaled_rank(per_seat)
    cap = num("capacity")
    o["capacity_rel"] = cap / g["capacity"].transform(
        lambda s: pd.to_numeric(s, errors="coerce").mean()
    )
    # rank among all of the term's form requests (not only the labelled rows that survive, which
    # would make the rank depend on outcomes)
    h = pd.to_numeric(requests["hours_since_form_open"], errors="coerce")
    rank = h.groupby(requests["term_code"]).rank(pct=True)
    o["submit_rank"] = o["request_id"].map(pd.Series(rank.to_numpy(), index=requests["request_id"]))

    r = requests[["term_code", "course"]].assign(c=lambda d: d["course"].map(_norm_course))
    n_req = r.groupby(["term_code", "c"]).size()
    key = list(zip(o["term_code"], o["course"].map(_norm_course), strict=True))
    seats = pd.to_numeric(o["course_seats_published"], errors="coerce").clip(lower=1)
    o["course_total_requests_per_seat"] = n_req.reindex(key).to_numpy() / seats
    return o


def build_features(opts: pd.DataFrame, requests: pd.DataFrame) -> pd.DataFrame:
    """Return opts with every feature column present and correctly typed."""
    every = set(FEATURES) | set(TRANSFER_FEATURES) | set(RULES)
    assert not (every & LEAKAGE_COLS), "a post-decision column is listed as a feature"
    o = rule_features(graph_features(opts, requests), requests)
    o = relative_features(o, requests)
    for c in CATEGORICAL:
        o[c] = o[c].astype(str).fillna("NA").replace({"nan": "NA"})
    for c in BOOLEAN:
        o[c] = o[c].astype(str).str.lower().map({"true": 1.0, "false": 0.0}).astype(float)
    for c in NUMERIC + GRAPH + RULES + RELATIVE + RELATIVE_GRAPH:
        o[c] = pd.to_numeric(o[c], errors="coerce").astype(float)
    return o

"""Feature matrix for (request, option) rows, including the graph-derived features (SCRUM-35).

Leakage rule (SCRUM-8): only information known when the request arrived. Post-decision columns
(enrollment, labels, label provenance) are never features; build_features asserts it.
"""

from __future__ import annotations

import re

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
FEATURES = CATEGORICAL + BOOLEAN + NUMERIC + GRAPH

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
    "coreq_pair_requested": "1 if the student also requested the paired course this term (lecture <-> its lab, EECE 230 <-> EECE 290)",
}

_PAIRS = {("EECE 230", "EECE 290")}


def _norm_course(c: str) -> str:
    return re.sub(r"\s+", " ", str(c).upper().split("/")[0]).strip()


def _paired(c: str) -> set[str]:
    c = _norm_course(c)
    out = {c[:-1]} if c.endswith("L") else {c + "L"}
    for a, b in _PAIRS:
        if c == a:
            out.add(b)
        if c == b:
            out.add(a)
    return out


def graph_features(opts: pd.DataFrame, requests: pd.DataFrame) -> pd.DataFrame:
    o = opts.copy()
    is_new = o["is_new_section_option"].astype(bool)
    clash = pd.to_numeric(o["clash_minutes"], errors="coerce")
    o["opt_clash_free"] = np.where(is_new, np.nan, (clash.fillna(0) == 0).astype(float))
    g = o.groupby("request_id")
    o["n_existing_options"] = g["is_new_section_option"].transform(
        lambda s: (~s.astype(bool)).sum()
    )
    o["n_clash_free_options"] = g["opt_clash_free"].transform(lambda s: np.nansum(s))
    o["n_clash_free_alternatives"] = o["n_clash_free_options"] - o["opt_clash_free"].fillna(0)
    o["is_only_clash_free"] = (
        (o["opt_clash_free"] == 1) & (o["n_clash_free_options"] == 1)
    ).astype(float)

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
        pair[rid] = float(bool(_paired(c) & taken.get((t, s), set())))
    o["coreq_pair_requested"] = o["request_id"].map(pair)
    return o


def build_features(opts: pd.DataFrame, requests: pd.DataFrame) -> pd.DataFrame:
    """Return opts with every feature column present and correctly typed."""
    assert not (set(FEATURES) & LEAKAGE_COLS), "a post-decision column is listed as a feature"
    o = graph_features(opts, requests)
    for c in CATEGORICAL:
        o[c] = o[c].astype(str).fillna("NA").replace({"nan": "NA"})
    for c in BOOLEAN:
        o[c] = o[c].astype(str).str.lower().map({"true": 1.0, "false": 0.0}).astype(float)
    for c in NUMERIC + GRAPH:
        o[c] = pd.to_numeric(o[c], errors="coerce").astype(float)
    return o

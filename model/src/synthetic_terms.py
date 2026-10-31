"""A separate schedule-aware synthetic suite; no private input files are read.

    python -m src.synthetic_terms --out data/synthetic/terms

Ten pretraining terms and three held-out synthetic evaluation terms, 600 requests each.
These scenarios are invented and do not replace real-term evaluation or AUB policy.
The legacy 3,200-request augmentation remains available through src.synthetic.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.synthetic import generate

TRAIN_TERMS = tuple(f"SYN-PRETRAIN-{i:02d}" for i in range(1, 11))
EVALUATION_TERMS = tuple(f"SYN-EVAL-{i:02d}" for i in range(1, 4))
REQUESTS_PER_TERM = 600
TAG = {"data_source": "synthetic", "provenance": "invented_scenario"}


def overlap(a, b) -> int:
    """Weekly overlapping minutes for two timed meetings."""
    return max(0, min(a[2], b[2]) - max(a[1], b[1])) * len(set(a[0]) & set(b[0]))


def _term(term: str, number: int, seed: int) -> dict[str, pd.DataFrame]:
    split = "train" if term in TRAIN_TERMS else "evaluation"
    rng = np.random.default_rng(seed + number * 1009)
    opts, req = generate("train", seed + number * 1009,
                         request_count=REQUESTS_PER_TERM, term_codes=(term,))
    # Every identifier is disjoint from both real data and the legacy synthetic generator.
    rid = {r: f"{term}-R{i:04d}" for i, r in enumerate(req.request_id, 1)}
    sid = {s: f"{term}-S{i:04d}" for i, s in enumerate(req.student.unique(), 1)}
    physical = opts[opts.candidate_crn.ne("NEW")].drop_duplicates("candidate_crn").copy()
    crns = {c: 90_000_000 + number * 1000 + i for i, c in enumerate(physical.candidate_crn, 1)}
    for df in (opts, req):
        df["request_id"] = df.request_id.map(rid)
        df["student"] = df.student.map(sid)
        df["synthetic_split"] = split
        df["term_type"] = "fall" if number % 2 else "spring"
    opts["candidate_crn"] = opts.candidate_crn.map(lambda c: crns.get(c, "NEW"))
    physical["crn"] = physical.candidate_crn.map(crns)
    physical["days"] = physical.apply(
        lambda r: "".join(d for d in "MTWRF" if r[f"day_{d}"] == 1), axis=1
    )
    physical["room"] = [f"SYN-ROOM-{i:03d}" for i in range(len(physical))]
    physical["instructor"] = [f"SYN-INSTRUCTOR-{i:03d}" for i in range(len(physical))]
    physical["end_minute"] = physical.start_minute + physical.duration
    # Demand varies through background registrations, not labels or future enrollments.
    background_count = 40 + (number % 5) * 70
    physical["capacity"] = 55 + number % 3 * 5
    physical["room_capacity"] = physical.capacity + 10
    physical["room_slack"] = 10
    physical["credits"] = 3
    physical["term_code"] = term
    section_cols = ["term_code", "crn", "course", "section", "days", "start_minute",
                    "end_minute", "duration", "room", "capacity", "room_capacity",
                    "room_slack", "instructor", "credits"]
    sections = physical[section_cols].reset_index(drop=True)
    sections["course_level"] = sections.course.str.extract(r"(\d+)")[0].astype(int)
    sections["sections_of_course"] = 3
    sections["cross_listed_as"] = None
    sections["is_lab_course"] = False
    by_crn = sections.set_index("crn")
    requested = req.groupby("student").course.apply(set).to_dict()
    schedules = []
    students = list(req.student.unique()) + [
        f"{term}-BACKGROUND-{i:04d}" for i in range(background_count)
    ]
    # Four courses per complete weekly schedule, no clashes and no duplicate course.
    for student in students:
        held, courses = [], set()
        for idx in rng.permutation(len(sections)):
            s = sections.iloc[idx]
            meet = (s.days, s.start_minute, s.end_minute)
            if s.course in requested.get(student, set()) | courses:
                continue
            if any(overlap(meet, m) for m in held):
                continue
            schedules.append({"term_code": term, "student": student, "crn": int(s.crn),
                              "course": s.course, "days": s.days,
                              "start_minute": int(s.start_minute),
                              "end_minute": int(s.end_minute), "room": s.room})
            held.append(meet)
            courses.add(s.course)
            if len(held) == 4:
                break
        if len(held) != 4:
            raise RuntimeError(f"Could not construct a full schedule for {student}")
    schedules = pd.DataFrame(schedules)
    opening = pd.Timestamp("2030-01-01") + pd.Timedelta(days=number * 150)
    history = []
    for i, s in enumerate(schedules.itertuples(index=False)):
        # Some genuine synthetic add/drop pairs, completed before form opening.
        if i % 11 == 0:
            alternatives = sections[(sections.course == s.course) & (sections.crn != s.crn)]
            old = int(alternatives.iloc[0].crn)
            for action, day in (("add", 14), ("drop", 8)):
                history.append({"term_code": term, "student": s.student, "crn": old,
                                "course": s.course, "action": action,
                                "activity_date": opening - pd.Timedelta(days=day)})
        history.append({"term_code": term, "student": s.student, "crn": s.crn,
                        "course": s.course, "action": "add",
                        "activity_date": opening - pd.Timedelta(days=7)})
    history = pd.DataFrame(history).sort_values(["activity_date", "student", "crn"])
    enrolled = schedules.crn.value_counts()
    seats = sections[["term_code", "crn", "capacity"]].copy()
    seats["date"] = opening
    seats["enrolled"] = seats.crn.map(enrolled).fillna(0).astype(int)
    # Keep request-time and post-decision fields separate, just like the real schema.
    sections["enrollment_at_request"] = sections.crn.map(enrolled).fillna(0).astype(int)
    sections["enrollment_post_decision"] = np.nan
    meets = schedules.groupby("student").apply(
        lambda g: list(zip(g.days, g.start_minute, g.end_minute, strict=True)),
        include_groups=False,
    ).to_dict()
    opts["days"] = opts.candidate_crn.map(by_crn.days).fillna("")
    for col in ("capacity", "room_capacity", "room_slack", "instructor"):
        opts[col] = opts.candidate_crn.map(by_crn[col])
    opts["clash_minutes"] = [
        sum(overlap((o.days, o.start_minute, o.start_minute + o.duration), m)
            for m in meets[o.student]) if o.candidate_crn != "NEW" else 0
        for o in opts.itertuples(index=False)
    ]
    req_info = opts.drop_duplicates("request_id").set_index("request_id")
    req["hours_since_form_open"] = req.request_id.map(req_info.hours_since_form_open)
    req["start_time"] = opening + pd.to_timedelta(req.hours_since_form_open, unit="h")
    req["requested_crn"] = req.request_id.map(
        opts[opts.is_requested_section.eq(1)].set_index("request_id").candidate_crn
    )
    for col in ("major", "class_level", "error_type", "has_petition", "requests_this_term"):
        req[col] = req.request_id.map(req_info[col])
    req["class_code"] = "E" + req.class_level.astype(str)
    req["form_opened_at"] = opening
    # Use the same normalized restriction codes as the real clean rows.
    req["error_type"] = req.error_type.replace({"prerequisite": "prereq"})
    opts["error_type"] = opts.error_type.replace({"prerequisite": "prereq"})
    req["major"] = req.major.replace({"EE": "ECE"})
    opts["major"] = opts.major.replace({"EE": "ECE"})
    opts["student_in_schedule_file"] = True
    opts["label_source"] = "synthetic_schedule_rule"
    opts["label_confidence"] = "synthetic"
    opts["train_default"] = True
    opts["option_id"] = opts.candidate_crn.astype(str)
    # Exact request-time occupancy and demand, never inferred from final schedules.
    opts["enrolled_at_request"] = opts.candidate_crn.map(enrolled)
    opts["free_seats_at_request"] = (opts.capacity - opts.enrolled_at_request).clip(lower=0)
    physical_mask = opts.candidate_crn.ne("NEW")
    opts.loc[physical_mask, "earlier_requests_for_section"] = opts[physical_mask].groupby(
        "candidate_crn"
    ).hours_since_form_open.transform(
        lambda h: np.searchsorted(np.sort(h.to_numpy()), h.to_numpy(), side="left")
    )
    opts.loc[physical_mask, "demand_pressure"] = (
        opts.loc[physical_mask, "earlier_requests_for_section"] + 1
    ) / opts.loc[physical_mask, "capacity"]
    groups = dict(tuple(opts.groupby("request_id", sort=False)))
    targets, decisions = {}, []
    for i, r in enumerate(req.sort_values(["start_time", "request_id"]).itertuples(index=False)):
        candidates = groups[r.request_id]
        existing = candidates[candidates.candidate_crn.ne("NEW")]
        fits = existing[existing.clash_minutes.eq(0) & existing.free_seats_at_request.ge(1)]
        if i % 19 == 0 or (fits.empty and i % 3 == 0):
            target, outcome = "NEW", "placed_new_section"
        elif fits.empty or i % 13 == 0:
            target, outcome = "REJECT", "rejected"
        else:
            preferred = fits[fits.is_requested_section.eq(1)]
            chosen = preferred.iloc[0] if len(preferred) else fits.iloc[0]
            target = str(chosen.candidate_crn)
            outcome = "placed_requested" if chosen.is_requested_section else "placed_alternative"
        targets[r.request_id] = (target, outcome)
        decisions.append({"request_id": r.request_id, "term_code": term, "student": r.student,
                          "course": r.course, "requested_crn": r.requested_crn,
                          "placed_crn": int(target) if target.isdigit() else np.nan,
                          "outcome": outcome, "train_default": True,
                          "label_source": "synthetic_schedule_rule", "label_confidence": "synthetic"})
    req["target_crn"] = req.request_id.map(lambda r: targets[r][0])
    req["outcome"] = req.request_id.map(lambda r: targets[r][1])
    req["label_source"] = "synthetic_schedule_rule"
    opts["label"] = [int(str(c) == targets[r][0])
                     for r, c in zip(opts.request_id, opts.candidate_crn, strict=True)]
    # The legacy harness expects strings for booleans on raw option rows.
    from capsis_model.features import BOOLEAN, build_features

    for col in BOOLEAN:
        opts[col] = opts[col].astype(bool)
    features = build_features(opts, req)
    meetings = sections[["term_code", "crn", "days", "start_minute", "end_minute", "room"]].copy()
    meetings["component"] = "lecture"
    # Booked slots only: gaps are free within this synthetic inventory; not a campus census.
    rooms = meetings.merge(sections[["crn", "room_capacity"]], on="crn").rename(
        columns={"room_capacity": "capacity"})
    rooms["in_use"] = True
    teaching = meetings.merge(sections[["crn", "instructor"]], on="crn")
    teaching["in_use"] = True
    for slots in (rooms, teaching):
        for source, target in (("start_minute", "start_time"), ("end_minute", "end_time")):
            slots[target] = slots[source].map(lambda n: f"{int(n) // 60:02d}:{int(n) % 60:02d}")
    result = {"options": opts, "requests": req, "sections": sections,
              "decisions": pd.DataFrame(decisions), "meetings": meetings,
              "enrollments": schedules[["term_code", "student", "crn", "course"]].copy(),
              "enrollment_meetings": schedules,
              "registration_history": history, "seat_snapshots": seats,
              "room_slots": rooms, "instructor_slots": teaching, "features": features}
    for df in result.values():
        for col, value in TAG.items():
            df[col] = value
        df["synthetic_split"] = split
    return result


def generate_suite(seed: int = 42) -> dict[str, pd.DataFrame]:
    """All thirteen terms. Splits have disjoint terms, students, requests and CRNs."""
    pieces = [_term(t, i, seed) for i, t in enumerate(TRAIN_TERMS + EVALUATION_TERMS, 1)]
    return {key: pd.concat([p[key] for p in pieces], ignore_index=True) for key in pieces[0]}


def term_folds():
    """Three separate synthetic-only evaluation folds, using pretraining terms exclusively."""
    return [(TRAIN_TERMS, (term,)) for term in EVALUATION_TERMS]


def write_suite(output_dir: str | Path, seed: int = 42) -> dict:
    tables = generate_suite(seed)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    from capsis_model.features import FEATURES, feature_set

    manifest = {"seed": seed, "data_source": "synthetic", "usage": "pretraining/stress tests only",
                "train_terms": TRAIN_TERMS, "evaluation_terms": EVALUATION_TERMS,
                "requests_per_term": REQUESTS_PER_TERM,
                "rows": {k: len(v) for k, v in tables.items()},
                "feature_sets": {"full": FEATURES,
                                 "transfer_catalogue": feature_set("transfer", True)[0]},
                "policy": "Invented scenarios, not confirmed AUB department policy",
                "schedules": "Four registered courses per student at form opening; static during requests",
                "labels": "Independent per-request scenarios, not a joint seat allocation ground truth"}
    for name, df in tables.items():
        df.to_csv(output / f"{name}.csv", index=False)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="data/synthetic/terms")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print(json.dumps(write_suite(args.out, args.seed), indent=2))


if __name__ == "__main__":
    main()

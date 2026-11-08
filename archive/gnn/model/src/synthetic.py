"""Deterministic graph-oriented synthetic CAP-SIS data.

This generator is for development/training augmentation only. It never reads real student
records and never generates the locked real test term.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

COURSES = (
    "EECE 210", "EECE 230", "EECE 310", "EECE 320", "EECE 330", "EECE 340",
    "EECE 350", "EECE 380", "EECE 410", "EECE 430", "EECE 450", "EECE 460",
)
MAJORS = ("CCE", "EE", "CSE")
ERRORS = ("capacity", "time_conflict", "section_closed", "prerequisite")
DAYS = ("MW", "TR", "MWF")
INSTRUCTORS = ("SYN-I1", "SYN-I2", "SYN-I3", "SYN-I4", "SYN-I5", "SYN-I6")

TRAIN_REQUESTS = 3200
VALIDATION_REQUESTS = 300
TRAIN_STUDENTS = 300
VALIDATION_STUDENTS = 100


def _section_id(term: str, course: str, section: int) -> str:
    return f"{term}-{course.replace(' ', '')}-S{section}"


def generate(
    split: str = "train", seed: int = 42, *,
    request_count: int | None = None, term_codes: tuple[str, ...] | None = None,
):
    """Return (options, requests) with repeated students/courses/sections for GNN message passing."""
    if split not in {"train", "validation"}:
        raise ValueError("synthetic split must be 'train' or 'validation'")

    n_requests = request_count if request_count is not None else (
        TRAIN_REQUESTS if split == "train" else VALIDATION_REQUESTS
    )
    if not isinstance(n_requests, int) or isinstance(n_requests, bool) or n_requests < 1:
        raise ValueError("request_count must be a positive integer")
    n_students = TRAIN_STUDENTS if split == "train" else VALIDATION_STUDENTS
    terms = ("SYN-TRAIN-A", "SYN-TRAIN-B") if split == "train" else ("SYN-VAL-A",)
    if term_codes is not None:
        if not term_codes or any(not t.startswith("SYN-") for t in term_codes):
            raise ValueError("term_codes must contain synthetic SYN- terms only")
        terms = term_codes
    prefix = "T" if split == "train" else "V"
    rng = np.random.default_rng(seed + (0 if split == "train" else 1000))

    request_rows = []
    option_rows = []

    # Stable section attributes: every request pointing to the same section sees the same
    # section node attributes. Request-time demand/clash features vary on the edges.
    section_info = {}
    for term_i, term in enumerate(terms):
        for ci, course in enumerate(COURSES):
            for section in (1, 2, 3):
                start = 540 + ((ci + section + term_i) % 6) * 90
                capacity = 18 + ((ci * 3 + section * 5) % 23)
                days = DAYS[(ci + section) % len(DAYS)]
                section_info[(term, course, section)] = {
                    "candidate_crn": _section_id(term, course, section),
                    "start_minute": start,
                    "duration": 75,
                    "capacity": capacity,
                    "room_capacity": capacity + 5,
                    "room_slack": 5,
                    "days": days,
                    "instructor": INSTRUCTORS[(ci + section) % len(INSTRUCTORS)],
                }

    for i in range(n_requests):
        rid = f"SYN-GNN-{prefix}-R{i + 1:05d}"
        # Each synthetic student makes several requests, creating useful student->request/course
        # connectivity instead of a near-disconnected graph.
        student_idx = i % n_students
        student = f"SYN-GNN-{prefix}-S{student_idx + 1:04d}"
        request_no = i // n_students
        term = terms[(student_idx + request_no) % len(terms)]
        course_idx = (student_idx * 5 + request_no * 3 + i // 17) % len(COURSES)
        course = COURSES[course_idx]
        requested_section = 1 + ((student_idx + request_no) % 3)
        requested_crn = _section_id(term, course, requested_section)

        class_level = 1 + (student_idx % 4)
        major = MAJORS[student_idx % len(MAJORS)]
        error_type = ERRORS[(i + student_idx) % len(ERRORS)]
        hours = float((i * 7 + student_idx * 3) % 120)
        demand_band = (course_idx + i // 25) % 5
        pressure = 0.65 + 0.35 * demand_band

        # Outcome depends on capacity pressure, clash pattern and seniority so the synthetic
        # labels contain learnable graph/context signal rather than pure random noise.
        score = (
            0.9 * (class_level == 4)
            + 0.45 * (class_level == 3)
            - 0.55 * (pressure > 1.35)
            - 0.35 * (error_type == "time_conflict")
            + rng.normal(0, 0.20)
        )
        if score < -0.35:
            outcome = "rejected"
            target = "REJECT"
        elif pressure > 1.55 and score < 0.35:
            outcome = "placed_new_section"
            target = "NEW"
        elif (i + student_idx) % 5 == 0:
            alt_section = 1 + (requested_section % 3)
            outcome = "placed_alternative"
            target = _section_id(term, course, alt_section)
        else:
            outcome = "placed_requested"
            target = requested_crn

        scenario = (
            "overload" if pressure > 1.35
            else "conflict" if error_type == "time_conflict"
            else "senior_priority" if class_level == 4
            else "normal"
        )

        request_rows.append({
            "request_id": rid,
            "term_code": term,
            "student": student,
            "course": course,
            "outcome": outcome,
            "label_source": "synthetic_gnn_rule",
            "label_confidence": "synthetic",
            "target_crn": target,
            "other_course": np.nan,
            "n_options": 4,
            "data_source": "synthetic",
            "synthetic_split": split,
            "synthetic_scenario": scenario,
        })

        for section in (1, 2, 3):
            sec = section_info[(term, course, section)]
            is_requested = section == requested_section
            # A student-specific timetable pattern creates shared conflict pressure without
            # making all alternatives identical.
            conflict = (
                ((student_idx + section + course_idx) % 7 == 0)
                or (error_type == "time_conflict" and section == requested_section)
            )
            clash_minutes = 75 if conflict else 0
            label = int(target == sec["candidate_crn"])
            days = sec["days"]
            option_rows.append({
                "request_id": rid,
                "term_code": term,
                "student": student,
                "candidate_crn": sec["candidate_crn"],
                "class_level": class_level,
                "course_level": int(course.split()[1]),
                "hours_since_form_open": hours,
                "requests_this_term": 1 + request_no,
                "section": section,
                "start_minute": sec["start_minute"],
                "duration": sec["duration"],
                "capacity": sec["capacity"],
                "room_capacity": sec["room_capacity"],
                "room_slack": sec["room_slack"],
                "sections_of_course": 3,
                "earlier_requests_for_section": int((i + section * 11) % 35),
                "demand_pressure": pressure,
                "clash_minutes": clash_minutes,
                "is_new_section_option": 0,
                "is_other_course_option": 0,
                "is_requested_section": int(is_requested),
                "has_petition": int((i + student_idx) % 9 == 0),
                "is_lab": int(course in {"EECE 230", "EECE 310"} and section == 3),
                "is_cross_listed": int(course in {"EECE 430", "EECE 450"} and section == 2),
                "has_student_note": int(i % 3 == 0),
                "note_time_conflict": int(error_type == "time_conflict"),
                "note_graduating": int(class_level == 4 and i % 2 == 0),
                "note_focus_area": int(course_idx >= 8 and i % 4 == 0),
                "day_M": int("M" in days),
                "day_T": int("T" in days),
                "day_W": int("W" in days),
                "day_R": int("R" in days),
                "day_F": int("F" in days),
                "major": major,
                "error_type": error_type,
                "term_type": "fall" if term.endswith("A") else "spring",
                "course": course,
                "instructor": sec["instructor"],
                "label": label,
                "data_source": "synthetic",
                "synthetic_split": split,
                "synthetic_scenario": scenario,
            })

        # NEW option retains request features but has no physical section node.
        option_rows.append({
            "request_id": rid,
            "term_code": term,
            "student": student,
            "candidate_crn": "NEW",
            "class_level": class_level,
            "course_level": int(course.split()[1]),
            "hours_since_form_open": hours,
            "requests_this_term": 1 + request_no,
            "section": np.nan,
            "start_minute": np.nan,
            "duration": np.nan,
            "capacity": np.nan,
            "room_capacity": np.nan,
            "room_slack": np.nan,
            "sections_of_course": 3,
            "earlier_requests_for_section": np.nan,
            "demand_pressure": pressure,
            "clash_minutes": 0,
            "is_new_section_option": 1,
            "is_other_course_option": 0,
            "is_requested_section": 0,
            "has_petition": int((i + student_idx) % 9 == 0),
            "is_lab": 0,
            "is_cross_listed": 0,
            "has_student_note": int(i % 3 == 0),
            "note_time_conflict": int(error_type == "time_conflict"),
            "note_graduating": int(class_level == 4 and i % 2 == 0),
            "note_focus_area": int(course_idx >= 8 and i % 4 == 0),
            "day_M": 0, "day_T": 0, "day_W": 0, "day_R": 0, "day_F": 0,
            "major": major,
            "error_type": error_type,
            "term_type": "fall" if term.endswith("A") else "spring",
            "course": course,
            "instructor": "NA",
            "label": int(target == "NEW"),
            "data_source": "synthetic",
            "synthetic_split": split,
            "synthetic_scenario": scenario,
        })

    return pd.DataFrame(option_rows), pd.DataFrame(request_rows)


def graph_stats(options: pd.DataFrame, requests: pd.DataFrame) -> dict:
    """Small connectivity summary used by tests and experiment reports."""
    physical = options[options.candidate_crn.ne("NEW")]
    section_degree = physical.groupby("candidate_crn").request_id.nunique()
    student_degree = requests.groupby("student").request_id.nunique()
    return {
        "requests": int(len(requests)),
        "students": int(requests.student.nunique()),
        "courses": int(requests.course.nunique()),
        "sections": int(physical.candidate_crn.nunique()),
        "mean_requests_per_student": float(student_degree.mean()),
        "mean_requests_per_section": float(section_degree.mean()),
        "min_requests_per_section": int(section_degree.min()),
    }


def write_csv(output_dir, seed: int = 42) -> None:
    """Optional export for inspection; model loading does not require committed generated CSVs."""
    from pathlib import Path

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    for split in ("train", "validation"):
        opt, req = generate(split, seed=seed)
        opt.to_csv(out / f"gnn_{split}_options.csv", index=False)
        req.to_csv(out / f"gnn_{split}_requests.csv", index=False)

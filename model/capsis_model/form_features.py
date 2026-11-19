"""Predeclared form-derived features: no outcomes, inventories or cohort statistics."""

import re

import numpy as np

BASE = ("major", "class_raw", "error_type")
NORMALIZED = ("major", "class_level_form", "error_type")
CONTEXT = NORMALIZED + ("course_level_form", "course_lab_suffix_form", "course_topic_suffix_form")
PROFILES = {
    "form-only": BASE,
    "form-normalized": NORMALIZED,
    "form-context": CONTEXT,
    "form-course": CONTEXT + ("requested_course_form",),
}


def reported_level(value):
    """Interpret the requested-term class explicitly stated on the form.

    E2 going to E3 means E3; Current E4 means E4. Unrecognized answers stay
    missing. This is a fixed text rule, not fitted to outcomes or registrations.
    """
    text = str(value).strip().upper()
    going = re.search(r"GOING TO\s*(E[1-4])", text)
    current = re.search(r"E[1-4]", text) if "CURRENT" in text else None
    code = going[1] if going else current[0] if current else text
    return {"E1": 1.0, "E2": 2.0, "E3": 3.0, "E4": 4.0, "GR": 5.0, "PHD": 6.0, "PH": 6.0}.get(
        code, np.nan
    )


def add_context(table):
    """Derive features independently for each request, preserving index/cohort."""
    out = table.copy()
    course = out.course.astype(str).str.upper().str.replace(r"\s+", " ", regex=True).str.strip()
    number = course.str.extract(r"\b([0-9]{3})([A-Z]*)$", expand=True)
    out["class_level_form"] = out.class_raw.map(reported_level)
    out["course_level_form"] = number[0].astype(float).floordiv(100).mul(100)
    known = number[0].notna()
    out["course_lab_suffix_form"] = number[1].eq("L").astype(float).where(known)
    out["course_topic_suffix_form"] = (
        (number[1].ne("") & number[1].ne("L")).astype(float).where(known)
    )
    out["requested_course_form"] = course
    return out

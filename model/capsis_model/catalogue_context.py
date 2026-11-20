"""Narrow catalogue relationships, separate from verified individual degree need."""

import re

import numpy as np
import pandas as pd

from .data import DEV_TERMS

DEPENDENCY = "catalogue_listed_prerequisite_for_required_course"
AVAILABILITY = "catalogue_dependency_recorded"
CATALOGUE_TERMS = frozenset({202610, 202620})  # available edition: 2025-26


def catalogue_context(table, rules, programs):
    """Add a relationship in the available parsed source, not actual student need.

    A positive means the requested course is mentioned in the prerequisite expression
    of a catalogue-required course of this major. OR alternatives may exist. Zero
    means no such reference in the parsed source; it is not a complete degree audit.
    Other editions, unknown majors and absent course rules remain missing.
    Only identifiers needed for this static lookup are accessed; outcomes, schedules,
    grades and department decisions do not participate.
    """
    if not table.index.is_unique or not table.term_code.isin(DEV_TERMS).all():
        raise ValueError("Catalogue context needs unique development requests only")
    if not rules.index.is_unique:
        raise ValueError("Catalogue course rules must be unique")
    if not {"prerequisites"} <= set(rules) or not {"major", "course", "role"} <= set(programs):
        raise ValueError("Incomplete catalogue relationship source")
    required = {
        major: set(rows.loc[rows.role.eq("required"), "course"])
        for major, rows in programs.groupby("major")
    }
    later_courses = {}
    for later, expression in rules.prerequisites.items():
        for prerequisite in re.findall(r"\b[A-Z]{3,4}\s+\d{3}[A-Z]?\b", str(expression)):
            later_courses.setdefault(prerequisite, set()).add(later)
    values = []
    for row in table[["term_code", "major", "course"]].itertuples(index=False):
        if (
            row.term_code not in CATALOGUE_TERMS
            or row.major not in required
            or row.course not in rules.index
        ):
            values.append(np.nan)
        else:
            values.append(float(bool(later_courses.get(row.course, set()) & required[row.major])))
    result = table.copy()
    result[DEPENDENCY] = pd.Series(values, index=table.index, dtype=float)
    result[AVAILABILITY] = result[DEPENDENCY].notna().astype(float)
    return result

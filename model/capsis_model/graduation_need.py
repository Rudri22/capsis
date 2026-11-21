"""Request-level graduation urgency, separate from elective preferences and outcomes."""

import pandas as pd

from .checklist_inputs import EVIDENCE_COLUMNS, evidence_template, merge_verified_evidence
from .data import DEV_TERMS

FEATURE = "course_needed_to_graduate_on_time"
CHECKLIST_EQUIVALENT = "missing_course_delays_graduation"


def graduation_need_template(table):
    """Blank source-linked review rows; no standing/catalogue-derived answers."""
    records = evidence_template(table[["student", "term_code", "course"]])
    records = records.loc[records.feature.eq(CHECKLIST_EQUIVALENT)].copy()
    records["feature"] = FEATURE
    return records.reset_index(drop=True)


def append_graduation_need(table, records=None):
    """Append one binary fact without changing any existing value or request order.

    1: not getting this course in the requested term would delay this student's
    planned graduation. 0: a dated department/degree record explicitly establishes
    no such need. Optional electives can have either value; a focus-area preference,
    E4 standing or a major-wide course list cannot supply the answer.

    Reuse the checklist validator's request identity, source type, binary value,
    explicit-timezone and recorded pre-cutoff checks. The caller/reviewer must
    authenticate those references and their historical availability; validation
    does not prove that a supplied cutoff or record is genuine.
    """
    if (not table.index.is_unique or table.index.isna().any()
            or not table.term_code.isin(DEV_TERMS).all()):
        raise ValueError("Graduation need requires unique development requests only")
    if table.student.isna().any() or table.course.isna().any():
        raise ValueError("Graduation need requires recorded request identity")
    if FEATURE in table:
        raise ValueError("Graduation-need field already exists; do not overwrite it")
    mapped = None
    if records is not None:
        if not set(EVIDENCE_COLUMNS) <= set(records):
            raise ValueError("Graduation-need evidence columns are incomplete")
        if not records.feature.eq(FEATURE).all():
            raise ValueError("Only the graduation-need feature is accepted here")
        mapped = records.copy()
        mapped["feature"] = CHECKLIST_EQUIVALENT
    identity = table[["student", "term_code", "course"]]
    verified, audit = merge_verified_evidence(identity, mapped)
    result = table.copy()
    result[FEATURE] = verified[CHECKLIST_EQUIVALENT]
    pd.testing.assert_frame_equal(result[table.columns], table)
    return result, {
        **audit,
        "yes": int(result[FEATURE].eq(1).sum()),
        "no": int(result[FEATURE].eq(0).sum()),
        "unknown": int(result[FEATURE].isna().sum()),
    }

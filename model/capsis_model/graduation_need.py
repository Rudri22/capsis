"""Request-level graduation urgency, separate from elective preferences and outcomes."""

import pandas as pd

from .checklist_inputs import (
    EVIDENCE_COLUMNS,
    _instant,
    evidence_template,
    merge_verified_evidence,
)
from .data import DEV_TERMS

FEATURE = "course_needed_to_graduate_on_time"
CHECKLIST_EQUIVALENT = "missing_course_delays_graduation"
CUTOFF_COLUMNS = (
    "request_id", "term_code", "student", "course", "prediction_cutoff",
    "cutoff_reference", "cutoff_verified_by",
)


def independent_cutoffs(table, cutoffs):
    """Bind separately frozen request cutoffs, never cutoffs taken from evidence.

    File callers must pin this table by an independently reviewed SHA-256. The
    verifier/reference metadata still needs human authentication. The broad year
    bound only rejects impossible term/year mismatches; it is not a form-close date.
    """
    if cutoffs is None:
        return {}
    if not set(CUTOFF_COLUMNS) <= set(cutoffs):
        raise ValueError("Independent cutoff columns are incomplete")
    if cutoffs.request_id.duplicated().any():
        raise ValueError("Duplicate independent request cutoff")
    bindings = {}
    for row in cutoffs.fillna("").itertuples(index=False):
        if row.request_id not in table.index:
            raise ValueError("Independent cutoff request is outside the development cohort")
        for name in ("term_code", "student", "course"):
            if str(getattr(row, name)) != str(table.at[row.request_id, name]):
                raise ValueError("Independent cutoff identity does not match its request")
        if not str(row.prediction_cutoff).strip():
            continue
        if not str(row.cutoff_reference).strip() or not str(row.cutoff_verified_by).strip():
            raise ValueError("Independent cutoff needs a source reference and verifier")
        cutoff = _instant(row.prediction_cutoff)
        ending_year = int(row.term_code) // 100
        if cutoff.year not in (ending_year - 1, ending_year):
            raise ValueError("Independent cutoff year conflicts with the historical term")
        bindings[row.request_id] = (cutoff, row.cutoff_reference)
    return bindings


def cutoff_template(table):
    """No dates are guessed; this separate artifact must be established and frozen."""
    result = table[["term_code", "student", "course"]].reset_index(names="request_id")
    for name in CUTOFF_COLUMNS[4:]:
        result[name] = ""
    return result[list(CUTOFF_COLUMNS)]


def graduation_need_template(table, cutoffs=None):
    """Blank facts with independently bound cutoff metadata when available."""
    records = evidence_template(table[["student", "term_code", "course"]])
    records = records.loc[records.feature.eq(CHECKLIST_EQUIVALENT)].copy()
    records["feature"] = FEATURE
    bindings = independent_cutoffs(table, cutoffs)
    for row in records.itertuples():
        if row.request_id in bindings:
            when, reference = bindings[row.request_id]
            records.at[row.Index, "prediction_cutoff"] = when.isoformat()
            records.at[row.Index, "cutoff_reference"] = reference
    return records.reset_index(drop=True)


def append_graduation_need(table, records=None, *, cutoffs=None):
    """Append one binary fact without changing any existing value or request order.

    1: not getting this course in the requested term would delay this student's
    planned graduation. 0: a dated department/degree record explicitly establishes
    no such need. Optional electives can have either value; a focus-area preference,
    E4 standing or a major-wide course list cannot supply the answer.

    Require an independently frozen cutoff for every accepted value, with matching
    request identity, cutoff instant and reference. Missing cutoffs keep facts
    unknown. Reuse the checklist validator for source and timestamp validation;
    a caller/reviewer must still authenticate the frozen references and records.
    """
    if (not table.index.is_unique or table.index.isna().any()
            or (table.index.astype(str).str.strip() == "").any()
            or not pd.to_numeric(table.term_code, errors="coerce").isin(DEV_TERMS).all()):
        raise ValueError("Graduation need requires unique development requests only")
    if (table.student.isna().any() or table.course.isna().any()
            or table.student.astype(str).str.strip().eq("").any()
            or table.course.astype(str).str.strip().eq("").any()):
        raise ValueError("Graduation need requires recorded request identity")
    if FEATURE in table:
        raise ValueError("Graduation-need field already exists; do not overwrite it")
    bindings = independent_cutoffs(table, cutoffs)
    mapped = None
    if records is not None:
        if not set(EVIDENCE_COLUMNS) <= set(records):
            raise ValueError("Graduation-need evidence columns are incomplete")
        if not records.feature.eq(FEATURE).all():
            raise ValueError("Only the graduation-need feature is accepted here")
        mapped = records.copy()
        mapped["feature"] = CHECKLIST_EQUIVALENT
    identity = table[["student", "term_code", "course"]]
    candidates, _ = merge_verified_evidence(identity, mapped)
    blocked = 0
    # Internally consistent evidence is a candidate only. A row cannot establish
    # its own cutoff; no candidate reaches the returned feature before this join.
    for request_id in candidates.index[candidates[CHECKLIST_EQUIVALENT].notna()]:
        if request_id not in bindings:
            candidates.at[request_id, CHECKLIST_EQUIVALENT] = float("nan")
            blocked += 1
            continue
        row = records.loc[records.request_id.eq(request_id)].iloc[0]
        cutoff, reference = bindings[request_id]
        if _instant(row.prediction_cutoff) != cutoff or row.cutoff_reference != reference:
            raise ValueError("Evidence cutoff conflicts with the independent frozen cutoff")
    result = table.copy()
    result[FEATURE] = candidates[CHECKLIST_EQUIVALENT]
    pd.testing.assert_frame_equal(result[table.columns], table)
    return result, {
        "accepted_records": int(result[FEATURE].notna().sum()),
        "independent_cutoff_requests": len(bindings),
        "blocked_missing_cutoff": blocked,
        "yes": int(result[FEATURE].eq(1).sum()),
        "no": int(result[FEATURE].eq(0).sum()),
        "unknown": int(result[FEATURE].isna().sum()),
    }


def evidence_selection_coverage(table, records=None):
    """Describe selection by term/outcome after labeling; never choose values."""
    diagnostics = table[["term_code", "decision"]].copy()
    submitted = []
    if records is not None:
        submitted = records.loc[records.value.fillna("").astype(str).str.strip().ne(""), "request_id"]
    diagnostics["submitted"] = diagnostics.index.isin(submitted)
    diagnostics["accepted"] = table[FEATURE].notna()
    diagnostics["yes"] = table[FEATURE].eq(1)
    diagnostics["no"] = table[FEATURE].eq(0)
    outputs = {}
    for name, columns in (("by_term", ["term_code"]), ("by_term_and_outcome", ["term_code", "decision"])):
        rows = []
        for values, group in diagnostics.groupby(columns, sort=True, dropna=False):
            values = values if isinstance(values, tuple) else (values,)
            total = len(group)
            row = dict(zip(columns, map(str, values), strict=True))
            row.update(requests=total, submitted_values=int(group.submitted.sum()),
                       accepted_values=int(group.accepted.sum()), yes=int(group.yes.sum()),
                       no=int(group.no.sum()), unknown=int((~group.accepted).sum()),
                       selection_rate=float(group.submitted.mean()), coverage_rate=float(group.accepted.mean()))
            rows.append(row)
        outputs[name] = pd.DataFrame(rows)
    return outputs

"""Checklist inputs with explicit evidence; unknown historical facts stay missing."""

import hashlib
import re
from pathlib import Path

import numpy as np
import pandas as pd

from .catalogue_context import AVAILABILITY, DEPENDENCY
from .data import DEV_TERMS

CHECKLIST_FIELDS = (
    "graduating_this_term",
    "course_required_for_graduation",
    "missing_course_delays_graduation",
    "course_required_for_major",
    "course_unlocks_later_courses",
    "missing_course_delays_progression",
    "repeating_course",
    "repeat_required_for_progression",
    "prerequisites_met",
    "major_restriction_met",
    "class_restriction_met",
    "relevant_exception_approved",
    "eligibility_verified",
    "graduation_need_verified",
    "request_is_section_change",
    "already_registered_in_course",
    "equivalent_course_available",
    "course_budget_available",
    "course_budget_remaining",
    "section_allows_additions",
    "schedule_verified",
    "requires_schedule_change",
)
REPORTED_FIELDS = (
    "reported_graduating_this_term",
    "reported_course_required_for_graduation",
    "reported_course_required_for_major",
    "reported_repeat_request",
)
EXTRA_FIELDS = CHECKLIST_FIELDS + REPORTED_FIELDS
EVIDENCE_COLUMNS = (
    "request_id",
    "term_code",
    "student",
    "course",
    "feature",
    "value",
    "source_kind",
    "source_reference",
    "source_as_of",
    "available_at",
    "prediction_cutoff",
    "cutoff_reference",
    "verified_by",
)
ARCHIVED_SOURCE_KINDS = {
    "staff_record",
    "registrar_record",
    "verified_request_snapshot",
    "approved_exception_record",
}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def evidence_template(requests):
    """One blank fact per request/feature; the template supplies no invented values."""
    records = []
    for row in requests.itertuples():
        for feature in CHECKLIST_FIELDS:
            records.append(
                dict(
                    request_id=row.Index,
                    term_code=int(row.term_code),
                    student=row.student,
                    course=row.course,
                    feature=feature,
                    **{c: "" for c in EVIDENCE_COLUMNS[5:]},
                )
            )
    return pd.DataFrame(records, columns=EVIDENCE_COLUMNS)


def _instant(text):
    value = str(text).strip()
    if not re.search(r"(?:Z|[+-]\d\d:\d\d)$", value, re.I):
        raise ValueError("Evidence times require an explicit timezone")
    result = pd.to_datetime(value, errors="coerce", utc=True)
    if pd.isna(result):
        raise ValueError("Invalid evidence timestamp")
    return result


def merge_verified_evidence(table, records):
    """Accept only identity-matched facts available by an evidenced prediction cutoff."""
    out = table.copy()
    for feature in CHECKLIST_FIELDS:
        out[feature] = np.nan
    if records is None or records.empty:
        return out, {"accepted_records": 0}
    if not set(EVIDENCE_COLUMNS) <= set(records):
        raise ValueError("Checklist evidence columns are incomplete")
    if not records.feature.isin(CHECKLIST_FIELDS).all():
        raise ValueError(
            "Only declared pre-decision features are allowed; labels and reason_* are forbidden"
        )
    if records.duplicated(["request_id", "feature"]).any():
        raise ValueError("Conflicting or duplicate request/feature evidence")
    accepted = 0
    for row in records.fillna("").itertuples(index=False):
        if row.request_id not in out.index:
            raise ValueError("Evidence contains a request outside the frozen development cohort")
        if int(row.term_code) not in DEV_TERMS:
            raise ValueError("Protected or undeclared evidence term")
        for field in ("term_code", "student", "course"):
            if str(getattr(row, field)) != str(out.at[row.request_id, field]):
                raise ValueError("Evidence identity does not match its request")
        if str(row.value).strip() == "":
            continue
        if row.source_kind not in ARCHIVED_SOURCE_KINDS:
            raise ValueError(
                "A checklist fact needs archived pre-decision evidence; student claims/final schedules are not verified facts"
            )
        if not all(
            str(getattr(row, field)).strip()
            for field in ("source_reference", "cutoff_reference", "verified_by")
        ):
            raise ValueError("A populated fact needs evidence, cutoff and verification references")
        source_at, available, cutoff = [
            _instant(getattr(row, field))
            for field in ("source_as_of", "available_at", "prediction_cutoff")
        ]
        if source_at > available or available > cutoff:
            raise ValueError("Post-cutoff or internally inconsistent checklist evidence")
        value = float(row.value)
        if not np.isfinite(value):
            raise ValueError("Checklist values must be finite when recorded")
        if row.feature == "course_budget_remaining":
            if value < 0 or value % 1:
                raise ValueError("An authorized course budget is a nonnegative whole-seat count")
        elif value not in (0.0, 1.0):
            raise ValueError("Checklist binary fields must be 0, 1 or blank")
        out.at[row.request_id, row.feature] = value
        accepted += 1
    return out, {"accepted_records": accepted}


def note_claims(note, term):
    """Conservative student claims; unmentioned/ambiguous facts remain unknown.

    'Undergraduate' or a course restricted to graduates is not a graduation claim.
    Self-reports never populate the separate verified checklist fields.
    """
    if term not in DEV_TERMS:
        raise ValueError("Note extraction is restricted to development terms")
    values = {name: np.nan for name in REPORTED_FIELDS}
    if note is None or pd.isna(note) or not str(note).strip():
        return values
    text = re.sub(r"[’‘\ufffd]", "'", str(note).lower())
    text = re.sub(r"\b(spring|fall)\s+\1\b", r"\1", text)
    if re.search(
        r"\b(?:not graduat(?:e|ing)|not going to graduate|won't graduate|do not graduate)\s+this\s+(?:term|semester)\b",
        text,
    ):
        values[REPORTED_FIELDS[0]] = 0.0
    elif re.search(
        r"\b(?:graduat(?:e|ing)\s+this\s+(?:term|semester)|this\s+is\s+my\s+(?:last|final)\s+(?:term|semester))\b",
        text,
    ):
        values[REPORTED_FIELDS[0]] = 1.0
    else:
        claimed_terms = set()
        for match in re.finditer(r"\b(spring|fall)\s+(\d{4})(?:\s*[-/]\s*(\d{2,4}))?\b", text):
            before = text[max(0, match.start() - 55) : match.start()]
            if not re.search(r"\bgraduat(?:e|ing|ion)\b", before):
                continue
            first, last = int(match[2]), match[3]
            end = (
                (int(str(first)[:2] + last) if len(last or "") == 2 else int(last))
                if last
                else None
            )
            if end is not None and end != first + 1:
                continue
            code = (
                ((end if end else first) * 100 + 20)
                if match[1] == "spring"
                else ((end if end else first + 1) * 100 + 10)
            )
            if code >= term:
                claimed_terms.add(code)
        if len(claimed_terms) == 1:
            values[REPORTED_FIELDS[0]] = float(next(iter(claimed_terms)) == term)
    subject = r"(?:this\s+(?:course|class)|[a-z]{3,4}\s*\d{3}[a-z]?)"
    if re.search(subject + r"\s+(?:is\s+)?not\s+(?:needed|required)\s+for\s+graduation\b", text):
        values[REPORTED_FIELDS[1]] = 0.0
    elif re.search(
        subject
        + r"\s+(?:(?:is\s+)?(?:needed|required|necessary)\s+for\s+graduation|(?:in\s+order\s+)?to\s+(?:be\s+able\s+to\s+)?graduate)\b",
        text,
    ):
        values[REPORTED_FIELDS[1]] = 1.0
    if re.search(r"\bnot\s+required\s+(?:for|in)\s+my\s+major\b", text):
        values[REPORTED_FIELDS[2]] = 0.0
    elif re.search(
        r"\brequired\s+(?:(?:course\s+)?(?:for|in)\s+my\s+major|major\s+course)\b|\bmajor\s+course\s+required\b|\brequired\s+to\s+take\s+this\s+major\s+course\b",
        text,
    ):
        values[REPORTED_FIELDS[2]] = 1.0
    if re.search(r"\bi\s+(?:am\s+not|will\s+not)\s+(?:repeat|repeating|retake|retaking)\b", text):
        values[REPORTED_FIELDS[3]] = 0.0
    elif re.search(
        r"\b(?:i(?:'m|\s+am)|i\s+want\s+to|i\s+would\s+like\s+to|i\s+am\s+considering)\s+(?:repeat|repeating|retake|retaking)\b",
        text,
    ):
        values[REPORTED_FIELDS[3]] = 1.0
    return values


def attach_master_claims(table, clean_requests, raw_root):
    """Read only configured development master sheets; never staff tabs or 202710 forms.

    Match using term/course/form plus both submission timestamps. Ambiguous or
    post-submission-modified rows remain unknown. No raw student ID or name is
    used or rehashed. A master export's original editing history is not certified.
    """
    import openpyxl

    out = table.copy()
    for name in REPORTED_FIELDS:
        out[name] = np.nan
    original = clean_requests.set_index("request_id")
    configs = [
        (
            202520,
            "Spring 2024-2025 registration - UG EECE courses all Levels(1-273).xlsx",
            "Sheet1 (2)",
            "courses",
        ),
        (202520, "Spring 2024-2025 registration - UG EECE Labs(1-64).xlsx", "Sheet1", "labs"),
        (202610, "Fall 2025-2026 registration - EECE courses_*(1-465)*.xlsx", "22.5.25", "courses"),
        (202610, "Fall 2025-2026 registration - EECE Labs_*(1-94).xlsx", "Sheet1", "labs"),
        (202620, "Spring 2025-2026 registration - EECE courses_*(1-246).xlsx", "Sheet1", "courses"),
        (202620, "Spring 2025-2026 registration - EECE Labs_*(1-79).xlsx", "Sheet", "labs"),
    ]
    raw, sources, missing = [], {}, []
    for term, pattern, sheet, form in configs:
        matches = sorted(Path(raw_root).glob(pattern))
        if not matches:
            missing.append(
                {"term": term, "form": form, "reason": "configured raw master not available"}
            )
            continue
        if len(matches) != 1:
            raise ValueError("Ambiguous raw master export; choose one dated source")
        path = matches[0]
        sources[str(path)] = sha256(path)
        workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
        if sheet not in workbook.sheetnames:
            workbook.close()
            raise ValueError("Configured master sheet is missing")
        iterator = workbook[sheet].iter_rows(values_only=True)
        header = None
        for row in iterator:
            if any(str(v).strip() == "ID number" for v in row):
                header = {str(v).strip(): i for i, v in enumerate(row) if v is not None}
                break
        if header is None or not {"Course no.", "Start time", "Completion time"} <= set(header):
            workbook.close()
            raise ValueError("Master sheet lacks form identity/timestamp fields")
        if "Notes" not in header:
            workbook.close()
            missing.append(
                {"term": term, "form": form, "reason": "student Notes question not present"}
            )
            continue
        for row in iterator:
            value = str(row[header["Course no."]] or "").upper()
            code = re.search(r"\b([A-Z]{3,4})\s*(\d{3}[A-Z]?)\b", value)
            if not code:
                continue
            start = pd.to_datetime(row[header["Start time"]], errors="coerce", utc=True)
            end = pd.to_datetime(row[header["Completion time"]], errors="coerce", utc=True)
            if pd.isna(start) or pd.isna(end) or end < start:
                continue
            modified = row[header["Last modified time"]] if "Last modified time" in header else None
            if modified is not None:
                timestamp = pd.to_datetime(modified, errors="coerce", utc=True)
                if pd.isna(timestamp) or timestamp > end:
                    continue
            raw.append(
                {
                    "term_code": term,
                    "course": code[1] + " " + code[2],
                    "form": form,
                    "start": start,
                    "completion": end,
                    "note": row[header["Notes"]],
                }
            )
        workbook.close()
    master = pd.DataFrame(raw)
    links = []
    if not master.empty:
        keys = ["term_code", "course", "form", "start", "completion"]
        master = master.loc[~master.duplicated(keys, keep=False)].copy()
        wanted = original.loc[
            out.index, ["term_code", "course", "form", "start_time", "completion_time"]
        ].copy()
        wanted["term_code"] = pd.to_numeric(wanted.term_code)
        wanted["start"] = pd.to_datetime(
            wanted.start_time, errors="coerce", utc=True, format="mixed"
        )
        wanted["completion"] = pd.to_datetime(
            wanted.completion_time, errors="coerce", utc=True, format="mixed"
        )
        wanted["request_id"] = wanted.index
        joined = wanted.merge(master, on=keys, how="left", validate="many_to_one")
        # Two distinct requests matching one source key are ambiguous as well.
        joined = joined.loc[~joined.duplicated(keys, keep=False)]
        for row in joined.itertuples(index=False):
            values = note_claims(row.note, int(row.term_code))
            for name, value in values.items():
                out.at[row.request_id, name] = value
            if any(pd.notna(v) for v in values.values()):
                links.append(
                    {
                        "request_id": row.request_id,
                        "source_kind": "student_master_reported_claim",
                        "source_form": row.form,
                        "source_completion": str(row.completion),
                        "note_text": str(row.note),
                    }
                )
    for name, before in sources.items():
        if sha256(name) != before:
            raise ValueError("Raw form changed during feature extraction")
    return (
        out,
        {
            "source_hashes": sources,
            "unavailable_questions": missing,
            "linked_nonempty_master_notes": len(links),
            "source_contract": "student master Notes only; original export editing history is not certified",
            "meaning": "conservative student self-reports; unmentioned facts unknown; not staff verification",
        },
        pd.DataFrame(links),
    )


def active_columns(training, baseline, augmented, fields=EXTRA_FIELDS):
    """Select extra usable columns from this training partition only."""
    if not set(fields) <= set(EXTRA_FIELDS) | {DEPENDENCY, AVAILABILITY}:
        raise ValueError("Undeclared extra predictors; labels/identifiers are forbidden")
    extra = (
        [c for c in fields if training[c].notna().any() and training[c].nunique(dropna=False) > 1]
        if augmented
        else []
    )
    return list(baseline) + extra

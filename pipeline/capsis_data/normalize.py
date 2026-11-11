"""Turn the many raw spellings found in the files into one canonical form."""

import re

import pandas as pd

_SPACES = re.compile(r"[\s   ]+")


def clean_text(value) -> str | None:
    """Strip every whitespace variant (including non-breaking spaces); empty -> None."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = _SPACES.sub(" ", str(value)).strip()
    return text or None


def student_id(value) -> str | None:
    """AUB IDs are 9 digits; Excel sometimes stores them as numbers (202312345.0)."""
    text = clean_text(value)
    if not text:
        return None
    text = re.sub(r"\.0+$", "", text)
    return text if re.fullmatch(r"\d{9}", text) else None


def crn(value) -> str | None:
    """A CRN is 5 digits. Returns None for blanks, typos (1138, 111424) and lists."""
    text = clean_text(value)
    if not text:
        return None
    text = re.sub(r"\.0+$", "", text).replace(" ", "")
    return text if re.fullmatch(r"\d{5}", text) else None


_COURSE = re.compile(r"\b([A-Za-z]{3,4})\s*-?\s*(\d{3})\s*([A-Za-z]?)\b")


def course(value) -> tuple[str | None, str | None]:
    """'EECE 798K / MECH 798M' -> ('EECE 798K', 'MECH 798M'); 'eece430' -> ('EECE 430', None).

    The first listing is canonical; a second listing is returned as the cross-listed code.
    """
    text = clean_text(value)
    if not text:
        return None, None
    codes = [f"{s.upper()} {n}{x.upper()}" for s, n, x in _COURSE.findall(text)]
    if not codes:
        # Bare number such as "430" (overrides store the subject separately).
        m = re.fullmatch(r"(\d{3})([A-Za-z]?)", text)
        return (f"EECE {m[1]}{m[2].upper()}", None) if m else (None, None)
    other = next((c for c in codes[1:] if c != codes[0]), None)
    return codes[0], other


def course_number(code: str | None) -> int | None:
    m = re.search(r"(\d{3})", code or "")
    return int(m[1]) if m else None


def is_lab_code(code: str | None) -> bool:
    return bool(code and re.search(r"\d{3}L$", code))


# Class codes. Spring forms ask for the current class ("E3"); fall forms ask for next
# year's ("E2 going to E3"), i.e. the class during the requested term. We store the class
# the student is in DURING the requested term, plus the raw answer.
_LEVEL = {"E1": 1, "E2": 2, "E3": 3, "E4": 4, "GR": 5, "PHD": 6, "PH": 6}


def class_code(value) -> tuple[str | None, int | None]:
    text = (clean_text(value) or "").upper()
    if not text:
        return None, None
    going = re.search(r"GOING TO\s*(E[1-4])", text)
    if going:
        code = going[1]
    elif "CURRENT" in text and (m := re.search(r"E[1-4]", text)):
        code = m[0]
    elif m := re.fullmatch(r"(E[1-4]|GR|PHD|PH)", text):
        code = "PhD" if m[1] in ("PHD", "PH") else m[1]
    else:
        return text, None
    return code, _LEVEL[code.upper()]


_ERROR = {
    "capacity": "capacity",
    "class restriction": "class",
    "pre-requisite and test score error": "prereq",
    "major restriction": "major",
}


def error_type(value) -> str | None:
    text = (clean_text(value) or "").lower()
    for key, code in _ERROR.items():
        if text.startswith(key[:8]):
            return code
    return None


def major(value) -> str | None:
    text = (clean_text(value) or "").upper()
    return text if text in {"CCE", "ECE", "CSE"} else (text or None)


# ---------------------------------------------------------------- times and days
DAY_ORDER = "MTWRFSU"


def days(value) -> str | None:
    """'M,W,F' / 'MWF' / 'T R' -> 'MWF' / 'TR' (R = Thursday)."""
    text = (clean_text(value) or "").upper()
    if not text or "TBA" in text:
        return None
    text = text.replace("TH", "R")
    found = {c for c in text if c in DAY_ORDER}
    return "".join(c for c in DAY_ORDER if c in found) or None


def _minutes(token: str) -> int | None:
    token = token.strip()
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", token) or re.fullmatch(r"(\d{1,2})(\d{2})", token)
    if not m:
        return None
    h, mm = int(m[1]), int(m[2])
    return h * 60 + mm if 0 <= h < 24 and 0 <= mm < 60 else None


def time_range(value) -> tuple[int | None, int | None]:
    """'9:00-9:50' or ' 14:00-15:15' -> minutes since midnight; 'TBA' -> (None, None)."""
    text = clean_text(value) or ""
    m = re.search(r"(\d{1,2}:?\d{2})\s*-\s*(\d{1,2}:?\d{2})", text)
    if not m:
        return None, None
    start, end = _minutes(m[1]), _minutes(m[2])
    # Classes run 7:00-21:00, so "3:30-5:15" is the afternoon written in 12-hour form.
    if start is not None and start < 7 * 60 and start >= 60:
        start += 12 * 60
        end = end + 12 * 60 if end is not None and end < 12 * 60 else end
    if start is not None and end is not None and end < start:  # "12:30-1:45"
        end += 12 * 60
    return start, end


def banner_time(value) -> int | None:
    """Student-schedule times are '930', '1400', or 930.0."""
    text = re.sub(r"\.0+$", "", clean_text(value) or "")
    return _minutes(text.zfill(4)) if re.fullmatch(r"\d{3,4}", text) else None


def first_int(value) -> tuple[int | None, bool]:
    """'37' -> (37, False); '37+5 42(+5 later)' -> (37, True: edited); 'TBA' -> (None, True)."""
    text = clean_text(value)
    if text is None:
        return None, False
    text = re.sub(r"\.0+$", "", text)
    if re.fullmatch(r"\d+", text):
        return int(text), False
    m = re.match(r"\s*(\d+)", text)
    return (int(m[1]) if m else None), True


def overlap_minutes(
    a: tuple[str | None, int | None, int | None], b: tuple[str | None, int | None, int | None]
) -> int:
    """Weekly minutes two meetings overlap. Back-to-back (end == start) is not a clash."""
    (da, sa, ea), (db, sb, eb) = a, b
    if not da or not db or None in (sa, ea, sb, eb):
        return 0
    shared = len(set(da) & set(db))
    return max(0, min(ea, eb) - max(sa, sb)) * shared

"""Decode staff free-text notes into a structured decision, then fill gaps from other sources.

Staff record decisions in whatever column is free in a tab ("Points - Type of restriction
error", "Feedback - Class", "Email sent", "Column1" ...), so every staff column of a request
is read and the texts are decoded together. The student's own "Notes" answer is NOT a staff
column and is never read here.

Decision statuses (aligned with the SCRUM-7 label definition):
  placed            seat granted; `crn` / `section` / `new_section` say where, if known
  rejected          request refused
  already_registered, duplicate, withdrawn (student no longer wants it), pending,
  seats_available   staff told the student seats were free (no placement by staff)
  no_decision       nothing decodable written
"""

import re
from dataclasses import dataclass, field

# Order matters: the first family that matches a text wins for that text.
_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("duplicate", re.compile(r"\bduplicat")),
    (
        "already_registered",
        re.compile(r"already\s*(reg|taking|took|has|in\b)|request denied\s*-\s*already"),
    ),
    (
        "withdrawn",
        re.compile(
            r"(doesn'?t|does not|won'?t|didn'?t)\s+want|not\s+interested|"
            r"wants? to drop .* instead|she doesn't want|he doesn't want"
        ),
    ),
    ("rejected", re.compile(r"\breject|\bdenied\b|\bclosed\b|no seats are av|not given|refus")),
    (
        "placed",
        re.compile(
            r"accom+odat|\bcap(acity)?\.?\s*(given|added|opened)|added\s*cap(acity)?|we added|"
            r"add(ed)? by id|"
            r"\bgive\b|\bgiven\b|\bgranted\b|opened new|new sec|registered in|register(ed)? him|"
            r"registered\b(?!\s*\d)|restriction\s*removed|remove(d)?\s*(the\s*)?(class|major)?\s*restriction|"
            r"\bdone\b|approved|new schedule set|shuffl|we took|\bplaced\b|change capacity"
        ),
    ),
    (
        "seats_available",
        re.compile(
            r"seats?\s*(already\s*)?(are\s*)?available|available\s*seats?|"
            r"places\s*(left|in)|informed .* available|can register in"
        ),
    ),
    (
        "pending",
        re.compile(
            r"pending|consent|\bcheck\b|will check|see later|\?\?|to be decided|tbd|"
            r"needs capacity|waiting"
        ),
    ),
]

_CRN = re.compile(r"(?<!\d)([12]\d{4})(?!\d)")
# "sec 3", "section 3", typos such as "secion 3", and "s3".
_SEC = re.compile(r"(?:\bsec\w*\.?\s*|\bs(?=\d))(\d{1,2})\b")
_NEW = re.compile(r"\bnew\s*sec|opened\s*(a\s*)?new|\bnew section")
_BARE_SEC = re.compile(r"^\s*(?:sec\w*\.?\s*)?(\d{1,2})\s*$")
_BARE_CRN = re.compile(r"^\s*(?:crn\s*)?([12]\d{4})\s*$")
_OPTIONS = re.compile(r"\d\s*(,|\bor\b|/|&)\s*\d")
_OTHER_COURSE = re.compile(r"\b(?:eece|ece|cmps|math|stat|phys|inde|engl|mech)\s*(\d{3})")

# A request can have several copies (repeat submissions, a row in two tabs); staff mark the extra
# copies "Duplicate" and write the real decision on one of them. So "duplicate" only wins when no
# copy carries a decision.
_RANK = {
    "rejected": 0,
    "placed": 1,
    "already_registered": 2,
    "withdrawn": 3,
    "seats_available": 4,
    "pending": 5,
    "duplicate": 6,
    "no_decision": 7,
}


@dataclass
class Decision:
    status: str = "no_decision"
    crn: str | None = None
    section: str | None = None
    new_section: bool = False
    other_course: bool = False  # note mentions a different course (schedule shuffled)
    conflict: bool = False  # texts disagree (e.g. one says rejected, another placed)
    evidence: list[str] = field(default_factory=list)  # which column(s) the decision came from


def decode_text(text: str, course_number: int | None = None) -> Decision:
    """Decode ONE staff text."""
    low = re.sub(r"\s+", " ", text.lower()).strip()
    d = Decision()
    for status, pattern in _PATTERNS:
        if pattern.search(low):
            d.status = status
            break
    bare = _BARE_SEC.match(low)
    if d.status == "no_decision" and bare and not _OPTIONS.search(low):
        # Lab tabs often hold just "sec 9" in a staff column: the section staff assigned.
        d.status, d.section = "placed", str(int(bare[1]))
    if d.status == "no_decision" and (bc := _BARE_CRN.match(low)):
        # A staff column holding only a CRN: the section staff placed the student in.
        d.status, d.crn = "placed", bc[1]
    if d.status in ("placed", "already_registered", "seats_available"):
        # Read the place from the text AFTER the decision verb when possible.
        tail = low
        m = re.search(
            r"accom+odat\w*|give\w*|given|registered in|capacity (given|added)( in)?|"
            r"added capacity in|we added capacity in|new sec",
            low,
        )
        if m:
            tail = low[m.start() :]
        if crns := _CRN.findall(tail) or _CRN.findall(low):
            d.crn = crns[0]
        if (s := _SEC.search(tail)) or (s := _SEC.search(low)):
            d.section = str(int(s[1]))
        d.new_section = bool(_NEW.search(low))
        mentioned = {int(n) for n in _OTHER_COURSE.findall(low)}
        if course_number is not None and mentioned - {course_number} and d.status == "placed":
            first = _OTHER_COURSE.search(tail)
            d.other_course = bool(first and int(first[1]) != course_number)
    return d


def decode(texts: list[tuple[str, str]], course_number: int | None = None) -> Decision:
    """Combine every staff text of one request into one decision.

    `texts` is [(column, text), ...]. The most decisive status wins (duplicate > already
    rejected > placed > already registered > withdrawn > seats available > pending > duplicate).
    A placement
    that names a section beats a placement that does not.
    """
    parts = [(col, decode_text(t, course_number)) for col, t in texts if t and t.strip()]
    parts = [(c, d) for c, d in parts if d.status != "no_decision"]
    if not parts:
        return Decision()
    statuses = {d.status for _, d in parts}
    best_rank = min(_RANK[s] for s in statuses)
    winners = [(c, d) for c, d in parts if _RANK[d.status] == best_rank]
    # Prefer the most specific: CRN > section > nothing.
    winners.sort(key=lambda cd: (cd[1].crn is None, cd[1].section is None))
    col, best = winners[0]
    out = Decision(
        status=best.status,
        crn=best.crn,
        section=best.section,
        new_section=any(d.new_section for _, d in winners),
        other_course=best.other_course,
        evidence=[c for c, _ in winners],
    )
    if best.status != "placed":
        # Fill a section from any placement-style text if the winning one lacks it.
        for _, d in winners:
            out.crn = out.crn or d.crn
            out.section = out.section or d.section
    out.conflict = {"placed", "rejected"} <= statuses
    return out

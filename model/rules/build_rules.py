"""Build structured course and program rules from the AUB 2025-26 catalogue.

    python rules/build_rules.py      # from model/; writes course_rules.csv and program_courses.csv

course_rules.csv, one row per course code (cross-listed codes get their own row):
    prerequisites         courses needed before: "A AND (B OR C)"
    pre_or_corequisites   courses needed before or in the same term, same format
    standing              "senior", "senior or graduate", or empty
    credit_exclusions     courses that cannot both count for credit
    other_conditions      anything that is not a course or standing (GPA, credits, approval)
    needs_review          1 when the sentence did not parse cleanly into the fields above

program_courses.csv, one row per (major, course, role):
    role                  required / focus_area / restricted_lab
    curriculum_term       term in the published study plan (I..XI; III, VI, IX are summers)
    curriculum_year       1-4 (year of the study plan the term belongs to)
    area                  focus area name, for focus_area rows
"""
import csv
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
COURSE = r"[A-Z]{4} ?\d{3}[A-Z]?"

# ---- Programs (catalogue 2025-26, department page msfea-diem.aspx) ----------------------
TERM_YEAR = {"I": 1, "II": 1, "III": 1, "IV": 2, "V": 2, "VI": 2, "VII": 3, "VIII": 3, "IX": 3,
             "X": 4, "XI": 4}
REQUIRED = {
    "CCE": {"I": "210", "II": "230 290", "IV": "310 310L 320 330 380", "V": "311 321 321L 340 350",
            "VII": "442", "VIII": "410L", "IX": "500", "X": "501", "XI": "502"},
    "CSE": {"I": "230", "II": "330", "IV": "331 332 320 351", "V": "338 334 321 321L",
            "VII": "455 490 432", "VIII": "430 430L", "IX": "500", "X": "501 435L", "XI": "502"},
    "ECE": {"I": "210", "II": "230 290", "IV": "310 310L 320 330 370", "V": "311 321 321L 340 380",
            "VIII": "410L", "IX": "500", "X": "501", "XI": "502"},
}
FOCUS = {
    "CCE": {"Applied Electromagnetics and RF Systems": "480 481 482 484 485 486 487 488",
            "Computer Hardware Systems": "412 420 421 422 423 425",
            "Communications and Networking": "440 444 446 451 454 455 491",
            "Software Systems": "331 332 334 338 430 432 433 437 438 439 490"},
    "ECE": {"Electromagnetics and RF Systems": "480 481 482 484 485 486 487 488",
            "Computer Hardware Systems": "412 420 421 422 423 425",
            "Power and Energy Systems": "471 473 474 476",
            "Control and Intelligence Systems": "460 461 463"},
    "CSE": {"Software Engineering": "433 437 438 636 499",
            "Systems and Networks": "420 421 422 425 439 451 454 503E 503F 651 499",
            "Cybersecurity": "503G 503J 635 641 655 657 798I 798J 499",
            "Theory and Algorithms": "635 636 641 642 499",
            "Artificial Intelligence and Data Science": "433 634 636 668 693 699 499"},
}
RESTRICTED_LABS = {"CCE": "412L 430L 431L 434L 435L 442L 451L 480L 655L",
                   "CSE": "451L 655L",
                   "ECE": "412L 460L 462L 470L 471L 473L 480L"}


def program_rows():
    rows = []
    for major, terms in REQUIRED.items():
        for term, codes in terms.items():
            rows += [dict(major=major, course=f"EECE {c}", role="required", curriculum_term=term,
                          curriculum_year=TERM_YEAR[term], area="") for c in codes.split()]
    for major, areas in FOCUS.items():
        for area, codes in areas.items():
            rows += [dict(major=major, course=f"EECE {c}", role="focus_area", curriculum_term="",
                          curriculum_year="", area=area) for c in codes.split()]
    for major, codes in RESTRICTED_LABS.items():
        rows += [dict(major=major, course=f"EECE {c}", role="restricted_lab", curriculum_term="",
                      curriculum_year="", area="") for c in codes.split()]
    return rows


# ---- Course rules (catalogue 2025-26, course page msfea-diemecec.aspx) --------------------
def _norm(code: str) -> str:
    code = code.upper().replace(" ", " ")
    return re.sub(r"^([A-Z]{4}) ?(\d)", r"\1 \2", code)


def _expand_slashes(text: str) -> str:
    """'EECE 230/231' -> 'EECE 230 or EECE 231'; 'STAT 230/233' -> 'STAT 230 or STAT 233'."""
    def repl(m):
        dept, first, rest = m.group(1), m.group(2), m.group(3)
        others = [f"{dept} {n}" for n in re.findall(r"/(\d{3}[A-Z]?)", rest)]
        return " or ".join([f"{dept} {first}", *others])
    return re.sub(r"\b([A-Z]{4}) ?(\d{3}[A-Z]?)((?:/\d{3}[A-Z]?)+)", repl, text)


def _clauses(text: str):
    """Split a requirement string into AND-groups of OR-alternatives (catalogue convention:
    'A or B and C' means (A or B) and C)."""
    text = _expand_slashes(text)
    groups, leftovers = [], []
    for part in re.split(r",\s*(?:and\s+)?|\s+and\s+", text):
        alts = [_norm(c) for c in re.findall(COURSE, part)]
        if alts:
            alts = list(dict.fromkeys(alts))
            groups.append(alts[0] if len(alts) == 1 else "(" + " OR ".join(alts) + ")")
        elif part.strip(" ."):
            leftovers.append(part.strip(" ."))
    return groups, leftovers


def parse_line(line: str) -> list[dict]:
    head, _, rules = line.partition("||")
    m = re.match(rf"^((?:{COURSE}|\d{{3}}[A-Z]?)(?:/(?:{COURSE}|\d{{3}}[A-Z]?))*)\s+(.*?)\s+(\d+) cr\.", head.strip())
    codes_raw, title, credits = m.group(1), m.group(2), int(m.group(3))
    codes, dept = [], None
    for c in codes_raw.split("/"):
        if re.match(r"^\d", c):
            c = f"{dept} {c}"
        dept = c[:4]
        codes.append(_norm(c))

    pre, co, standing, exclusions, other, review = [], [], "", [], [], False
    for sent in re.split(r"(?<=\.)\s+(?=[A-Z])", rules.strip()):
        s = sent.strip()
        if not s:
            continue
        if re.search(r"cannot (?:receive|get) credits?", s, re.I):
            exclusions += [_norm(c) for c in re.findall(COURSE, _expand_slashes(s)) if _norm(c) not in codes]
            continue
        if re.search(r"not considered equivalent|non- majors|for non-majors", s, re.I):
            other.append(s)
            continue
        if not re.search(r"requisite", s, re.I):
            continue
        if re.search(r";\s*or\s+prerequisite", s, re.I):  # two alternative routes (EECE 698)
            other.append(s)
            review = True
            continue
        if re.search(r"senior or graduate standing", s, re.I):
            standing = "senior or graduate"
        elif re.search(r"senior standing", s, re.I):
            standing = "senior"
        s = re.sub(r",?\s*senior(?: or graduate)? standing", "", s, flags=re.I)
        # "Prerequisites: X and Pre/corequisite(s): Y"  -> split the before / same-term parts
        body = re.sub(r"^\s*pre-?requisites?\s*:?", "", s, flags=re.I)
        split = re.split(r"\b(?:and\s+)?(?:pre\s*/\s*co-?requisites?|pre or co-?requisites?)\s*:?", body, flags=re.I)
        before, during = (split[0], split[1]) if len(split) > 1 else (body, "")
        if re.match(r"^\s*(pre\s*/\s*co|pre or co)", s, re.I):
            before, during = "", body.split(":", 1)[-1]
        for text, target in [(before, pre), (during, co)]:
            groups, left = _clauses(re.sub(r"\(.*?\)", "", text))
            target += groups
            left = [x for x in left if not re.fullmatch(r"(?i)(prerequisites?|pre-?requisite)", x)]
            if left:
                other.append(" and ".join(left))
                review = review or not re.search(r"credits|GPA|approval", " ".join(left), re.I)

    rows = []
    for code in codes:
        rows.append(dict(
            course=code, also_listed_as="; ".join(c for c in codes if c != code), title=title,
            credits=credits, prerequisites=" AND ".join(pre), pre_or_corequisites=" AND ".join(co),
            standing=standing, credit_exclusions="; ".join(dict.fromkeys(exclusions)),
            other_conditions=" | ".join(other), needs_review=int(review), catalogue_text=rules.strip(),
        ))
    return rows


def course_rows():
    rows = {}
    for line in (HERE / "catalog_2025_26.txt").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            for r in parse_line(line):
                rows.setdefault(r["course"], r)  # first listing wins (undergraduate before graduate)
    return list(rows.values())


def write(name, rows):
    with open(HERE / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{name}: {len(rows)} rows")


if __name__ == "__main__":
    write("course_rules.csv", course_rows())
    write("program_courses.csv", program_rows())

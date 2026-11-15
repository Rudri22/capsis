"""Load the clean tables written by the capsis_data pipeline and define the evaluation folds."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

# Chronological order of the terms the pipeline produces.
TERMS_ORDER = [202520, 202610, 202620, 202710]
TERM_NAMES = {
    202520: "Spring 2024-25",
    202610: "Fall 2025-26",
    202620: "Spring 2025-26",
    202710: "Fall 2026-27",
}
# Locked test term (SCRUM-10): used once, at the end, with --final. Fall 2026-27, the newest term,
# since 15 Nov 2026 (Karen): Spring 2025-26 had never been read and joins training, so the model
# trains on every term before the one it is tested on.
TEST_TERM = 202710
# Terms whose registration was still in progress when exported: scored, never used to claim results.
# Fall 2026-27 was one until its overrides were final (they run to 8 Sep 2026; Rudy).
PROVISIONAL_TERMS: set[int] = set()
DEV_TERMS = [t for t in TERMS_ORDER if t < TEST_TERM and t not in PROVISIONAL_TERMS]

NEW = "NEW"  # option id of "open a new section of this course"
REJECT = "REJECT"  # request-level choice when no option is selected


@dataclass
class Tables:
    options: pd.DataFrame
    decisions: pd.DataFrame
    requests: pd.DataFrame
    sections: pd.DataFrame


def load(clean_dir: str | Path) -> Tables:
    d = Path(clean_dir)
    opts = pd.read_csv(d / "options.csv", low_memory=False)
    dec = pd.read_csv(d / "decisions.csv")
    req = pd.read_csv(d / "requests.csv")
    sec = pd.read_csv(d / "sections.csv")
    for df in (opts, dec, req, sec):
        df["term_code"] = df["term_code"].astype(int)
    opts["option_id"] = option_ids(opts)
    return Tables(opts, dec, req, sec)


def option_ids(opts: pd.DataFrame) -> pd.Series:
    """Stable id per option: the CRN, or NEW for the new-section option."""
    crn = pd.to_numeric(opts["candidate_crn"], errors="coerce")
    oid = crn.astype("Int64").astype(str)
    return oid.where(~opts["is_new_section_option"].astype(bool), NEW)


def true_choice(dec: pd.DataFrame, opts: pd.DataFrame) -> pd.Series:
    """The option staff chose for every training request (index = request_id).

    REJECT for rejected requests; MISSING:<crn> when staff placed the student in a section the
    option generator did not list (an option-coverage gap, SCRUM-38) so no method can match it.
    """
    pos = (
        opts[opts["label"] == 1].drop_duplicates("request_id").set_index("request_id")["option_id"]
    )
    out = {}
    for _, r in dec[dec["train_default"]].iterrows():
        if r["outcome"] == "rejected":
            out[r["request_id"]] = REJECT
        elif r["request_id"] in pos.index:
            out[r["request_id"]] = pos[r["request_id"]]
        else:
            crn = r.get("placed_crn")
            out[r["request_id"]] = f"MISSING:{int(crn) if pd.notna(crn) else 'NA'}"
    return pd.Series(out, name="true_choice")


def folds(include_final: bool = False):
    """Evaluation folds as (name, train_terms, eval_terms, kind).

    dev-forward: train on the earliest development term, evaluate on the next (time order kept).
    dev-backward: the reverse, for a second, noisier estimate (leave-one-term-out over 2 terms).
    final: train on all development terms, evaluate on the locked test term (only with --final).
    provisional: train on everything before 202710, score the in-progress term (diagnostic only).
    """
    f = []
    for t in DEV_TERMS:
        train = [x for x in DEV_TERMS if x != t]
        kind = "dev-forward" if all(x < t for x in train) else "dev-backward"
        f.append((f"{kind}: train {'+'.join(map(str, train))} -> {t}", train, [t], kind))
    f.append(
        (
            "dev-crossfit: 5-fold by student over " + "+".join(map(str, DEV_TERMS)),
            DEV_TERMS,
            DEV_TERMS,
            "dev-crossfit",
        )
    )
    if include_final:
        f.append(
            (
                f"final: train {'+'.join(map(str, DEV_TERMS))} -> {TEST_TERM}",
                DEV_TERMS,
                [TEST_TERM],
                "final",
            )
        )
        for term in sorted(PROVISIONAL_TERMS):
            f.append(
                (
                    f"provisional: train {'+'.join(map(str, DEV_TERMS + [TEST_TERM]))} -> {term}",
                    DEV_TERMS + [TEST_TERM],
                    [term],
                    "provisional",
                )
            )
    return f


def _crn(s: pd.Series) -> pd.Series:
    return s.astype(str).str.replace(r"\.0$", "", regex=True).str.strip()


# Treated as real although only students typed them (Karen, 14 Nov 2026): EECE 451L section 4 in
# Spring 2024-25 sits between sections 3 and 5 and a student was placed there.
ASSUMED_SECTIONS = {(202520, "21189")}

# Typed CRNs traced to the section the student meant (Karen, 15 Nov 2026), each from evidence other
# than where staff placed the student. request_id: (typed, meant).
TYPED_CRN_FIXES = {
    # this student starts CRNs with "11": EECE 421 21172 typed 11272, so 350 21157 typed 11257
    "202520-0002": ("11257", "21157"),
    # last year's EECE 380 section 1 (Fall 2024-25 CRN on Banner, MWF 10:00) = this year's section 1
    "202610-0132": ("11294", "11370"),
    # the EECE 321L lab's CRN; one digit off the only lecture CRN that close (section 1)
    "202520-0174": ("21140", "21130"),
}

# Rows added at the end of the Spring 2024-25 list (no submission time) that name no section, or
# only a day: the student asked for the course, any section (Karen, 15 Nov 2026). A placement in a
# listed section that matches (any, or one meeting that day) is the request granted as asked.
# request_id: day letter, or None for any section. The asked-section inputs stay blank: no single
# section was asked for. ("TR" rows were not placed in an existing TR section; 0264 named three.)
ANY_SECTION_REQUESTS = {
    "202520-0261": None, "202520-0266": None, "202520-0263": "F",
    # several sections named: a placement in one of them is the request granted as asked
    "202520-0264": ["21140", "21142", "21146"],  # placed in none of them: stays another section
    "202620-0329": ["21224", "21225"],  # "3 or 4" (EECE 321 sections 3 and 4)
    "202620-0330": ["21212", "21214"],  # two EECE 290 CRNs
}
# Besides this list, every row staff typed in (staff_added) that names no section is "any section"
# (evaluate.make_frame), the rule behind 0261 and 0266, so it holds for every term (15 Nov 2026).

# Requests whose answer points to several sections instead of one (Karen, 15 Nov 2026): an asked-
# section input is filled when it is the same for every section the answer can mean, else it stays
# blank. request_id: ("days", letters) = the listed sections meeting on exactly those days,
# ("days_has", letter) = the listed sections meeting that day, ("crns", [...]), ("any", None).
ASKED_AMONG = {
    **{rid: ("days", "TR") for rid in ("202520-0265", "202520-0267", "202520-0268", "202520-0269",
                                        "202520-0271", "202520-0275")},
    "202520-0263": ("days_has", "F"),
    "202520-0264": ("crns", ["21140", "21142", "21146"]),
    "202520-0261": ("any", None),
    "202520-0266": ("any", None),
    "202620-0329": ("crns", ["21224", "21225"]),
    "202620-0330": ("crns", ["21212", "21214"]),
}


def form_only_sections(sections: pd.DataFrame) -> set[tuple[int, str]]:
    """(term_code, crn) of 'sections' that exist only because a student typed the CRN on the form:
    not in the department's schedule and no other source (none of them is in RESIS either). Most
    are typos (a Fall-style 11xxx number in Spring). ASSUMED_SECTIONS are kept."""
    if not {"listed_in_schedule", "unlisted_sources"} <= set(sections.columns):
        return set()
    listed = sections["listed_in_schedule"].astype(str).str.lower().eq("true")
    only_form = sections["unlisted_sources"].astype(str).str.strip().eq("request")
    s = sections[~listed & only_form]
    return {(int(t), c) for t, c in zip(s["term_code"], _crn(s["crn"]), strict=True)} - ASSUMED_SECTIONS


def typo_corrections(sections: pd.DataFrame, ghosts: set[tuple[int, str]]) -> dict:
    """{(term_code, typed crn): real crn} for form-only CRNs of a course that had exactly one real
    section that term: the student can only have meant that section (EECE 481 11203 -> 21203)."""
    if not ghosts:
        return {}
    listed = sections["listed_in_schedule"].astype(str).str.lower().eq("true")
    real = sections[listed].assign(crn=lambda d: _crn(d["crn"]))
    real = real.groupby(["term_code", "course"])["crn"].apply(lambda s: sorted(set(s)))
    course = sections.assign(crn=_crn(sections["crn"])).drop_duplicates(["term_code", "crn"])
    course = course.set_index(["term_code", "crn"])["course"]
    out = {}
    for term, crn in ghosts:
        options = real.get((term, course.get((term, crn))), [])
        if len(options) == 1:
            out[(term, crn)] = options[0]
    return out


def staff_opened_sections(decisions: pd.DataFrame, requests: pd.DataFrame) -> set[tuple[int, str]]:
    """(term_code, crn) of sections that did not exist at form close: the section a new-section
    decision placed students in, unless some student asked for that CRN on the form that term
    (then it was already listed). They appear in the final schedule, so without this they show up
    as ordinary listed options and leak the decision into every option-derived input. Removing
    them restores the form-close section list, like the department's final-minus-granted rule."""
    new = decisions[decisions["outcome"].eq("placed_new_section")]
    opened = {(int(t), c) for t, c in zip(new["term_code"], _crn(new["placed_crn"]), strict=True)
              if c and c not in ("nan", "None", "<NA>")}
    asked = {(int(t), c) for t, c in zip(requests["term_code"], _crn(requests["requested_crn"]),
                                         strict=True)}
    return opened - asked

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
# Locked test term (SCRUM-10): used once, at the end, with --final.
TEST_TERM = 202620
# Terms whose registration was still in progress when exported: scored, never used to claim results.
PROVISIONAL_TERMS = {202710}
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
        f.append(
            (
                f"provisional: train {'+'.join(map(str, DEV_TERMS + [TEST_TERM]))} -> 202710",
                DEV_TERMS + [TEST_TERM],
                [202710],
                "provisional",
            )
        )
    return f


def _crn(s: pd.Series) -> pd.Series:
    return s.astype(str).str.replace(r"\.0$", "", regex=True).str.strip()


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

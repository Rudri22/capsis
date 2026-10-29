"""Load the CAP-SIS clean tables into model-ready frames.

This is the one place that decides which requests are labelled, which columns are features
and how terms are split, so the gradient-boosted baseline and the GNN see exactly the same data.

    python -m src.data      # prints a summary of every split
"""
import re
from dataclasses import dataclass
from functools import cache

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

from src import config

NEW = "NEW"          # candidate_crn of the "open a new section" option
OTHER = "OTHER"      # candidate_crn of the "send the student to another course" option
REJECT = "REJECT"    # target of a rejected request (no option is chosen)
OUTCOMES = ("placed_requested", "placed_alternative", "placed_new_section", "placed_other_course", "rejected")
DAYS = "MTWRF"

# ---- Features (columns of options.csv) --------------------------------------
# Section columns are NaN on the NEW and OTHER options, which have no section.
NUMERIC = [
    "class_level", "course_level", "hours_since_form_open", "requests_this_term",
    "section", "start_minute", "duration", "capacity", "room_capacity", "room_slack",
    "sections_of_course", "earlier_requests_for_section", "demand_pressure",
    "clash_minutes",  # overlap with the student's other courses (final schedule minus this course)
]
BOOLEAN = [
    "is_new_section_option", "is_other_course_option", "is_requested_section", "has_petition", "is_lab",
    "is_cross_listed", "has_student_note", "note_time_conflict", "note_graduating",
    "note_focus_area",
] + [f"day_{d}" for d in DAYS]  # day_* are expanded from `days`
CATEGORICAL = ["major", "error_type", "term_type", "course", "instructor"]
FEATURES = NUMERIC + BOOLEAN + CATEGORICAL

# Never features: IDs and split keys (request_id, student, candidate_crn, term_code),
# label columns (label, label_source, label_confidence, train_default), and
# student_in_schedule_file, which only says whether the student is in the post-decision schedule.


@dataclass
class Labelled:
    options: pd.DataFrame   # one row per request x candidate option: FEATURES + label
    requests: pd.DataFrame  # one row per request: term, student, outcome, target_crn

    def subset(self, terms) -> "Labelled":
        terms = {str(t) for t in terms}
        return Labelled(
            self.options[self.options.term_code.isin(terms)].reset_index(drop=True),
            self.requests[self.requests.term_code.isin(terms)].reset_index(drop=True),
        )

    def by_requests(self, request_ids) -> "Labelled":
        ids = set(request_ids)
        return Labelled(
            self.options[self.options.request_id.isin(ids)].reset_index(drop=True),
            self.requests[self.requests.request_id.isin(ids)].reset_index(drop=True),
        )


def load_table(key: str) -> pd.DataFrame:
    """One clean table, with term_code and CRNs as strings, minus no-evidence requests."""
    df = pd.read_csv(config.clean_path(key), low_memory=False)
    df["term_code"] = df["term_code"].astype(str)
    for col in ("requested_crn", "placed_crn", "crn"):
        if col in df:
            df[col] = df[col].astype("Int64").astype(str).replace("<NA>", None)
    if config.DROP_NO_EVIDENCE and "request_id" in df:
        df = df[~df.request_id.isin(no_evidence_requests())].reset_index(drop=True)
    return df


@cache
def no_evidence_requests() -> frozenset:
    """Requests nothing was recorded for: no staff decision, and the student is in no final
    schedule and has no override for the course (the pipeline's "unresolved")."""
    dec = pd.read_csv(config.clean_path("decisions"), usecols=["request_id", "outcome", "in_schedule_file",
                                                               "has_override", "staff_status"])
    none = dec[dec.outcome == "unresolved"]
    assert not (none.in_schedule_file | none.has_override).any(), "an unresolved request has evidence"
    assert none.staff_status.isin(["no_decision"]).all(), "an unresolved request has a staff decision"
    return frozenset(none.request_id)


def load_labelled(
    terms=None,
    not_placed_as_rejected: bool = config.NOT_PLACED_AS_REJECTED,
    already_registered_from_schedule: bool = config.ALREADY_REGISTERED_FROM_SCHEDULE,
    other_course_option: bool = config.OTHER_COURSE_OPTION,
    merge_cross_listed: bool = config.MERGE_CROSS_LISTED,
) -> Labelled:
    """Labelled requests and their options, from the given terms (default: all).

    Labelled = train_default (staff note, or schedule/override where the note named no section),
    plus groups the switches add:
    - merge_cross_listed: a requested or placed CRN of the cross-listed twin course becomes the
      requested course's CRN for that class (asked EECE 693 with EECE 493's CRN 23096 -> 21332);
    - other_course_option: every request gets an OTHER option; requests whose student was sent to
      a different course get outcome "placed_other_course" with OTHER = 1;
    - not_placed_as_rejected: no staff decision and the schedule lacks the course -> rejected
      ("schedule_not_placed", confidence low);
    - already_registered_from_schedule: staff wrote "already registered" -> placed in the one
      section the schedule shows, requested or alternative ("schedule_already_registered", low).
    """
    dec = load_table("decisions")
    keep = dec.train_default.astype(bool)
    merged = pd.Series(False, index=dec.index)  # requests whose CRNs were mapped onto the twin class
    if merge_cross_listed:
        alias = _same_class()
        for col in ("requested_crn", "placed_crn"):
            mapped = pd.Series([alias.get((t, c, k), c)
                                for t, c, k in zip(dec.term_code, dec[col], dec.course, strict=True)],
                               index=dec.index)
            merged |= dec[col].notna() & dec[col].ne(mapped)
            dec[col] = mapped
        in_section = merged & dec.outcome.isin(["placed_requested", "placed_alternative"])
        dec.loc[in_section, "outcome"] = np.where(dec.placed_crn[in_section] == dec.requested_crn[in_section],
                                                  "placed_requested", "placed_alternative")
    moved = _other_course(dec)  # request_id -> the course the student was sent to instead
    if other_course_option:
        rows = dec.request_id.isin(moved.index)
        dec.loc[rows, "outcome"] = "placed_other_course"
        keep |= rows
    if not_placed_as_rejected:
        not_placed = dec.outcome.eq("not_placed") & ~dec.request_id.isin(moved.index)
        dec.loc[not_placed, ["outcome", "label_source"]] = ["rejected", "schedule_not_placed"]
        keep |= not_placed
    placed = pd.Series(dtype=str)  # request_id -> enrolled CRN, for already-registered requests
    if already_registered_from_schedule:
        placed = _enrolled_section(dec[dec.outcome == "already_registered"])
        rows = dec.request_id.isin(placed.index)
        crn = dec.loc[rows, "request_id"].map(placed)
        dec.loc[rows, "outcome"] = np.where(crn == dec.loc[rows, "requested_crn"],
                                            "placed_requested", "placed_alternative")
        dec.loc[rows, ["label_source", "label_confidence"]] = ["schedule_already_registered", "low"]
        keep |= rows
    dec = dec[keep]
    if terms is not None:
        dec = dec[dec.term_code.isin({str(t) for t in terms})]

    opt = load_table("options")
    for col in CATEGORICAL:  # categories from every term, so codes line up however the data is split
        opt[col] = opt[col].astype("category")
    opt = opt[opt.request_id.isin(dec.request_id)].copy()

    if merged.any():  # requested flag and label follow the mapped CRNs
        by_id = dec.set_index("request_id")
        rows = opt.request_id.isin(dec.request_id[merged])
        opt.loc[rows, "is_requested_section"] = opt.candidate_crn[rows].eq(opt.request_id[rows].map(by_id.requested_crn))
        rows &= opt.request_id.map(by_id.outcome).isin(["placed_requested", "placed_alternative"])
        opt.loc[rows, "label"] = opt.candidate_crn[rows].eq(opt.request_id[rows].map(by_id.placed_crn)).astype(int)

    opt["is_other_course_option"] = False
    if other_course_option:  # copy each NEW row: it has the request features and no section ones
        other = opt[opt.is_new_section_option.astype(bool)].copy()
        other[["candidate_crn", "is_new_section_option", "is_other_course_option", "is_requested_section"]] = \
            [OTHER, False, True, False]
        other["label"] = other.label.where(other.label.isna(), 0)
        opt = pd.concat([opt, other], ignore_index=True)
        rows = opt.request_id.isin(moved.index)
        opt.loc[rows, "label"] = opt.loc[rows, "is_other_course_option"].astype(int)

    if len(placed):  # the pipeline left these unlabelled: 1 on the enrolled section, 0 elsewhere
        rows = opt.request_id.isin(placed.index)
        opt.loc[rows, "label"] = opt.candidate_crn[rows].eq(opt.request_id[rows].map(placed)).astype(int)
        missed = opt[rows].groupby("request_id").label.sum().eq(0)  # section not among candidates
        opt.loc[opt.request_id.isin(missed[missed].index), "label"] = np.nan

    # The pipeline leaves `label` blank when the placed CRN is not among the course's
    # candidates (typo or a different course). Those requests cannot be scored: drop them.
    unresolved = opt.loc[opt.label.isna(), "request_id"].unique()
    opt = opt[~opt.request_id.isin(unresolved)].copy()
    dec = dec[~dec.request_id.isin(unresolved)]

    opt["label"] = opt.label.astype(int)
    opt["candidate_crn"] = opt.candidate_crn.astype(str)
    for d in DAYS:
        opt[f"day_{d}"] = opt.days.fillna("").str.contains(d)
    opt[BOOLEAN] = opt[BOOLEAN].astype(np.int8)

    opt = opt.sort_values(
        ["request_id", "is_new_section_option", "is_other_course_option", "candidate_crn"]
    )
    opt = opt[["request_id", "term_code", "student", "candidate_crn", *FEATURES, "label"]]
    opt["data_source"] = "real"

    target = opt[opt.label == 1].set_index("request_id").candidate_crn
    req = dec[["request_id", "term_code", "student", "course", "outcome", "label_source",
               "label_confidence"]].copy()
    req["target_crn"] = req.request_id.map(target).fillna(REJECT)
    req["other_course"] = req.request_id.map(moved)  # where the student went, for placed_other_course
    req["n_options"] = req.request_id.map(opt.groupby("request_id").size())
    req["data_source"] = "real"
    req = req.sort_values("request_id").reset_index(drop=True)

    _check(opt, req)
    return Labelled(opt.reset_index(drop=True), req)


def load_synthetic_training(split: str = "train") -> Labelled:
    """Load one tracked synthetic split: train or validation.

    Synthetic rows are deliberately stored outside the real clean-data directory. IDs and
    term codes use a SYN- prefix and every row carries data_source=synthetic.
    """
    opt_path = config.SYNTHETIC_DIR / "synthetic_options.csv"
    req_path = config.SYNTHETIC_DIR / "synthetic_requests.csv"
    opt = pd.read_csv(opt_path, low_memory=False)
    req = pd.read_csv(req_path, low_memory=False)

    if split not in {"train", "validation"}:
        raise ValueError("synthetic split must be 'train' or 'validation'")
    opt = opt[opt.synthetic_split.eq(split)].copy()
    req = req[req.synthetic_split.eq(split)].copy()

    assert opt.data_source.eq("synthetic").all()
    assert req.data_source.eq("synthetic").all()
    assert opt.request_id.astype(str).str.startswith("SYN-").all()
    assert req.request_id.astype(str).str.startswith("SYN-").all()
    assert opt.term_code.astype(str).str.startswith("SYN-").all()
    assert req.term_code.astype(str).str.startswith("SYN-").all()
    assert set(opt.label.unique()) <= {0, 1}
    assert set(req.outcome) <= set(OUTCOMES)

    for col in CATEGORICAL:
        opt[col] = opt[col].astype("category")
    opt[BOOLEAN] = opt[BOOLEAN].astype(np.int8)
    _check(opt, req)
    return Labelled(opt.reset_index(drop=True), req.reset_index(drop=True))


def training_data(
    real: Labelled,
    terms,
    include_synthetic: bool = config.INCLUDE_SYNTHETIC_TRAINING,
) -> Labelled:
    """Return the requested real development terms, optionally augmented with synthetic rows.

    The locked test term is never allowed in an augmented set. Validation/test data should
    always come directly from real.subset(...), not from this helper.
    """
    terms = {str(t) for t in terms}
    if include_synthetic and config.TEST_TERM in terms:
        raise ValueError("synthetic augmentation is forbidden for the locked test term")

    train = real.subset(terms)
    if not include_synthetic:
        return train

    syn = load_synthetic_training()
    real_opt = train.options.copy()
    real_req = train.requests.copy()
    real_opt["data_source"] = "real"
    real_req["data_source"] = "real"

    opt = pd.concat([real_opt, syn.options], ignore_index=True)
    req = pd.concat([real_req, syn.requests], ignore_index=True)
    for col in CATEGORICAL:
        opt[col] = opt[col].astype("category")
    return Labelled(opt, req)


def _same_class() -> dict:
    """(term, crn, course) -> the CRN of `course` that is the same class as `crn`. Cross-listed
    sections share title, days, time, room and instructor under two course codes. Skipped when
    the course has more than one section in the group, since the match would be ambiguous."""
    s = load_table("sections").dropna(subset=["days", "start_minute", "room"])
    alias = {}
    for _, g in s.groupby(["term_code", "title", "days", "start_minute", "room", "instructor"]):
        crns = g.groupby("course").crn.unique()
        for course, mine in crns.items():
            if len(mine) == 1:
                for other in g[g.course != course].crn:
                    alias[(g.term_code.iloc[0], other, course)] = mine[0]
    return alias


def _other_course(dec: pd.DataFrame) -> pd.Series:
    """request_id -> the course the student was sent to instead of the requested one, when:
    - staff placed them in a CRN of another course that is not a cross-listing of the requested
      one (different title): EECE 641 -> EECE 798K;
    - there is no staff decision, but the student is enrolled in another course with the same
      number: EECE 503P -> EECE 503M (the lecture of a requested lab, EECE 655L -> EECE 655, does
      not count: the student still lacks the lab);
    - staff placed them without naming a section, the note mentions another course, and instead of
      the requested course the schedule has one they used an override for: EECE 334 -> EECE 502."""
    sections = load_table("sections")
    section = sections.drop_duplicates(["term_code", "crn"]).set_index(["term_code", "crn"])
    titles = sections.groupby(["term_code", "course"]).title.apply(set)
    enrolled = load_table("enrollments").groupby(["term_code", "student"]).course.apply(set)
    ovr = load_table("overrides")
    used = ovr[ovr.used.astype(bool)].groupby(["term_code", "student"]).course.apply(set)

    moved = {}
    for r in dec.itertuples():
        key = (r.term_code, r.student)
        mine = enrolled.get(key, set())
        if r.placed_crn and (r.term_code, r.placed_crn) in section.index:
            s = section.loc[(r.term_code, r.placed_crn)]
            if s.course != r.course and s.title not in titles.get((r.term_code, r.course), set()):
                moved[r.request_id] = s.course
        elif r.outcome == "not_placed":
            number = re.search(r"\d+", r.course).group()
            lecture = r.course[:-1] if r.course.endswith("L") else r.course
            others = sorted(c for c in mine - {r.course, lecture} if number in c)
            if others:
                moved[r.request_id] = others[0]
        elif r.outcome == "placed_section_unknown" and r.note_other_course and r.course not in mine:
            others = sorted((mine & used.get(key, set())) - {r.course})
            if others:
                moved[r.request_id] = others[0]
    return pd.Series(moved, dtype=str)


def _enrolled_section(dec: pd.DataFrame) -> pd.Series:
    """request_id -> the CRN of the requested course in the student's final schedule,
    for requests whose student is enrolled in exactly one section of it."""
    enr = load_table("enrollments")[["term_code", "student", "course", "crn"]]
    m = dec[["request_id", "term_code", "student", "course"]].merge(enr, on=["term_code", "student", "course"])
    crns = m.groupby("request_id").crn.unique()
    return crns[crns.str.len() == 1].str[0]


def _check(opt: pd.DataFrame, req: pd.DataFrame) -> None:
    """Every request has exactly one positive option, or none if rejected (SCRUM-7)."""
    assert set(req.outcome) <= set(OUTCOMES), f"unexpected outcomes: {set(req.outcome) - set(OUTCOMES)}"
    positives = opt.groupby("request_id").label.sum()
    want = (req.set_index("request_id").outcome != "rejected").astype(int)
    bad = positives.reindex(want.index).ne(want)
    assert not bad.any(), f"{bad.sum()} requests with the wrong number of positives: {list(bad[bad].index[:5])}"
    is_new = req.target_crn.eq(NEW)
    assert (is_new == req.outcome.eq("placed_new_section")).all(), "NEW option label disagrees with outcome"
    assert (req.target_crn.eq(OTHER) == req.outcome.eq("placed_other_course")).all(), "OTHER label disagrees"
    assert (opt.groupby("request_id").is_new_section_option.sum() == 1).all(), "each request needs one NEW option"
    assert opt.groupby("request_id").is_other_course_option.sum().nunique() <= 1, "OTHER option on some requests only"


# ---- Splits (SCRUM-10, section 3) -------------------------------------------
def term_folds() -> list[tuple[tuple[str, ...], str]]:
    """Leave-one-term-out over the development terms: [(train_terms, val_term), ...]."""
    return [(tuple(t for t in config.DEV_TERMS if t != val), val) for val in config.DEV_TERMS]


def student_folds(requests: pd.DataFrame, n_splits: int = config.INNER_FOLDS, seed: int = config.SEED):
    """Stratified (by outcome) folds grouped by student: [(train_request_ids, val_request_ids), ...]."""
    cv = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    ids = requests.request_id.to_numpy()
    return [
        (ids[tr], ids[va])
        for tr, va in cv.split(requests, requests.outcome, groups=requests.student)
    ]


def class_weights(outcomes: pd.Series, cap: float = config.CLASS_WEIGHT_CAP) -> pd.Series:
    """Per-request weight: inverse outcome frequency, the most common outcome = 1, capped at `cap`."""
    counts = outcomes.value_counts()
    weight = (counts.max() / counts).clip(upper=cap)
    return outcomes.map(weight).astype(float)


# ---- Summary ----------------------------------------------------------------
def _describe(name: str, lab: Labelled) -> None:
    r, o = lab.requests, lab.options
    counts = r.outcome.value_counts().reindex(OUTCOMES, fill_value=0)
    print(f"{name:28s} {len(r):5d} requests {len(o):6d} options  pos {o.label.mean():.1%}  "
          + "  ".join(f"{k.replace('placed_', '')} {v}" for k, v in counts.items()))
    filled = r[r.label_source.str.startswith("schedule_")]
    if len(filled):
        print(f"{'':28s} filled in from the schedule: "
              + "  ".join(f"{k.replace('placed_', '')} {v}" for k, v in filled.outcome.value_counts().items()))


if __name__ == "__main__":
    lab = load_labelled([*config.DEV_TERMS, config.TEST_TERM])
    dev, test = lab.subset(config.DEV_TERMS), lab.subset([config.TEST_TERM])

    print(f"{len(FEATURES)} features: {len(NUMERIC)} numeric, {len(BOOLEAN)} boolean, {len(CATEGORICAL)} categorical\n")
    for t in config.DEV_TERMS:
        _describe(f"dev   {t}", lab.subset([t]))
    _describe(f"dev   {'+'.join(config.DEV_TERMS)}", dev)
    _describe(f"test  {config.TEST_TERM} (locked)", test)

    shared = set(dev.requests.student) & set(test.requests.student)
    print(f"\nstudents in both dev and test: {len(shared)} of {test.requests.student.nunique()} test students")

    print("\nleave-one-term-out folds:")
    for train_terms, val in term_folds():
        print(f"  train {'+'.join(train_terms)} -> validate {val}")

    w = class_weights(dev.requests.outcome)
    print("\nclass weights on dev:", {k: round(v, 2) for k, v in w.groupby(dev.requests.outcome).first().items()})

    print(f"\n{config.INNER_FOLDS} student-grouped folds on dev (val requests / rejects / students shared with train):")
    for i, (tr, va) in enumerate(student_folds(dev.requests)):
        a, b = dev.by_requests(tr).requests, dev.by_requests(va).requests
        print(f"  fold {i}: {len(b):4d} / {(b.outcome == 'rejected').sum()} / "
              f"{len(set(a.student) & set(b.student))}")

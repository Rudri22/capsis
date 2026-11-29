"""Decision trees on one row per request (DATA_SPEC.md section 5, decided 8 November 2026).

- Prediction time: form close. Every input is something known when the form closes.
- Output: the staff decision type per request: requested section, another section, new section,
  or rejected.
- Cleaning: flagged labels (placed section assumed, or label from the final schedule only) are
  kept, and every result is also reported without them.

Models, all on the same request table and inputs:
- ``majority``: always the most common decision in training (the floor);
- ``tree``: one small CART tree, depth picked by grouped cross-validation on the training part;
- ``forest``: a random forest, as an accuracy reference and a ranking of the inputs;
- ``boosting``: gradient-boosted trees on the same table, as a second reference.

``season_comparison`` also trains one model per season (Spring, Fall) and compares it with the
combined model on the same student-grouped random folds.

Only the development terms are used: the locked test term's rows are dropped right after the
tables are read and never reach the inputs, fitting or scoring.

The options are the sections listed at form close: sections staff opened after the form
(data.staff_opened_sections) are removed before any input is computed. Otherwise a section
opened as the decision would appear as a listed section and leak into every option-derived input.
"""

from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import (
    balanced_accuracy_score,
    cohen_kappa_score,
    confusion_matrix,
    f1_score,
    matthews_corrcoef,
    precision_recall_fscore_support,
)
from sklearn.model_selection import GroupKFold, StratifiedGroupKFold
from sklearn.tree import DecisionTreeClassifier, export_text

from . import cleaning
from .data import ASKED_AMONG, DEV_TERMS, TERM_NAMES, TEST_TERM

DECISIONS = {
    "placed_requested": "requested section",
    "placed_alternative": "another section",
    "placed_new_section": "new section",
    "rejected": "rejected",
}
ORDER = list(DECISIONS.values())

# Inputs that are the same on every option row of a request (the form, the student, the course).
REQUEST_INPUTS = [
    "term_type", "major", "error_type", "class_level", "has_petition", "has_student_note",
    "note_time_conflict", "note_graduating", "note_focus_area", "note_required_course",
    "n_submissions", "submit_rank", "requests_this_term", "student_overrides_before",
    "student_registered_sections", "is_lab", "is_cross_listed", "course_level",
    "sections_of_course", "n_existing_options", "n_clash_free_options",
    "course_total_requests_per_seat", "coreq_pair_requested", "course_extra_seats_prev_term",
    "course_capacity_requests_prev_term",
    "rule_in_catalogue", "rule_n_prerequisites", "rule_has_corequisite", "rule_needs_senior",
    "rule_below_standing", "rule_requested_own_prerequisite", "rule_violations",
    "rule_counts_for_major", "rule_required_for_major", "rule_plan_year_gap", "rule_focus_area",
]
# Inputs about the section the student asked for, taken from that section's option row.
ASKED_INPUTS = [
    "clash_minutes", "opt_clash_free", "n_clash_free_alternatives", "is_only_clash_free",
    "capacity_rel", "time_rank", "fill_rank", "section_requests_per_seat", "room_slack",
    "free_seats_at_open", "room_seats_left_at_open", "fill_at_open", "cap_overrides_before",
    "section_registered_requesters",
]
CATEGORICAL = ["term_type", "major", "error_type", "class_raw", "requested_course_form"]
MIN_CATEGORY = 10  # a category seen in fewer training requests becomes "other"
UNKNOWN = "unknown"  # a blank categorical answer; kept apart from "other"
BLANK_TEXT = ["", "nan", "None", "NA", "<NA>", "NaN", UNKNOWN]


def load_frame(clean_dir: str, resis_dir: str | None = None, schedules_dir: str | None = None,
               department: bool = False, not_placed_as_rejected: bool = False,
               terms: list[int] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The option-level frame and decisions for the development terms only, built the same way as
    ``evaluate --schedules/--department`` (request-time clashes replace the final-schedule ones).

    not_placed_as_rejected: the "not placed" requests (no staff decision, no override, course not in
    the student's final schedule; 62 in the two terms) join training as rejected, still flagged as
    doubtful labels (a trial, Karen 15 Nov 2026; off by default)."""
    from .data import Tables, load
    from .department import department_features, load_department
    from .evaluate import make_frame
    from .schedules import (
        load_known_students,
        load_schedule_meetings,
        load_schedules,
        load_section_meetings,
        request_time_clashes,
        schedule_features,
    )

    if department and not resis_dir:
        raise ValueError("department data needs the Resis inventory (resis_dir)")
    full = load(clean_dir)
    terms = list(DEV_TERMS) if terms is None else list(terms)  # the locked term only for --final
    keep = {name: getattr(full, name)[getattr(full, name)["term_code"].isin(terms)]
            for name in ("options", "decisions", "requests")}
    # a section staff opened after the form (published with 0 seats, asked for by nobody, every
    # override after the form closed) is a new section, whatever the note says (Karen, 15 Nov 2026)
    if resis_dir and (Path(resis_dir) / "sections.csv").exists():
        ovr_all = Path(clean_dir) / "overrides.csv"
        keep["decisions"] = cleaning.opened_after_form(
            keep["decisions"], keep["requests"],
            pd.read_csv(Path(resis_dir) / "sections.csv", low_memory=False),
            pd.read_csv(ovr_all, low_memory=False) if ovr_all.exists() else None)
    if not_placed_as_rejected:
        d = keep["decisions"].copy()
        gone = d["outcome"].eq("not_placed")
        d.loc[gone, "outcome"] = "rejected"
        d.loc[gone, "train_default"] = True
        keep["decisions"] = d
    # blank major / year of staff-typed requests, filled from the same student's own records
    enrolled = Path(clean_dir) / "enrollments.csv"
    enr = pd.read_csv(enrolled, low_memory=False) if enrolled.exists() else None
    if enr is not None:
        enr = enr[enr["term_code"].isin(DEV_TERMS)]
    programs = (pd.read_csv(cleaning.PROGRAMS_FILE) if cleaning.PROGRAMS_FILE.exists()
                else None)
    ov_path = Path(clean_dir) / "overrides.csv"
    ovr = pd.read_csv(ov_path, low_memory=False) if ov_path.exists() else None
    if ovr is not None:
        ovr = ovr[ovr["term_code"].isin(DEV_TERMS)]
    keep["requests"] = cleaning.staff_typed_submissions(cleaning.fill_staff_typed(
        cleaning.mark_hand_entered(keep["requests"]), enr, programs, ovr))
    keep["options"] = cleaning.fill_options(keep["options"], keep["requests"])
    # section capacities = the published RESIS (Banner) limits; room space from RESIS rooms
    if resis_dir and (Path(resis_dir) / "sections.csv").exists():
        resis_sections = pd.read_csv(Path(resis_dir) / "sections.csv", low_memory=False)
        keep["options"] = cleaning.fill_capacity(keep["options"], resis_sections)
        if (Path(resis_dir) / "meetings.csv").exists():  # room space, every section in the room
            keep["options"] = cleaning.room_space(
                keep["options"], resis_sections,
                pd.read_csv(Path(resis_dir) / "meetings.csv", low_memory=False))
    t = Tables(keep["options"], keep["decisions"], keep["requests"], full.sections)
    sched = load_schedules(schedules_dir) if schedules_dir else None
    clash = None
    if sched is not None:
        known = load_known_students(schedules_dir, t.requests)
        clash = request_time_clashes(t.options, t.requests, sched,
                                     load_schedule_meetings(schedules_dir),
                                     load_section_meetings(clean_dir, resis_dir), known)
    frame = make_frame(t, clash_minutes=clash, drop_opened=True)
    if sched is not None:
        frame = schedule_features(frame, sched, t.requests, known)
    if department:
        frame = department_features(frame, load_department(clean_dir, resis_dir), t.requests,
                                    t.decisions)
    return cleaning.apply(frame), t.decisions


def request_table(frame: pd.DataFrame, decisions: pd.DataFrame,
                  terms: list[int] | None = None) -> pd.DataFrame:
    """One row per labelled development request: inputs known at form close, the decision type,
    and the label flags. ``frame`` is the option-level model frame (evaluate.make_frame, plus
    any --schedules / --department columns)."""
    f = frame[frame["term_code"].isin(list(DEV_TERMS) if terms is None else list(terms))]
    f = f[f["outcome"].isin(DECISIONS)]
    first = f.drop_duplicates("request_id").set_index("request_id")
    keep = ["term_code", "student"] + [c for c in REQUEST_INPUTS if c in first]
    r = first[keep].copy()
    if "course" in first:  # an identifier for course-grouped folds, never an input
        r["course"] = first["course"].astype(str)
    asked = f[f["is_requested_section"].astype(bool)].drop_duplicates("request_id")
    asked = asked.set_index("request_id")
    for c in ASKED_INPUTS:
        if c in asked:
            r[f"asked_{c}"] = asked[c].reindex(r.index)
    r["asked_section_listed"] = r.index.isin(asked.index).astype(float)
    # a vague answer ("TR", "Friday", three CRNs, any section): an input that is the same for
    # every section it can mean is known (data.ASKED_AMONG)
    for rid, (kind, what) in ASKED_AMONG.items():
        if rid not in r.index or rid in asked.index:
            continue
        o = f[(f["request_id"] == rid) & ~f["is_new_section_option"].astype(bool)]
        days, oid = o["days"].astype(str), o["option_id"].astype(str)
        pick = {"days": days.eq(str(what)), "days_has": days.str.contains(str(what), regex=False),
                "crns": oid.isin([str(c) for c in (what or [])]),
                "any": pd.Series(True, index=o.index)}[kind]
        cand = o[pick]
        for c in ASKED_INPUTS:
            if c not in cand or not len(cand):
                continue
            v = pd.to_numeric(cand[c], errors="coerce")
            if v.notna().all() and v.nunique() == 1:
                r.at[rid, f"asked_{c}"] = float(v.iloc[0])
    # course_unmet_room: the course's form requests (all of the term's, known at form close) minus
    # the seats left at form opening in the rooms of its listed sections. More students asking
    # than the rooms can still hold -> staff open a new section, in every term (Karen, 15 Nov 2026)
    # Each shared room counts once (decision 73): with the department's room data the joint limit
    # over every room and time of the course (department.joint_room_left); without it, the
    # sections' room counts cannot tell a shared room from separate ones, so the largest single
    # section's room left is used (the cautious bound: it never invents seats). Was: the sum over
    # sections, which counted a shared room once per section (review of PR #49).
    if {"course_total_requests_per_seat", "course_seats_published"} <= set(f.columns):
        seats = pd.to_numeric(first["course_seats_published"], errors="coerce").clip(lower=1)
        asked_n = (pd.to_numeric(first["course_total_requests_per_seat"], errors="coerce")
                   * seats).round()
        if "course_room_left" in f.columns:
            rooms = pd.to_numeric(first["course_room_left"], errors="coerce")
            r["course_unmet_room"] = (asked_n - rooms).reindex(r.index)
        elif "room_seats_left_at_open" in f.columns:
            listed = f[~f["is_new_section_option"].astype(bool)]
            left = pd.to_numeric(listed["room_seats_left_at_open"], errors="coerce").clip(lower=0)
            rooms = left.groupby(listed["request_id"]).max()
            r["course_unmet_room"] = asked_n - rooms.reindex(r.index)
    r["decision"] = first["outcome"].map(DECISIONS)
    d = decisions.set_index("request_id")
    assumed = d.get("section_from", pd.Series(dtype=object)).eq("assumed_requested")
    schedule_only = d.get("label_source", pd.Series(dtype=object)).eq("schedule")
    r["label_flagged"] = (assumed | schedule_only).reindex(r.index).fillna(False).astype(bool)
    return r


def input_columns(table: pd.DataFrame) -> list[str]:
    """Every column of the request table except identifiers, the answer, the label flag and the
    inputs dropped in cleaning (cleaning.DROPPED_INPUTS)."""
    skip = {"term_code", "student", "course", "decision", "label_flagged",
            *cleaning.DROPPED_INPUTS}
    return [c for c in table.columns if c not in skip]


class Encoder:
    """Numbers stay numbers (missing stays missing: the trees split on it); booleans become 0/1;
    each categorical becomes one 0/1 column per value seen at least MIN_CATEGORY times in
    training, the rest "other". A blank answer is "unknown", its own column however rare, never
    merged into "other": "other" means a known but rare answer (major restriction, MECH), unknown
    means nobody recorded one (Karen, 14 Nov 2026). Column names stay readable for the printed
    rules."""

    def fit(self, table: pd.DataFrame, columns: list[str]):
        self.columns = columns
        self.levels = {}
        self.has_unknown = {}
        for c in [c for c in CATEGORICAL if c in columns]:
            v = self._text(table[c])
            counts = v[v != UNKNOWN].value_counts()
            self.levels[c] = sorted(counts[counts >= MIN_CATEGORY].index)
            self.has_unknown[c] = bool((v == UNKNOWN).any())
        return self

    @staticmethod
    def _text(s: pd.Series) -> pd.Series:
        v = s.astype(object).where(s.notna(), UNKNOWN).astype(str).str.strip()
        return v.where(~v.isin(BLANK_TEXT), UNKNOWN)

    def transform(self, table: pd.DataFrame) -> pd.DataFrame:
        out = {}
        for c in self.columns:
            if c in self.levels:
                v = self._text(table[c])
                for level in self.levels[c]:
                    out[f"{c}={level}"] = (v == level).astype(float)
                out[f"{c}=other"] = (~v.isin(self.levels[c]) & (v != UNKNOWN)).astype(float)
                if self.has_unknown[c]:
                    out[f"{c}={UNKNOWN}"] = (v == UNKNOWN).astype(float)
            else:
                v = table[c]
                if v.dtype == object:  # booleans read from CSV as text
                    v = v.map(lambda x: {"True": 1.0, "False": 0.0}.get(x, x)
                              if isinstance(x, str) else x)
                out[c] = pd.to_numeric(v, errors="coerce").astype(float)
        return pd.DataFrame(out, index=table.index)


def _weights(y: pd.Series, weighting: str):
    """Training weights per request: none; balanced (every decision counts the same in total);
    mild (halfway on a log scale: weight 1 / sqrt(share), so a decision 4 times rarer counts 2
    times more). Applied to the training part only, like oversampling without copies."""
    if weighting == "none":
        return None
    share = y.value_counts(normalize=True)
    power = 0.5 if weighting == "mild" else 1.0
    w = y.map(lambda v: (1.0 / share[v]) ** power).to_numpy(dtype=float)
    return w / w.mean()


def _groups_folds(table: pd.DataFrame, k: int, seed: int, by: str = "student"):
    """k folds, stratified by decision, with every student's (or every course's) requests on one
    side. By course, the tree cannot score by recognizing a course seen in training."""
    if table.empty or not table.index.is_unique or by not in table:
        raise ValueError("Grouped validation needs nonempty, uniquely identified requests")
    groups = table[by].astype(str).str.strip()
    if table[by].isna().any() or groups.eq("").any():
        raise ValueError("Grouped validation needs recorded group identifiers")
    n = min(k, int(groups.nunique()))
    if n < 2:
        raise ValueError("Grouped validation needs at least two independent groups")
    cv = StratifiedGroupKFold(n_splits=n, shuffle=True, random_state=seed)
    with warnings.catch_warnings():  # "rejected" has fewer requests than folds: expected
        warnings.filterwarnings("ignore", message="The least populated class")
        try:
            splits = list(cv.split(table, table["decision"], groups=groups))
        except ValueError:
            splits = []
        if not splits or any(not len(a) or not len(b) for a, b in splits):
            splits = list(GroupKFold(n_splits=n).split(table, groups=groups))
        for a, b in splits:
            if set(groups.iloc[a]) & set(groups.iloc[b]):
                raise ValueError("Grouped validation produced overlapping groups")
        return splits


def pick_depth(train: pd.DataFrame, columns: list[str], depths, leaf: int, weighting: str,
               seed: int, by: str = "student") -> int:
    """The depth with the best grouped cross-validated score on the training part only (accuracy;
    balanced accuracy when the training is weighted); ties go to the smaller tree."""
    best, best_acc = depths[0], -1.0
    splits = _groups_folds(train, 5, seed, by)
    for depth in depths:
        truth, guess = [], []
        for a, b in splits:
            enc = Encoder().fit(train.iloc[a], columns)
            m = DecisionTreeClassifier(max_depth=depth, min_samples_leaf=leaf, random_state=seed)
            ya = train["decision"].iloc[a]
            m.fit(enc.transform(train.iloc[a]), ya, sample_weight=_weights(ya, weighting))
            guess.append(recommend(m, enc.transform(train.iloc[b])))
            truth.append(train["decision"].iloc[b].to_numpy(dtype=object))
        y, g = np.concatenate(truth), np.concatenate(guess)
        acc = float(balanced_accuracy_score(y, g) if weighting != "none" else (y == g).mean())
        if acc > best_acc + 1e-9:
            best, best_acc = depth, acc
    return best


def models(depth: int, leaf: int, seed: int, quick: bool = False) -> dict:
    if quick:  # the tree only, for fast iterations
        return {"tree": DecisionTreeClassifier(max_depth=depth, min_samples_leaf=leaf,
                                               random_state=seed)}
    return {
        "tree": DecisionTreeClassifier(max_depth=depth, min_samples_leaf=leaf, random_state=seed),
        "forest": RandomForestClassifier(n_estimators=500, min_samples_leaf=5, random_state=seed,
                                         n_jobs=-1),
        "boosting": HistGradientBoostingClassifier(max_depth=4, learning_rate=0.05,
                                                   max_iter=300, random_state=seed,
                                                   early_stopping=False),
    }


# The model is a recommendation tool: opening a section is the costly answer, so the tree only
# recommends "new section" when at least this share of the training requests in its leaf got one;
# otherwise it gives the most common of the other decisions there (Karen, 15 Nov 2026, decision 67).
# None = the plain most common decision. Chosen on the training terms (k-fold): at 0.7 the tree is
# right 92% of the times it recommends a new section and finds 63% of them.
NEW_SECTION_BAR: float | None = 0.7


def recommend(model, x: pd.DataFrame, bar: float | None = None) -> np.ndarray:
    """The tree's answer with the new-section bar applied (decision 67)."""
    bar = NEW_SECTION_BAR if bar is None else bar
    classes = list(model.classes_)
    if bar is None or "new section" not in classes:
        return model.predict(x)
    p = model.predict_proba(x)
    j = classes.index("new section")
    others = p.copy()
    others[:, j] = -1.0
    alt = np.asarray(classes, dtype=object)[others.argmax(axis=1)]
    return np.where(p[:, j] >= bar, "new section", alt).astype(object)


def fit_predict(train: pd.DataFrame, test: pd.DataFrame, columns: list[str], depth: int,
                leaf: int, weighting: str, seed: int, quick: bool = False) -> tuple[dict, dict]:
    """Predictions of every model for ``test`` (dict name -> array) and the fitted models."""
    enc = Encoder().fit(train, columns)
    xa, xb, ya = enc.transform(train), enc.transform(test), train["decision"]
    preds = {"majority": np.full(len(test), ya.value_counts().idxmax(), dtype=object)}
    fitted = {"encoder": enc}
    for name, m in models(depth, leaf, seed, quick).items():
        m.fit(xa, ya, sample_weight=_weights(ya, weighting))
        preds[name] = recommend(m, xb) if name == "tree" else m.predict(xb)
        fitted[name] = m
    return preds, fitted


def scores(y: pd.Series, pred: np.ndarray, harder: pd.Series, flagged: pd.Series) -> dict:
    y, pred = np.asarray(y, dtype=object), np.asarray(pred, dtype=object)
    ok = y == pred
    out = {
        "requests": int(len(y)),
        "accuracy": float(ok.mean() * 100),
        "balanced_accuracy": float(balanced_accuracy_score(y, pred) * 100),
        "macro_f1": float(f1_score(y, pred, labels=[c for c in ORDER if c in set(y) | set(pred)],
                                   average="macro", zero_division=0) * 100),
        "recall": {c: (float(ok[y == c].mean() * 100) if (y == c).any() else None) for c in ORDER},
        "accuracy_harder": float(ok[np.asarray(harder)].mean() * 100) if np.asarray(harder).any() else None,
        "accuracy_unflagged": float(ok[~np.asarray(flagged)].mean() * 100),
    }
    present = [c for c in ORDER if c in set(y) | set(pred)]
    out["weighted_f1"] = float(f1_score(y, pred, labels=present, average="weighted",
                                        zero_division=0) * 100)
    out["kappa"] = float(cohen_kappa_score(y, pred)) if len(set(y) | set(pred)) > 1 else 0.0
    out["mcc"] = float(matthews_corrcoef(y, pred)) if len(set(y) | set(pred)) > 1 else 0.0
    prec, _, f1s, _ = precision_recall_fscore_support(y, pred, labels=ORDER, zero_division=0)
    out["precision"] = {c: float(v * 100) for c, v in zip(ORDER, prec, strict=True)}
    out["f1"] = {c: float(v * 100) for c, v in zip(ORDER, f1s, strict=True)}
    out["confusion"] = confusion_matrix(y, pred, labels=ORDER).tolist()
    return out


def harder_cases(table: pd.DataFrame) -> pd.Series:
    """Requests where staff had a real choice: the student's schedule is known and at least one
    other listed section is clash-free. When the asked section is not listed, any clash-free
    listed section counts."""
    false = pd.Series(False, index=table.index)
    if "student_registered_sections" in table:
        known = table["student_registered_sections"].notna()
    else:
        known = table.get("asked_clash_minutes", false.astype(float)).notna()
    alts = table.get("asked_n_clash_free_alternatives", false.astype(float))
    if "n_clash_free_options" in table:
        listed = table.get("asked_section_listed", pd.Series(1.0, index=table.index)) == 1
        alts = alts.where(listed, table["n_clash_free_options"])
    return known & (alts.fillna(0) >= 1)


def student_bootstrap(a: np.ndarray, b: np.ndarray, students: np.ndarray, n: int = 1000,
                      seed: int = 0) -> dict:
    """mean(b) - mean(a) in points, with a 95% interval that resamples students (a student's
    requests move together), not single requests."""
    rng = np.random.default_rng(seed)
    a, b = np.asarray(a, float), np.asarray(b, float)
    codes, ids = np.unique(students, return_inverse=True)
    sa, sb, cnt = np.bincount(ids, a), np.bincount(ids, b), np.bincount(ids)
    draws = rng.integers(0, len(codes), size=(n, len(codes)))
    w = np.stack([np.bincount(d, minlength=len(codes)) for d in draws])
    d = ((w @ sb) - (w @ sa)) / (w @ cnt) * 100
    return {"diff": float((b.mean() - a.mean()) * 100),
            "lo": float(np.percentile(d, 2.5)), "hi": float(np.percentile(d, 97.5))}


def heldout_importance(model, enc: Encoder, test: pd.DataFrame, columns: list[str], seed: int,
                       repeats: int = 5) -> pd.Series:
    """Accuracy drop (points) on held-out requests when one input is shuffled. Shuffles the input
    itself, so all one-hot columns of a categorical move together."""
    rng = np.random.default_rng(seed)
    y = test["decision"].to_numpy(dtype=object)
    base = (model.predict(enc.transform(test)) == y).mean()
    drops = {}
    for c in columns:
        acc = []
        for _ in range(repeats):
            shuffled = test.copy()
            shuffled[c] = rng.permutation(shuffled[c].to_numpy())
            acc.append((model.predict(enc.transform(shuffled)) == y).mean())
        drops[c] = float((base - np.mean(acc)) * 100)
    return pd.Series(drops)


def season_comparison(table: pd.DataFrame, depths, leaf: int, weighting: str, seed: int) -> dict:
    """One model for both seasons against one model per season, on the same test requests.

    The folds are random but grouped by student (a student's requests, in either term, are all on
    the same side), as in dev-crossfit. In each fold the combined model trains on every training
    request; the Spring and Fall models train only on their season's training requests (without
    term_type, which is constant there). Each test request is scored by the combined model and by
    its own season's model, so the comparison is paired."""
    columns = input_columns(table)
    season_cols = [c for c in columns if c != "term_type"]
    names = ("majority", "tree", "forest")
    combined = {m: pd.Series(index=table.index, dtype=object) for m in names}
    separate = {m: pd.Series(index=table.index, dtype=object) for m in names}
    depth_combined, depth_season = [], {t: [] for t in DEV_TERMS}
    for a, b in _groups_folds(table, 5, seed):
        train, test = table.iloc[a], table.iloc[b]
        depth = pick_depth(train, columns, list(depths), leaf, weighting, seed)
        depth_combined.append(depth)
        p, _ = fit_predict(train, test, columns, depth, leaf, weighting, seed)
        for m in names:
            combined[m].loc[test.index] = p[m]
        for term in DEV_TERMS:
            tr, te = train[train["term_code"] == term], test[test["term_code"] == term]
            if te.empty or tr["student"].nunique() < 2:
                continue
            d = pick_depth(tr, season_cols, list(depths), leaf, weighting, seed)
            depth_season[term].append(d)
            ps, _ = fit_predict(tr, te, season_cols, d, leaf, weighting, seed)
            for m in names:
                separate[m].loc[te.index] = ps[m]
    out = {"description": "5 random folds grouped by student; combined model vs one model per "
                          "season, scored on the same test requests",
           "depth_combined": depth_combined,
           "depth_season": {TERM_NAMES.get(t, str(t)): v for t, v in depth_season.items()},
           "seasons": {}}
    flagged = table["label_flagged"]
    groups = [(TERM_NAMES.get(t, str(t)), table["term_code"] == t) for t in DEV_TERMS]
    for label, rows in [*groups, ("All terms", pd.Series(True, index=table.index))]:
        rows = rows & separate["tree"].notna()
        y = table.loc[rows, "decision"]
        none = pd.Series(False, index=y.index)
        entry = {"requests": int(rows.sum()),
                 "decisions": {c: int((y == c).sum()) for c in ORDER}, "models": {}}
        for m in names:
            entry["models"][m] = {
                "combined": scores(y, combined[m][rows], none, flagged[rows]),
                "per_season": scores(y, separate[m][rows], none, flagged[rows]),
            }
        studs = table.loc[rows, "student"].astype(str).to_numpy()
        truth = y.to_numpy(dtype=object)
        right = {k: {m: (p[m][rows].to_numpy(dtype=object) == truth).astype(int)
                     for m in ("tree", "forest")}
                 for k, p in (("combined", combined), ("separate", separate))}
        entry["per_season_minus_combined"] = {
            m: student_bootstrap(right["combined"][m], right["separate"][m], studs, seed=seed)
            for m in ("tree", "forest")}
        out["seasons"][label] = entry
    return out


FOLDS = {
    "dev-crossfit": "5-fold over every development term",
    "dev-forward": "train " + " + ".join(TERM_NAMES.get(t, str(t)) for t in DEV_TERMS[:-1])
                   + f" -> test {TERM_NAMES.get(DEV_TERMS[-1], DEV_TERMS[-1])}",
    "dev-backward": "train " + " + ".join(TERM_NAMES.get(t, str(t)) for t in DEV_TERMS[1:])
                    + f" -> test {TERM_NAMES.get(DEV_TERMS[0], DEV_TERMS[0])}",
}


def run(table: pd.DataFrame, out: str | Path, depths=(2, 3, 4, 5), leaf: int = 5,
        weighting: str = "none", seed: int = 0, config: dict | None = None,
        group_by: str = "student", quick: bool = False,
        train_without_flagged: bool = False) -> dict:
    """Evaluate every model on the three development folds; write results.json, predictions.csv,
    report.md and the final tree's rules (trained on all development requests).

    group_by: the 5 folds keep each student's ("student") or each course's ("course") requests
    on one side. quick: the tree only, without the season comparison and input importance.
    train_without_flagged: the doubtful labels are left out of every training part (they are
    still scored)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    columns = input_columns(table)
    harder = harder_cases(table)
    res = {"config": {**(config or {}), "depths": list(depths), "min_samples_leaf": leaf,
                      "weighting": weighting, "seed": seed, "inputs": columns,
                      "group_by": group_by, "quick": quick, "new_section_bar": NEW_SECTION_BAR,
                      "train_without_flagged": train_without_flagged,
                      "dropped_inputs": sorted(set(table.columns) - set(columns)
                                               - {"term_code", "student", "course", "decision",
                                                  "label_flagged"})},
           "folds": {}}
    rows = []
    fold_parts = {
        # the latest development term from every earlier one, and the first from every later one
        "dev-forward": [(table["term_code"].isin(DEV_TERMS[:-1]),
                         table["term_code"] == DEV_TERMS[-1])],
        "dev-backward": [(table["term_code"].isin(DEV_TERMS[1:]),
                          table["term_code"] == DEV_TERMS[0])],
    }
    cross = []
    for a, b in _groups_folds(table, 5, seed, group_by):
        tr = pd.Series(False, index=table.index)
        te = tr.copy()
        tr.iloc[a], te.iloc[b] = True, True
        cross.append((tr, te))
    fold_parts["dev-crossfit"] = cross
    for name in ("dev-crossfit", "dev-forward", "dev-backward"):
        names_run = ("majority", "tree") if quick else ("majority", "tree", "forest", "boosting")
        preds = {m: pd.Series(index=table.index, dtype=object) for m in names_run}
        tested = pd.Series(False, index=table.index)
        chosen, first_splits, importance, train_acc = [], [], [], []
        for tr, te in fold_parts[name]:
            train, test = table[tr], table[te]
            if train_without_flagged:
                train = train[~train["label_flagged"].astype(bool)]
            by = group_by if name == "dev-crossfit" else "student"
            depth = pick_depth(train, columns, list(depths), leaf, weighting, seed, by)
            p, fitted = fit_predict(train, test, columns, depth, leaf, weighting, seed, quick)
            for m, v in p.items():
                preds[m].loc[test.index] = v
            on_train = recommend(fitted["tree"], fitted["encoder"].transform(train))
            truth = train["decision"].to_numpy(dtype=object)
            train_acc.append(float((on_train == truth).mean() * 100))
            tested |= te
            chosen.append(depth)
            t = fitted["tree"].tree_
            names = list(fitted["encoder"].transform(train.head(1)).columns)
            first_splits.append(names[t.feature[0]] if t.node_count > 1 else "(no split)")
            if name == "dev-crossfit" and not quick:
                importance.append(heldout_importance(fitted["forest"], fitted["encoder"], test,
                                                     columns, seed))
        y = table.loc[tested, "decision"]
        h, fl = harder[tested], table.loc[tested, "label_flagged"]
        train_y = table.loc[fold_parts[name][0][0], "decision"]
        fold = {"description": FOLDS[name], "depth_chosen": chosen, "tree_first_split": first_splits,
                "test_decisions": {c: int((y == c).sum()) for c in ORDER},
                "train_decisions": ({c: int((train_y == c).sum()) for c in ORDER}
                                    if name != "dev-crossfit" else None),
                "models": {m: scores(y, preds[m][tested], h, fl) for m in preds},
                "tree_train_accuracy": float(np.mean(train_acc))}
        ok = {m: (preds[m][tested].to_numpy(dtype=object) == y.to_numpy(dtype=object)).astype(int)
              for m in preds}
        studs = table.loc[tested, "student"].astype(str).to_numpy()
        fold["tree_vs"] = {m: student_bootstrap(ok[m], ok["tree"], studs, seed=seed)
                           for m in preds if m != "tree"}
        if importance:
            imp = pd.concat(importance, axis=1).mean(axis=1).sort_values(ascending=False)
            res["forest_importance_top"] = {k: float(v) for k, v in imp.head(15).items()}
        res["folds"][name] = fold
        for rid in y.index:
            rows.append({"fold": name, "request_id": rid, "term_code": table.at[rid, "term_code"],
                         "decision": y[rid], **{m: preds[m][rid] for m in preds}})
    pd.DataFrame(rows).to_csv(out / "predictions.csv", index=False)
    if not quick:
        res["season_comparison"] = season_comparison(table, depths, leaf, weighting, seed)

    # the tree you would present: all development requests, depth picked the same way
    final = table[~table["label_flagged"].astype(bool)] if train_without_flagged else table
    depth = pick_depth(final, columns, list(depths), leaf, weighting, seed, group_by)
    _, fitted = fit_predict(final, table.head(1), columns, depth, leaf, weighting, seed, quick)
    names = list(fitted["encoder"].transform(table.head(1)).columns)
    rules = export_text(fitted["tree"], feature_names=names, show_weights=True)
    (out / "tree_rules.txt").write_text(rules, encoding="utf-8")
    res["final_tree"] = {"depth": depth, "leaves": int(fitted["tree"].get_n_leaves()),
                         "classes": [str(k) for k in fitted["tree"].classes_]}
    (out / "results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    (out / "report.md").write_text(report(res, rules), encoding="utf-8")
    return res


def final_test(table: pd.DataFrame, out: str | Path, depths=(2, 3, 4, 5), leaf: int = 5,
               seed: int = 0, quick: bool = False, config: dict | None = None,
               weighting: str = "none", train_without_flagged: bool = False,
               group_by: str = "student") -> dict:
    """The one-time test: train every model on all development terms (depth picked on them, as in
    run), predict the locked TEST_TERM once, and write final_results.json, final_predictions.csv
    and final_report.md. Refuses to overwrite an earlier final result in the same folder."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if (out / "final_results.json").exists():
        raise SystemExit(f"{out}/final_results.json exists: the locked term is tested once")
    columns = input_columns(table)
    train = table[table["term_code"].isin(DEV_TERMS)]
    if train_without_flagged:  # the same training settings as run() (decision 70)
        train = train[~train["label_flagged"].astype(bool)]
    test = table[table["term_code"] == TEST_TERM]
    if test.empty:
        raise SystemExit(f"no labelled requests for the test term {TEST_TERM}")
    depth = pick_depth(train, columns, list(depths), leaf, weighting, seed, group_by)
    preds, fitted = fit_predict(train, test, columns, depth, leaf, weighting, seed, quick)
    y = test["decision"]
    harder, flagged = harder_cases(test), test["label_flagged"]
    res = {"config": {**(config or {}), "train_terms": list(DEV_TERMS), "test_term": TEST_TERM,
                      "depth": depth, "min_samples_leaf": leaf, "seed": seed, "inputs": columns,
                      "new_section_bar": NEW_SECTION_BAR, "weighting": weighting,
                      "train_without_flagged": train_without_flagged, "group_by": group_by},
           "train_decisions": {c: int((train["decision"] == c).sum()) for c in ORDER},
           "test_decisions": {c: int((y == c).sum()) for c in ORDER},
           "models": {m: scores(y, p, harder, flagged) for m, p in preds.items()}}
    ok = {m: (np.asarray(p, dtype=object) == y.to_numpy(dtype=object)).astype(int)
          for m, p in preds.items()}
    studs = test["student"].astype(str).to_numpy()
    res["tree_vs"] = {m: student_bootstrap(ok[m], ok["tree"], studs, seed=seed)
                      for m in preds if m != "tree"}
    pd.DataFrame({"request_id": test.index, "decision": y.to_numpy(),
                  **{m: np.asarray(p, dtype=object) for m, p in preds.items()}}).to_csv(
        out / "final_predictions.csv", index=False)
    names = list(fitted["encoder"].transform(train.head(1)).columns)
    rules = export_text(fitted["tree"], feature_names=names, show_weights=True)
    (out / "final_tree_rules.txt").write_text(rules, encoding="utf-8")
    (out / "final_results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    t = res["models"]["tree"]
    L = [f"# Final test: {TERM_NAMES.get(TEST_TERM, TEST_TERM)} (locked term)", "",
         "Trained on " + " + ".join(TERM_NAMES.get(x, str(x)) for x in DEV_TERMS)
         + f" ({len(train)} requests); tested on {len(test)} labelled requests of "
         f"{TERM_NAMES.get(TEST_TERM, TEST_TERM)}. Tree depth {depth} (picked on the training "
         f"terms), at least {leaf} requests per leaf, {len(columns)} inputs.", "",
         "Test decisions: " + ", ".join(f"{k} {v}" for k, v in res["test_decisions"].items()) + ".",
         "", "| Model | Accuracy | Balanced acc. | Macro F1 | Weighted F1 | Kappa | MCC |",
         "|---|---|---|---|---|---|---|"]
    for m, sc in res["models"].items():
        L.append(f"| {LABEL[m]} | {sc['accuracy']:.1f} | {sc['balanced_accuracy']:.1f} | "
                 f"{sc['macro_f1']:.1f} | {sc['weighted_f1']:.1f} | {sc['kappa']:.2f} | "
                 f"{sc['mcc']:.2f} |")
    L += ["", "Decision tree, per decision:", "", "| Decision | Requests | Precision | Recall | F1 |",
          "|---|---|---|---|---|"]
    for c in ORDER:
        rec = t["recall"][c]
        L.append(f"| {c} | {res['test_decisions'][c]} | {t['precision'][c]:.0f}% | "
                 + ("–" if rec is None else f"{rec:.0f}%") + f" | {t['f1'][c]:.0f}% |")
    L += ["", "Decision tree, confusion matrix (rows = staff decision, columns = tree):", "",
          "| | " + " | ".join(ORDER) + " |", "|---|" + "---|" * len(ORDER)]
    L += [f"| **{c}** | " + " | ".join(str(v) for v in row) + " |"
          for c, row in zip(ORDER, t["confusion"], strict=True)]
    L += [""] + [f"- Tree vs {LABEL[m].lower()}: {d['diff']:+.1f} pts [95% CI {d['lo']:+.1f}, "
                 f"{d['hi']:+.1f}, resampling students]" for m, d in res["tree_vs"].items()]
    L += ["", "## The tree (trained on every development term)", "", "```", rules.rstrip(), "```"]
    (out / "final_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return res


def summary(res: dict) -> str:
    """One line to compare runs: the tree's k-fold test and train accuracy, balanced accuracy,
    the guess and the two term tests."""
    f = res["folds"]
    cv, fw, bw = f["dev-crossfit"], f["dev-forward"], f["dev-backward"]
    t = cv["models"]["tree"]
    guess = cv["models"]["majority"]["accuracy"]
    return (f"TREE  k-fold test {t['accuracy']:.1f}%  train {cv['tree_train_accuracy']:.1f}%  "
            f"balanced {t['balanced_accuracy']:.1f}%  | guess {guess:.1f}%  | "
            f"earlier->latest term {fw['models']['tree']['accuracy']:.1f}% "
            f"(guess {fw['models']['majority']['accuracy']:.1f}%)  "
            f"later->first term {bw['models']['tree']['accuracy']:.1f}% "
            f"(guess {bw['models']['majority']['accuracy']:.1f}%)  | depth {cv['depth_chosen']}")


LABEL = {"majority": "Always the most common decision", "tree": "Decision tree",
         "forest": "Random forest (reference)", "boosting": "Gradient boosting (reference)"}


def report(res: dict, rules: str) -> str:
    c = res["config"]
    weighted = c["weighting"] != "none"
    L = ["# Decision trees: one decision per request", "",
         "Prediction at form close; output = requested section / another section / new section / "
         "rejected. Development terms only (the locked test term's rows are dropped on reading). "
         "Sections staff opened after the form are removed from the options before any input is "
         "computed.", "",
         f"Settings: depths tried {c['depths']}, at least {c['min_samples_leaf']} requests per leaf, "
         f"weighting {c['weighting']}, seed {c['seed']}, {len(c['inputs'])} inputs"
         f"{', request-time schedules' if c.get('schedules') else ''}"
         f"{', department data' if c.get('department') else ''}.", "",
         "## Read this first", ""]
    for name in ("dev-forward", "dev-backward"):
        f = res["folds"].get(name)
        if f:
            d = f["tree_vs"]["majority"]
            verdict = "better than" if d["lo"] > 0 else "worse than" if d["hi"] < 0 else \
                "not clearly different from"
            L.append(f"- {name} ({f['description']}): the tree is {verdict} always predicting the "
                     f"most common decision ({d['diff']:+.1f} pts, 95% CI {d['lo']:+.1f} to "
                     f"{d['hi']:+.1f}).")
    rej = res["folds"]["dev-crossfit"]["test_decisions"]["rejected"]
    L += [f"- Rejected: {rej} requests in total"
          + (", too few to learn" if rej < 20 else "") + "; requests labelled \"not placed\" "
          "(possible silent rejections) are not in the training set (train_default, decision 54).",
          ("- Doubtful (flagged) labels are left out of training; every request is still scored."
           if c.get("train_without_flagged") else
           "- \"Without flagged labels\" leaves the flagged requests out of scoring only; the "
           "models are still trained on them."),
          "- The 5 folds keep each " + str(c.get("group_by", "student")) + "'s requests on one side"
          + (" (no course is in both training and test)." if c.get("group_by") == "course"
             else "."),
          "- When the tree predicts \"another section\", which section is not chosen yet (the "
          "DATA_SPEC rule is not implemented).", ""]
    for name, f in res["folds"].items():
        counts = ", ".join(f"{k} {v}" for k, v in f["test_decisions"].items())
        L += [f"## {name}: {f['description']}", "", f"Test requests by decision: {counts}.", ""]
        if f.get("train_decisions"):
            L += ["Training requests by decision: "
                  + ", ".join(f"{k} {v}" for k, v in f["train_decisions"].items()) + ".", ""]
        L += ["| Model | Requests | Accuracy | Balanced acc. | Macro F1 | Kappa | MCC | Harder cases | "
              "Without flagged labels |", "|---|---|---|---|---|---|---|---|---|"]
        for m, sc in f["models"].items():
            hard = "–" if sc["accuracy_harder"] is None else f"{sc['accuracy_harder']:.1f}"
            L.append(f"| {LABEL[m]} | {sc['requests']} | {sc['accuracy']:.1f} | "
                     f"{sc['balanced_accuracy']:.1f} | {sc['macro_f1']:.1f} | "
                     f"{sc.get('kappa', float('nan')):.2f} | {sc.get('mcc', float('nan')):.2f} | "
                     f"{hard} | {sc['accuracy_unflagged']:.1f} |")
        L.append("")
        t = f["models"].get("tree", {})
        if "confusion" in t:  # per decision and the confusion matrix (review of PR #49)
            L += ["Decision tree, per decision:", "", "| Decision | Requests | Precision | Recall | F1 |",
                  "|---|---|---|---|---|"]
            for d in ORDER:
                rec = t["recall"][d]
                L.append(f"| {d} | {f['test_decisions'][d]} | {t['precision'][d]:.0f}% | "
                         + ("–" if rec is None else f"{rec:.0f}%") + f" | {t['f1'][d]:.0f}% |")
            L += ["", "Decision tree, confusion matrix (rows = staff decision, columns = tree):", "",
                  "| | " + " | ".join(ORDER) + " |", "|---|" + "---|" * len(ORDER)]
            L += [f"| **{d}** | " + " | ".join(str(v) for v in row) + " |"
                  for d, row in zip(ORDER, t["confusion"], strict=True)]
            L.append("")
        for m, d in f["tree_vs"].items():
            L.append(f"- Tree vs {LABEL[m].lower()}: {d['diff']:+.1f} pts "
                     f"[95% CI {d['lo']:+.1f}, {d['hi']:+.1f}, resampling students]")
        if "tree_train_accuracy" in f:
            L.append(f"- Tree accuracy on its own training requests: {f['tree_train_accuracy']:.1f} "
                     f"(test: {f['models']['tree']['accuracy']:.1f}; a large gap = memorizing)")
        L += [f"- Depth chosen per training part: {f['depth_chosen']}; tree's first split: "
              f"{', '.join(f['tree_first_split'])}", ""]
    sc = res.get("season_comparison")
    if sc:
        L += ["## One model for both seasons, or one per season", "",
              f"{sc['description']}. Students who requested in both terms stay on one side. "
              "Per-season models do not use term_type (it is constant within a season). Each "
              "season has only one term of data, so a per-season model learns that term.", "",
              "| Test requests | Requests | Model | Accuracy: combined | Accuracy: per season | "
              "Balanced acc.: combined | Balanced acc.: per season |",
              "|---|---|---|---|---|---|---|"]
        for label, e in sc["seasons"].items():
            for m in ("majority", "tree", "forest"):
                c, s = e["models"][m]["combined"], e["models"][m]["per_season"]
                L.append(f"| {label} | {e['requests']} | {LABEL[m]} | {c['accuracy']:.1f} | "
                         f"{s['accuracy']:.1f} | {c['balanced_accuracy']:.1f} | "
                         f"{s['balanced_accuracy']:.1f} |")
        L.append("")
        for label, e in sc["seasons"].items():
            for m, d in e["per_season_minus_combined"].items():
                L.append(f"- {label}, {LABEL[m].lower()}: per season minus combined "
                         f"{d['diff']:+.1f} pts [95% CI {d['lo']:+.1f}, {d['hi']:+.1f}, "
                         "resampling students]")
        L += [f"- Depths chosen: combined {sc['depth_combined']}; per season "
              + "; ".join(f"{k} {v}" for k, v in sc["depth_season"].items()), ""]
    leaf_text = ("the weighted share of training requests per decision (class weights applied)"
                 if weighted else "the number of training requests per decision")
    L += ["Harder cases: the student's schedule is known and at least one other listed section is "
          "clash-free, so staff had a real choice.", "",
          f"## The tree trained on all development requests (depth {res['final_tree']['depth']}, "
          f"{res['final_tree']['leaves']} leaves)", "",
          f"Each leaf shows {leaf_text}, in the order "
          f"{', '.join(res['final_tree']['classes'])}. A split \"<= inf\" separates known from "
          "missing values: requests with the value missing go to the \"> inf\" side."
          + (f" The tree recommends \"new section\" only where at least {c['new_section_bar']:.0%} "
             "of a leaf's requests got one; elsewhere it gives the leaf's most common other "
             "decision (the printed class is the plain most common one)."
             if c.get("new_section_bar") else ""), "",
          "```", rules.rstrip(), "```", ""]
    if res.get("forest_importance_top"):
        L += ["## Inputs that matter most to the random forest", "",
              "Accuracy drop on held-out requests (cross-fit test parts, averaged) when one input "
              "is shuffled.", "", "| Input | Accuracy drop |", "|---|---|"]
        L += [f"| {k} | {v:.1f} pts |" for k, v in res["forest_importance_top"].items()]
        L += ["", "These show which inputs the models use, not what causes staff decisions."]
    return "\n".join(L) + "\n"

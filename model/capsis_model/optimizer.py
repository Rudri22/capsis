"""Joint decision for one term (SCRUM-11): pick at most one option per request so that shared seats are
respected, maximising total score minus the cost of added seats and new sections.

Solved exactly as an integer program with scipy's HiGHS MILP solver (OR-Tools CP-SAT is the Sprint 1
choice; the formulation is the same and switches over when OR-Tools is installed). Greedy is kept as the
explainable fallback.

Seat state for historical simulation: the department never exported seats free at request time (M06),
so free seats are reconstructed for evaluation only as
    free_s = published capacity - (final enrollment - students staff placed there through the form)
i.e. the seats taken by students who did not need a request. This uses post-decision data, so it is a
simulation input for scoring past terms, never a model feature.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

from .data import NEW, TERMS_ORDER


@dataclass
class OptimizerConfig:
    max_added_seats: int = 8  # per section (open question: department's real limit)
    seat_cost: float = 0.02  # objective cost per added seat
    new_section_cost: float = 0.25  # objective cost per new section opened
    new_section_capacity: int = 20  # used when a course has no published capacity
    max_new_sections: int | None = None  # per term: the department's budget (policy), set by staff
    forbid_clash: bool = True  # timetable clash = violation, so forbidden by default
    min_score: float = 0.0  # options scoring below this are never chosen
    assign_bonus: float = 1.0  # value of helping a student, added to every option's score, so the
    # optimizer first maximises students helped, then total score (proposal goal)


def free_seats(term: int, sections: pd.DataFrame, decisions: pd.DataFrame) -> pd.Series | None:
    s = sections[sections["term_code"] == term].drop_duplicates("crn").set_index("crn")
    if s["enrollment_post_decision"].notna().mean() < 0.5:
        return None
    placed = decisions[
        (decisions["term_code"] == term) & decisions["outcome"].astype(str).str.startswith("placed")
    ]
    by_crn = pd.to_numeric(placed["placed_crn"], errors="coerce").value_counts()
    occ = s["enrollment_post_decision"].fillna(0) - by_crn.reindex(s.index).fillna(0)
    return (s["capacity"].fillna(0) - occ.clip(lower=0)).clip(lower=0)


def new_section_budget(term: int, decisions: pd.DataFrame, mode: str) -> int | None:
    """Courses that may get a new section this term (policy, normally entered by staff).

    previous: courses that got one in the term before (known before this term starts).
    actual: courses that got one this term, standing in for the budget staff would enter; an
        aggregate of this term's decisions, so report it as a reference, never as the headline.
    """
    if mode == "none":
        return None
    if mode == "previous":
        earlier = [t for t in TERMS_ORDER if t < term]
        if not earlier:
            return None
        term = earlier[-1]
    d = decisions[(decisions["term_code"] == term) & decisions["train_default"]]
    return int(d.loc[d["outcome"] == "placed_new_section", "course"].nunique())


def solve(
    frame: pd.DataFrame,
    scores: np.ndarray,
    free: pd.Series,
    cfg: OptimizerConfig | None = None,
    sections: pd.DataFrame | None = None,
    rooms: dict | None = None,
) -> pd.DataFrame:
    """frame: option rows of one term (request_id, option_id, course, clash_minutes...). Returns the rows with
    a `chosen` 0/1 column and per-section added seats in .attrs['added'] and new sections in .attrs['new'].
    rooms: optional {(crn, ...): free seats} for sections sharing a room (seats.room_limits)."""
    cfg = cfg or OptimizerConfig()
    f = frame.reset_index(drop=True).copy()
    f["score"] = scores
    f["crn"] = pd.to_numeric(f["option_id"].where(f["option_id"] != NEW), errors="coerce")
    allowed = f["score"] >= cfg.min_score
    if cfg.forbid_clash:
        allowed &= ~(pd.to_numeric(f["clash_minutes"], errors="coerce").fillna(0) > 0)
    # sections with unknown seat state are treated as having no free seats beyond expansion
    crns = sorted(f.loc[f["crn"].notna(), "crn"].astype(int).unique())
    courses = sorted(f.loc[f["option_id"] == NEW, "course"].unique())
    reqs = list(dict.fromkeys(f["request_id"]))
    groups = [(g, s) for g, s in (rooms or {}).items() if set(g) & set(crns)]
    nx, nd, ny = len(f), len(crns), len(courses)
    n = nx + nd + ny
    c = np.concatenate(
        [
            -(cfg.assign_bonus + f["score"].to_numpy()),
            np.full(nd, cfg.seat_cost),
            np.full(ny, cfg.new_section_cost),
        ]
    )
    lb = np.zeros(n)
    ub = np.concatenate(
        [allowed.astype(float).to_numpy(), np.full(nd, cfg.max_added_seats), np.ones(ny)]
    )
    integrality = np.ones(n)
    lo, hi = [], []
    budget = cfg.max_new_sections is not None and ny > 0
    A = lil_matrix((len(reqs) + nd + ny + len(groups) + int(budget), n))
    r_index = {r: i for i, r in enumerate(reqs)}
    for j, rid in enumerate(f["request_id"]):
        A[r_index[rid], j] = 1
    lo += [0] * len(reqs)
    hi += [1] * len(reqs)
    base = len(reqs)
    crn_pos = {crn: base + k for k, crn in enumerate(crns)}
    for j, crn in enumerate(f["crn"]):
        if pd.notna(crn):
            A[crn_pos[int(crn)], j] = 1
    for k, crn in enumerate(crns):
        A[base + k, nx + k] = -1
        lo.append(-np.inf)
        hi.append(float(free.get(crn, 0.0)) if free is not None else 0.0)
    base2 = base + nd
    cap_new = {}
    if sections is not None:
        cap_new = sections.groupby("course")["capacity"].median().to_dict()
    for k, course in enumerate(courses):
        rowi = base2 + k
        for j in np.where(f["option_id"].to_numpy() == NEW)[0]:
            if f.at[j, "course"] == course:
                A[rowi, j] = 1
        cap = cap_new.get(course, np.nan)
        A[rowi, nx + nd + k] = -(cap if pd.notna(cap) and cap > 0 else cfg.new_section_capacity)
        lo.append(-np.inf)
        hi.append(0.0)
    # students placed into sections sharing one room at one time stay within its free seats
    base3 = base2 + ny
    for k, (group, seats) in enumerate(groups):
        for j in np.where(f["crn"].isin(group).to_numpy())[0]:
            A[base3 + k, j] = 1
        lo.append(-np.inf)
        hi.append(float(seats))
    # courses that get a new section stay within the term's budget
    if budget:
        for k in range(ny):
            A[base3 + len(groups), nx + nd + k] = 1
        lo.append(-np.inf)
        hi.append(float(cfg.max_new_sections))
    res = milp(
        c,
        integrality=integrality,
        bounds=Bounds(lb, ub),
        constraints=LinearConstraint(A.tocsr(), np.array(lo, float), np.array(hi, float)),
        options={"time_limit": 60},
    )
    if res.x is None:
        raise RuntimeError(f"optimizer failed: {res.message}")
    x = np.round(res.x).astype(int)
    f["chosen"] = x[:nx]
    f.attrs["added"] = {crn: int(v) for crn, v in zip(crns, x[nx : nx + nd], strict=False) if v}
    f.attrs["new"] = [course for course, v in zip(courses, x[nx + nd :], strict=False) if v]
    f.attrs["status"] = res.message
    return f


def greedy(
    frame: pd.DataFrame,
    scores: np.ndarray,
    free: pd.Series,
    cfg: OptimizerConfig | None = None,
) -> pd.DataFrame:
    """Fallback: accept the highest-scored options first while seats (plus allowed additions) last."""
    cfg = cfg or OptimizerConfig()
    f = frame.reset_index(drop=True).copy()
    f["score"] = scores
    f["chosen"] = 0
    left = {
        int(k): float(v) + cfg.max_added_seats
        for k, v in (free.items() if free is not None else [])
    }
    new_left = {}
    done = set()
    clash = pd.to_numeric(f["clash_minutes"], errors="coerce").fillna(0) > 0
    for j in np.argsort(-f["score"].to_numpy()):
        rid, oid = f.at[j, "request_id"], f.at[j, "option_id"]
        if rid in done or (cfg.forbid_clash and clash[j]) or f.at[j, "score"] < cfg.min_score:
            continue
        if oid == NEW:
            key = f.at[j, "course"]
            if new_left.setdefault(key, cfg.new_section_capacity) <= 0:
                continue
            new_left[key] -= 1
        else:
            crn = int(oid)
            if left.get(crn, 0) <= 0:
                continue
            left[crn] -= 1
        f.at[j, "chosen"] = 1
        done.add(rid)
    return f

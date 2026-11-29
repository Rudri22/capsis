"""Joint decision for one term (SCRUM-11): pick at most one option per request so that shared seats are
respected, maximising total score minus the cost of added seats and new sections.

This is a research-table adapter to web/capsis_allocation, the same engine the
website uses. There is no alternate solver or greedy path. Placements, priority,
score/cost, balance and stable order are optimized in separate locked stages.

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

from .data import NEW, TERMS_ORDER
from .research_allocation import allocate_rows


@dataclass
class OptimizerConfig:
    max_added_seats: int = 8  # per section (open question: department's real limit)
    seat_cost: float = 0.02  # objective cost per added seat
    new_section_cost: float = 0.25  # objective cost per new section opened
    new_section_capacity: int = 20  # used when a course has no published capacity
    max_new_sections: int | None = None  # per term: the department's budget (policy), set by staff
    forbid_clash: bool = True  # timetable clash = violation, so forbidden by default
    allow_unknown_timing: bool = False  # explicit permissive historical simulation only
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
    clash = pd.to_numeric(f["clash_minutes"], errors="coerce").replace([np.inf, -np.inf], np.nan)
    clash = clash.where(clash.ge(0))
    f["clash_minutes"] = clash
    allowed &= clash.notna() | cfg.allow_unknown_timing
    if cfg.forbid_clash:
        allowed &= clash.eq(0) | (clash.isna() & cfg.allow_unknown_timing)
    f["allocation_evidence_status"] = np.select(
        [f.option_id.eq(NEW), clash.isna()],
        ["advisory_new_section", "pending_unknown_timing"], default="historical_timing_observed",
    )
    f["value"] = cfg.assign_bonus + f["score"]
    allowed &= f["value"] > 0
    conflicts = []
    timed_columns = {"days", "start_minute", "end_minute"} <= set(f)
    if "student" in f:
        for _, group in f.groupby("student"):
            for offset, a in enumerate(group.index):
                for b in group.index[offset + 1 :]:
                    x, y = f.loc[a], f.loc[b]
                    if x.request_id == y.request_id:
                        continue
                    same_course = x.course == y.course
                    timed = (
                        timed_columns
                        and isinstance(x.days, str)
                        and isinstance(y.days, str)
                        and set(x.days) & set(y.days)
                        and all(
                            pd.notna(v)
                            for v in (x.start_minute, x.end_minute, y.start_minute, y.end_minute)
                        )
                    )
                    if same_course or (
                        cfg.forbid_clash
                        and timed
                        and max(x.start_minute, y.start_minute) < min(x.end_minute, y.end_minute)
                    ):
                        conflicts.append((a, b))
    return allocate_rows(
        f,
        free,
        max_added=cfg.max_added_seats,
        seat_cost=cfg.seat_cost,
        new_cost=cfg.new_section_cost,
        new_capacity=cfg.new_section_capacity,
        max_new_sections=cfg.max_new_sections,
        rooms=rooms,
        allowed=allowed.to_numpy(),
        conflicts=conflicts,
        sections=sections,
    )


def greedy(
    frame: pd.DataFrame,
    scores: np.ndarray,
    free: pd.Series,
    cfg: OptimizerConfig | None = None,
) -> pd.DataFrame:
    """Compatibility alias. All callers now use the same constraint-safe allocator."""
    return solve(frame, scores, free, cfg)


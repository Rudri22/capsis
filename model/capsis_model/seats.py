"""Seat limits for the optimizer from the Resis section inventory (data/resis/, pulled 30 Oct 2026).

Resis has no department seat budget (its README: extra seats given are "historical only and not a
budget"), so two limits are derived from it:

- Room: students placed into sections that meet in the same room at the same time cannot exceed
  that room's free seats. As in optimizer.free_seats, the room's occupancy before the decisions is
  reconstructed as final group enrollment minus the students staff placed there through the form:
  a simulation input for scoring past terms, never a model feature. Rooms whose final enrollment
  already exceeds their size (labs possibly split, overflow) are skipped: the department itself
  did not treat them as the limit.
- Added seats per section: the 90th percentile of the extra seats (enrolled over public limit)
  staff gave in requested sections of the development terms only, so the locked test term does
  not set it.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .data import DEV_TERMS

CAP_QUANTILE = 0.9


def load_resis(resis_dir: str | Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    d = Path(resis_dir)
    return pd.read_csv(d / "sections.csv"), pd.read_csv(d / "meetings.csv")


def dev_seat_cap(sections: pd.DataFrame) -> int:
    """Added seats per section staff stayed within in 90% of requested development-term sections."""
    d = sections[sections["term_code"].isin(DEV_TERMS) & (sections["capacity_requests"] > 0)]
    return int(np.ceil(d["extra_seats_given_historical"].quantile(CAP_QUANTILE)))


def room_limits(term: int, meetings: pd.DataFrame, decisions: pd.DataFrame) -> dict:
    """{(crn, ...): free seats} for each group of sections sharing a room at one time."""
    m = meetings[(meetings["term_code"] == term) & meetings["room_capacity"].notna()]
    placed = decisions[
        (decisions["term_code"] == term) & decisions["outcome"].astype(str).str.startswith("placed")
    ]
    by_crn = pd.to_numeric(placed["placed_crn"], errors="coerce").value_counts()
    limits = {}
    for r in m.itertuples():
        if r.group_enrolled > r.room_capacity:
            continue
        crns = tuple(sorted(int(c) for c in str(r.group_crns).split()))
        before = r.group_enrolled - sum(by_crn.get(c, 0) for c in crns)
        seats = max(r.room_capacity - max(before, 0), 0)
        limits[crns] = min(limits.get(crns, np.inf), seats)
    return limits

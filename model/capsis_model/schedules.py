"""Students' schedules at request time, as inputs for every model.

The copies come from the pipeline (python -m capsis_data.request_time): final schedules without
the sections granted by override decisions. The department confirmed on 2 November 2026 that
these are the schedules at request time. The export covers requesting students only, so a
section's count is the number of requesting students already in it, not its full occupancy.

Same information for every model: gradient boosting with graph features gets two columns, the
GNN gets the same schedules as student -registered-> section edges (gnn.build_feature_graph).
Students without a schedule are unknown (NaN), not empty.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

PROVENANCE = "partial_reconstruction_from_final"  # tag written by capsis_data.request_time
SCHEDULE_FEATURES = ["section_registered_requesters", "student_registered_sections"]


def load_schedules(path: str | Path) -> pd.DataFrame:
    """The copied schedules (term_code, student, crn); refuses any other schedule table."""
    s = pd.read_csv(Path(path) / "schedules_without_granted_sections.csv", dtype=str,
                    keep_default_na=False)
    if "schedule_provenance" not in s or not s["schedule_provenance"].eq(PROVENANCE).all():
        raise ValueError("expected the request-time schedule copies from capsis_data.request_time")
    return s[["term_code", "student", "crn", "schedule_provenance"]].drop_duplicates()


def schedule_features(frame: pd.DataFrame, schedules: pd.DataFrame) -> pd.DataFrame:
    """Add SCHEDULE_FEATURES: requesting students registered in the option's section at request
    time (NaN for a new section), and sections in the student's own schedule (NaN if unknown)."""
    f = frame.copy()
    term = f["term_code"].astype(str)
    per_section = schedules.groupby(["term_code", "crn"]).size()
    per_student = schedules.groupby(["term_code", "student"]).size()
    sec = pd.MultiIndex.from_arrays([term, f["option_id"].astype(str)])
    stu = pd.MultiIndex.from_arrays([term, f["student"].astype(str)])
    n_sec = per_section.reindex(sec).fillna(0).to_numpy(dtype=float)
    is_new = ~f["option_id"].astype(str).str.fullmatch(r"\d+")
    f["section_registered_requesters"] = np.where(is_new, np.nan, n_sec)
    f["student_registered_sections"] = per_student.reindex(stu).to_numpy(dtype=float)
    return f

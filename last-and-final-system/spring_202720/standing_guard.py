"""
Standing-based catalogue guard (option 2 -- no transcripts available).

Rationale
---------
Some requests are catalogue-impossible: the student's class standing is too low
for them to have completed the course's prerequisite chain (e.g. an E1 sophomore
requesting EECE 490, which needs 330 -> 290 -> 210). Without transcripts we
cannot check prerequisites directly, so we use the department's OWN placement
history as the ground truth for the minimum standing each course admits.

Rule
----
For every course with a solid placement history (>= MIN_N students the department
actually placed), compute the minimum class standing ever placed = the course's
"standing floor". A new request is rejected ONLY if the student's standing is
strictly below that floor. Courses with thin/no history are left to the model,
never auto-rejected on no evidence.

This never contradicts a decision the department has actually made, because the
floor is by construction <= every standing it has placed.
"""
import re
import pandas as pd

MIN_N = 5  # minimum placements before a course's floor is trusted
PLACED = {"requested section", "another section", "new section"}
YEAR = {1: "E1", 2: "E2", 3: "E3", 4: "E4", 5: "GR", 6: "PhD"}


def build_floors(training_df, min_n=MIN_N):
    """Return {course: min_standing_placed} for courses with >= min_n placements."""
    t = training_df.copy()
    t["_lvl"] = pd.to_numeric(t["class_level"], errors="coerce")
    placed = t[t["decision"].isin(PLACED)]
    g = placed.groupby("course")["_lvl"]
    floors = {}
    for course, grp in g:
        if grp.notna().sum() >= min_n:
            floors[course] = grp.min()
    return floors


def load_floors(path=None):
    """Load the precomputed standing floors committed alongside this script, so
    the guard is self-contained and does not need the training pickle at run time.
    """
    from pathlib import Path as _P
    path = path or _P(__file__).with_name("standing_floors.csv")
    f = pd.read_csv(path)
    return dict(zip(f["course"], f["standing_floor"]))


def apply_guard(pred_df, floors, course_col="Course", std_col="Student year",
                rec_col="Model recommendation", why_col="Why the model decided this"):
    """Override recommendations for requests below their course's standing floor.

    Returns (corrected_df, rejections_df).
    """
    df = pred_df.copy()
    lvl_of = {v: k for k, v in YEAR.items()}
    df["_lvl"] = df[std_col].map(lvl_of)
    df["_floor"] = df[course_col].map(floors)

    mask = df["_floor"].notna() & df["_lvl"].notna() & (df["_lvl"] < df["_floor"])
    for i in df.index[mask]:
        floor_yr = YEAR.get(int(df.at[i, "_floor"]), "?")
        df.at[i, rec_col] = "rejected (catalogue: standing)"
        df.at[i, why_col] = (
            "Overridden by the catalogue guard:\n"
            f"• the student's standing ({df.at[i, std_col]}) is below the lowest "
            f"the department has ever placed into this course ({floor_yr})\n"
            "• at this standing the student cannot yet have the prerequisites, "
            "so the request is rejected regardless of what the model suggested"
        )
    rejections = df.loc[mask, [course_col, std_col, "_floor"]].copy()
    rejections["dept_floor"] = rejections["_floor"].map(lambda x: YEAR.get(int(x)))
    return df.drop(columns=["_lvl", "_floor"]), rejections


if __name__ == "__main__":
    import os
    from pathlib import Path as _P
    SB = os.environ.get("CAPSIS_SPRING_BUILD", str(_P(__file__).with_name("build")))
    # prefer the committed floors table; fall back to recomputing from training
    try:
        floors = load_floors()
    except FileNotFoundError:
        ROOT = os.environ.get("CAPSIS_ROOT", "/home/claude/local/capsis")
        floors = build_floors(pd.read_pickle(
            f"{ROOT}/local-output/selected-system-11/updated/training_updated.pkl"))
    pred = pd.read_csv(f"{SB}/features/spring_predictions.csv")
    before = pred["Model recommendation"].value_counts().to_dict()
    corrected, rej = apply_guard(pred, floors)
    out = f"{SB}/features/spring_predictions_guarded.csv"
    corrected.to_csv(out, index=False)
    print(f"standing floors trusted for {len(floors)} courses (>= {MIN_N} placements)")
    print(f"guard rejected {len(rej)} of {len(pred)} requests")
    print(rej.drop(columns=['_floor']).to_string(index=False))
    print("\ndistribution before:", before)
    print("distribution after :", corrected["Model recommendation"].value_counts().to_dict())
    print("wrote", out)

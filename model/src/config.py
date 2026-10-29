"""Central settings for CAP-SIS GNN. Every other module imports from here."""

import os
from pathlib import Path

# ---- Paths -------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent  # project folder
CLEAN_DIR = Path(os.environ.get("CAPSIS_CLEAN_DIR", ROOT / "data" / "clean")).expanduser()
PROCESSED_DIR = ROOT / "data" / "processed"  # graphs and feature tables we build
OUTPUT_DIR = ROOT / "outputs"
SYNTHETIC_DIR = ROOT / "data" / "synthetic"

# ---- Terms -------------------------------------------------------------
# Every clean table carries term_code; filter on it to split (SCRUM-10, section 3).
DEV_TERMS = ("202520", "202610")  # Spring 2024-25, Fall 2025-26: leave-one-term-out model selection
TEST_TERM = "202620"  # Spring 2025-26: locked test, scored once at the end
# 202710 (Fall 2026-27) is still in progress and is not used.

CLEAN_FILES = {  # file name inside data/clean/
    "requests": "requests.csv",  # student x course request
    "decisions": "decisions.csv",  # one label per request (outcome, train_default)
    "options": "options.csv",  # request x candidate section: features + label
    "sections": "sections.csv",  # one row per CRN
    "meetings": "meetings.csv",  # lecture / recitation / lab times
    "enrollments": "enrollments.csv",  # final student schedules: labels only, never features
    "overrides": "overrides.csv",  # overrides granted: labels only, never features
}
# enrollments, enrollment_meetings and overrides are post-decision:
# labels and clash checks only, never model features (leakage).

# ---- Labels ------------------------------------------------------------
# Default evaluation uses the same staff-recorded train_default labels as the baseline.
# The four enrichment switches below are OFF by default so training/model comparisons share
# one ground truth. Turn them on only for a separately reported sensitivity experiment.
# Staff left many requests without a written decision. When the student's final schedule
# exists but does not contain the requested course (and they were not moved to another
# course), count the request as not placed: every option 0, like a rejection.
# Set to False to train on staff-recorded decisions only (SCRUM-7's original rule).
NOT_PLACED_AS_REJECTED = False
# Staff wrote "already registered" when the student was in the course before they looked.
# Label those with the one section the final schedule shows (requested or alternative).
ALREADY_REGISTERED_FROM_SCHEDULE = False
# Staff sometimes sent the student to a different course (EECE 641 -> EECE 798K). Every request
# gets an extra OTHER option for that action, labelled 1 when it happened.
OTHER_COURSE_OPTION = False
# Cross-listed sections are one class under two codes (EECE 493 sec 2 = EECE 693 sec 1: same
# title, days, time, room, instructor). A request naming or placed in the other code's CRN counts
# as that class's CRN in the requested course.
MERGE_CROSS_LISTED = False
# Requests with no evidence at all (pipeline outcome "unresolved": no staff decision, the student
# is in no final schedule, no override for the course) are removed from every table the loader reads.
DROP_NO_EVIDENCE = True


def clean_path(key: str) -> Path:
    return CLEAN_DIR / CLEAN_FILES[key]


# ---- Synthetic augmentation -------------------------------------------
# Synthetic rows may supplement development training only. They are never part of the
# locked test set and are disabled unless a training command explicitly requests them.
INCLUDE_SYNTHETIC_TRAINING = False

# ---- Privacy -----------------------------------------------------------
# The pipeline already applies keyed HMAC pseudonyms. Consume those unchanged;
# raw IDs, hashing keys and the encrypted vault must never enter this model folder.

# ---- Reproducibility and model settings --------------------------------
SEED = 42
INNER_FOLDS = 5  # stratified, student-grouped CV inside each training set
CLASS_WEIGHT_CAP = 10  # inverse-frequency outcome weights, at most 10x the most common class
HIDDEN_DIM = 32
NUM_LAYERS = 2
DROPOUT = 0.3
LR = 0.01
WEIGHT_DECAY = 5e-4
MAX_EPOCHS = 200
PATIENCE = 30  # early-stopping patience, in epochs

for d in (PROCESSED_DIR, OUTPUT_DIR):
    d.mkdir(parents=True, exist_ok=True)

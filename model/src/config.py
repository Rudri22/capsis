"""Central settings for CAP-SIS GNN. Every other module imports from here."""
import os
from pathlib import Path

# ---- Paths -------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent      # project folder
CLEAN_DIR = ROOT / "data" / "clean"                # CAP-SIS clean CSVs, all terms stacked
PROCESSED_DIR = ROOT / "data" / "processed"        # graphs and feature tables we build
OUTPUT_DIR = ROOT / "outputs"

# ---- Terms -------------------------------------------------------------
# Every clean table carries term_code; filter on it to split.
TRAIN_TERM = "202520"   # Spring 2024-2025: train + validation
TEST_TERM = "202620"    # Spring 2025-2026: test only, touched once on Day 3

CLEAN_FILES = {         # file name inside data/clean/
    "requests": "requests.csv",      # student x course request
    "decisions": "decisions.csv",    # one label per request (outcome, train_default)
    "options": "options.csv",        # request x candidate section: features + label
    "sections": "sections.csv",      # one row per CRN
    "meetings": "meetings.csv",      # lecture / recitation / lab times
}
# enrollments, enrollment_meetings and overrides are post-decision:
# labels and clash checks only, never model features (leakage).

def clean_path(key: str) -> Path:
    return CLEAN_DIR / CLEAN_FILES[key]

# ---- Privacy -----------------------------------------------------------
# Student IDs are replaced by a salted hash in load_data.py.
# Set your own secret salt once per machine:  setx CAPSIS_SALT "some-long-random-text"
ID_SALT = os.environ.get("CAPSIS_SALT", "change-me-locally")

# ---- Reproducibility and model settings --------------------------------
SEED = 42
VAL_FRACTION = 0.2      # share of TRAIN_TERM students held out for validation
HIDDEN_DIM = 32
NUM_LAYERS = 2
DROPOUT = 0.3
LR = 0.01
WEIGHT_DECAY = 5e-4
MAX_EPOCHS = 200
PATIENCE = 30           # early-stopping patience, in epochs

for d in (PROCESSED_DIR, OUTPUT_DIR):
    d.mkdir(parents=True, exist_ok=True)

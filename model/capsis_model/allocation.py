"""Import the repository's single allocation engine (no Django dependency).

The canonical package lives under web so both existing Docker images include it.
Model tools run from a full repository checkout, as do catalogue feature readers.
"""

import sys
from pathlib import Path

WEB = str(Path(__file__).resolve().parents[2] / "web")
if WEB not in sys.path:
    sys.path.insert(0, WEB)

from capsis_allocation import (  # noqa: E402,F401
    AllocationError,
    AllocationTimeout,
    Candidate,
    Resource,
    SeniorSeatPreference,
    allocate,
)
from capsis_allocation.eligibility import major_matches  # noqa: E402,F401

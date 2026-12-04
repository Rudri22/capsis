"""Unfitted requested-first capacity comparator; never a deployed classifier."""

import math

INPUTS = ("asked_room_seats_left_at_open", "clash_free_alternatives", "course_unmet_room")


def _known_number(value):
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def capacity_rule(row):
    """Keep the requested route unless it is known full; then try an alternative.

    Unknown requested occupancy retains the preference for the common downstream
    evidence checks; it is not interpreted as zero capacity. If no alternative
    fits, positive unmet room demand routes to new-section review; otherwise to
    rejection review. Neither review category executes a rejection or new section.
    Natural zero/count boundaries are fixed; no parameters are learned or tuned.
    """
    asked, alternatives, unmet = (_known_number(row[name]) for name in INPUTS)
    if asked is None or asked > 0:
        return "requested section"
    if alternatives is None:
        return "new section"
    if alternatives > 0:
        return "another section"
    return "new section" if unmet is None or unmet > 0 else "rejected"

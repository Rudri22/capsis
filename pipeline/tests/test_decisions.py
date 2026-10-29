"""Staff-note decoder, checked on wordings seen in the four terms (no student data)."""

import pytest

from capsis_data.decisions import decode, decode_text

CASES = [
    # text, course number, status, crn, section, new section
    ("Capacity added by ID - Email sent", 430, "placed", None, None, False),
    ("Capacity added by ID - Email sent - 21226", 321, "placed", "21226", None, False),
    ("Class restriction Removed", 330, "placed", None, None, False),
    ("Registered in M11, 21163", 410, "placed", "21163", None, False),
    ("opened new sec 3, registered", 461, "placed", None, "3", True),
    ("give new sec 4 crn 13293", 455, "placed", "13293", "4", True),
    ("give sec 3 crn 11357", 330, "placed", "11357", "3", False),
    ("give sec 4 at 10 - has Stat 230 at 9 and 11", 310, "placed", None, "4", False),
    ("accommodated in sec 1", 455, "placed", None, "1", False),
    ("accomodated in sec 2", 439, "placed", None, "2", False),
    ("we added capacity in sec 2", 430, "placed", None, "2", False),
    ("capacity given", 442, "placed", None, None, False),
    ("sec 9", 310, "placed", None, "9", False),
    ("SEC 4", 451, "placed", None, "4", False),
    ("Rejected - no REQ - he was requested to pass by dept.", 462, "rejected", None, None, False),
    ("reject", 435, "rejected", None, None, False),
    ("Reject - No Pre-req", 460, "rejected", None, None, False),
    ("request denied - already registered", 310, "already_registered", None, None, False),
    ("already registered in sec 2", 332, "already_registered", None, "2", False),
    ("already reg in Section 3", 290, "already_registered", None, "3", False),
    ("Duplicate", 230, "duplicate", None, None, False),
    ("duplicate", 480, "duplicate", None, None, False),
    ("he doesn't want it", 503, "withdrawn", None, None, False),
    ("Pending - Consent of instructor - Email sent", 693, "pending", None, None, False),
    ("1 - check which section he fits after checking O", 380, "pending", None, None, False),
    ("Seats already available", 490, "seats_available", None, None, False),
    ("informed him of available seats", 503, "seats_available", None, None, False),
    ("Register in secion 3 - Cap added", 330, "placed", None, "3", False),
    ("11421", 435, "placed", "11421", None, False),
    ("done in new sec 12", 230, "placed", None, "12", True),
    ("sec 2,3", 435, "no_decision", None, None, False),  # list of the student's options
    ("sec 1 or 2", 380, "no_decision", None, None, False),
]


@pytest.mark.parametrize("text,num,status,crn,section,new", CASES)
def test_decode_text(text, num, status, crn, section, new):
    d = decode_text(text, num)
    assert (d.status, d.crn, d.section, d.new_section) == (status, crn, section, new), text


def test_staff_shuffle_into_another_course_is_flagged():
    d = decode_text("Shuffle schedule - capacity given in EECE 320 in section 4 at 11:30", 310)
    assert d.status == "placed" and d.other_course


def test_combined_texts_most_decisive_and_most_specific_wins():
    d = decode(
        [("Feedback - Class", "give sec 2 crn 11389"), ("Email sent", "capacity given")], 442
    )
    assert (d.status, d.crn, d.section) == ("placed", "11389", "2")
    assert d.evidence == ["Feedback - Class", "Email sent"]
    d = decode(
        [("Points - Class", "sec 2, 4"), ("Feedback - Class", "already registered in sec 3")], 442
    )
    assert (d.status, d.section) == ("already_registered", "3")


def test_conflict_is_flagged():
    d = decode([("A", "reject"), ("B", "accommodated in sec 1")], 435)
    assert d.status == "rejected" and d.conflict


def test_nothing_written():
    assert decode([], 430).status == "no_decision"
    assert decode([("Column1", "   ")], 430).status == "no_decision"

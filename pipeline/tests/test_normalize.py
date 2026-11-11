"""Normalisers, checked on formats found in the four terms' files."""

import pytest

from capsis_data import normalize as nz


def test_sunday_day_codes_are_not_dropped():
    assert nz.days("U") == "U"
    assert nz.days("R, U") == "RU"


@pytest.mark.parametrize(
    "raw,code,other",
    [
        ("EECE 430", "EECE 430", None),
        ("EECE 798K / MECH 798M", "EECE 798K", "MECH 798M"),
        ("eece503n", "EECE 503N", None),
        ("EECE 321L", "EECE 321L", None),
        ("430", "EECE 430", None),
    ],
)
def test_course(raw, code, other):
    assert nz.course(raw) == (code, other)


@pytest.mark.parametrize(
    "raw,code,level",
    [
        ("E3", "E3", 3),
        ("E3\xa0", "E3", 3),
        ("E2 going to E3", "E3", 3),
        ("Current E4", "E4", 4),
        ("GR", "GR", 5),
        ("PhD", "PhD", 6),
    ],
)
def test_class_is_the_class_during_the_requested_term(raw, code, level):
    assert nz.class_code(raw) == (code, level)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("21103", "21103"),
        ("\xa011301", "11301"),
        ("\xa0 11304", "11304"),
        (21103.0, "21103"),
        ("1138", None),
        ("111424", None),
        ("21212/21214", None),
        (None, None),
    ],
)
def test_crn(raw, expected):
    assert nz.crn(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("8:00-8:50", (480, 530)),
        (" 14:00-15:15", (840, 915)),
        ("3:30-5:15", (930, 1035)),
        ("12:30-1:45", (750, 825)),
        ("TBA", (None, None)),
    ],
)
def test_time_range(raw, expected):
    assert nz.time_range(raw) == expected


@pytest.mark.parametrize(
    "raw,expected", [("M,W,F", "MWF"), ("T,R", "TR"), ("WF", "WF"), ("TBA", None)]
)
def test_days(raw, expected):
    assert nz.days(raw) == expected


def test_capacity_cells():
    assert nz.first_int("37") == (37, False)
    assert nz.first_int("37+5 42(+5 later)") == (37, True)


def test_student_id_and_banner_time():
    assert nz.student_id(202312345.0) == "202312345"
    assert nz.student_id("12345") is None
    assert nz.banner_time("930") == 570 and nz.banner_time("1400") == 840


def test_back_to_back_is_not_a_clash():
    assert nz.overlap_minutes(("MWF", 480, 530), ("MWF", 530, 580)) == 0
    assert nz.overlap_minutes(("MWF", 480, 530), ("WF", 500, 560)) == 30 * 2

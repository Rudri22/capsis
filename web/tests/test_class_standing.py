"""One class-standing mapping for the form, uploads and registration files."""

from core.imports import CLASSES


def test_aub_codes_follow_the_engineering_years():
    assert [CLASSES[c] for c in ("SO", "JR", "SR", "S4")] == [
        ("E1", 1),
        ("E2", 2),
        ("E3", 3),
        ("E4", 4),
    ]
    assert all(CLASSES[f"E{n}"] == (f"E{n}", n) for n in range(1, 5))
    assert CLASSES["GR"] == CLASSES["GRADUATE"] == ("GR", 5)
    assert CLASSES["PH"] == CLASSES["PHD"] == ("PhD", 6)

"""SCRUM-50: feasibility rules engine. Each rule is tested with the pass and fail example written
in SCRUM-13 (feasibility_rules.md, real CRNs from the Spring 2025-26 timetable, hypothetical
students), plus the edge cases most likely to break: cross-listed sections and lab/recitation
components."""

from dataclasses import replace

import pandas as pd
import pytest

from capsis_model import metrics as M
from capsis_model.feasibility import (
    FAIL,
    NEW,
    ORDER,
    PASS,
    SEAT,
    SKIP,
    SWAP,
    WARN,
    Availability,
    ConfigError,
    Meeting,
    Option,
    Request,
    Restriction,
    Section,
    Student,
    Swap,
    TermData,
    check,
    course_codes,
    failures,
    is_feasible,
    load_config,
    v_acad,
)
from capsis_model.feasibility.config import DEFAULT_PATH, parse
from capsis_model.feasibility.tables import Checker

CFG = load_config()
HARD = CFG.with_modes(**{r: "hard" for r in ORDER})


def t(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def sec(crn, course, *meets, number=None, cap=None, enrol=None, room=None, room_cap=None,
        instructor=None, cross=None, credits=None):
    """meets: ("TR", "9:30", "10:45") or ("M", "14:00", "15:45", "lab")."""
    meetings = tuple(
        Meeting(m[0], t(m[1]), t(m[2]), m[3] if len(m) > 3 else "lecture", room) for m in meets
    )
    return Section(crn, course, meetings, cross, number, cap, enrol, room, room_cap, instructor,
                   credits)


def student(*regs, **kw):
    return Student("S-test", registrations=tuple(regs), **kw)


def req(course, *regs, crn=None, petition=False, **kw):
    return Request("R-1", student(*regs, **kw), course, crn, petition)


def result(results, rule):
    return next(r for r in results if r.rule == rule)


def run(request, option, term=None, cfg=HARD, rule=None):
    out = check(request, option, term or TermData(), cfg, stop_on_fail=False)
    return result(out, rule) if rule else out


# Sections from the SCRUM-13 examples.
EECE290_4 = sec("21215", "EECE 290", ("MWF", "10:00", "10:50"), number="4", cap=37, enrol=16)
EECE290_1 = sec("21212", "EECE 290", ("MWF", "9:00", "9:50"), number="1", cap=37, enrol=41)
EECE311_3 = sec("21219", "EECE 311", ("MWF", "9:00", "9:50"), number="3", cap=40, enrol=22)
EECE311_4 = sec("21220", "EECE 311", ("MWF", "10:00", "10:50"), number="4", cap=40, enrol=30)
EECE230_6 = sec("21201", "EECE 230", ("TR", "9:30", "10:45"), ("M", "14:00", "15:45", "lab"),
                number="6")
EECE230_1 = sec("21194", "EECE 230", ("MWF", "8:00", "8:50"), ("M", "14:00", "15:45", "lab"),
                number="1")
EECE350_2 = sec("21252", "EECE 350", ("TR", "8:00", "9:15"), number="2")
EECE321_5 = sec("21226", "EECE 321", ("TR", "9:30", "10:45"), number="5")
EECE321L_2 = sec("21233", "EECE 321L", ("M", "14:00", "16:45", "lab"), number="2")
EECE380_1 = sec("21255", "EECE 380", ("MWF", "10:00", "10:50"), number="1", cap=40, enrol=10)


# --- course codes -------------------------------------------------------------------------

def test_course_codes_follow_the_pipeline():
    assert course_codes("eece321l") == {"EECE 321L"}
    assert course_codes("EECE 321 lab") == {"EECE 321L"}
    assert course_codes("EECE 230 r") == {"EECE 230"}
    assert course_codes("EECE 661/MECH 641") == {"EECE 661", "MECH 641"}
    assert course_codes("EECE 503Q") == {"EECE 503Q"}  # suffix letters are real courses


# --- R1 course match ----------------------------------------------------------------------

def test_r1_pass_section_of_requested_course():
    assert run(req("EECE 290"), EECE290_4, rule="R1").status == PASS


def test_r1_fail_different_course():
    r = run(req("EECE 290"), EECE311_3, rule="R1")
    assert r.status == FAIL and r.violated and "not a section of EECE 290" in r.detail


def test_r1_lecture_and_lab_are_different_courses():
    assert run(req("EECE 321L"), EECE321_5, rule="R1").status == FAIL
    assert run(req("EECE 321 lab"), EECE321L_2, rule="R1").status == PASS


def test_r1_cross_listed_section_matches_either_code():
    s = sec("30001", "MECH 641", ("TR", "14:00", "15:15"), cross="EECE 661")
    assert run(req("EECE 661"), s, rule="R1").status == PASS
    assert run(req("EECE 661/MECH 641"), s, rule="R1").status == PASS
    assert "cross-listed" in run(req("EECE 661"), s, rule="R1").detail


# --- R2 not already registered ------------------------------------------------------------

E230_3 = sec("21197", "EECE 230", ("MWF", "8:00", "8:50"), number="3")
E230_X = sec("21199", "EECE 230", ("MWF", "11:00", "11:50"), number="5")


def test_r2_pass_not_registered():
    assert run(req("EECE 230"), E230_X, rule="R2").status == PASS


def test_r2_fail_already_registered():
    r = run(req("EECE 230", E230_3), E230_X, rule="R2")
    assert r.status == FAIL and "21197" in r.detail


def test_r2_switch_that_replaces_the_current_section_passes():
    opt = Option("ALT", E230_X, replaces="21197")
    assert run(req("EECE 230", E230_3), opt, rule="R2").status == PASS


def test_r2_cannot_be_checked_from_a_final_schedule():
    r = run(req("EECE 230", E230_3, registrations_source="final_schedule"), E230_X, rule="R2")
    assert r.status == WARN and not r.violated and r.unchecked


# --- R3 prerequisites ---------------------------------------------------------------------

PREREQS = TermData(prereqs={"EECE 321L": (("EECE 321", "co"),), "EECE 430": (("EECE 330", "pre"),)})
LAB_321 = sec("21234", "EECE 321L", ("W", "14:00", "16:45", "lab"))
E430 = sec("21270", "EECE 430", ("MW", "11:00", "12:15"))


def test_r3_pass_corequisite_registered_this_term():
    r = run(req("EECE 321L", EECE321_5, passed_courses=frozenset()), LAB_321, PREREQS, rule="R3")
    assert r.status == PASS


def test_r3_fail_prerequisite_not_passed():
    r = run(req("EECE 430", passed_courses=frozenset({"EECE 230"})), E430, PREREQS, rule="R3")
    assert r.status == FAIL and "EECE 330 (prerequisite)" in r.detail


def test_r3_override_or_petition_satisfies():
    with_override = req("EECE 430", passed_courses=frozenset(),
                        overrides=frozenset({("EA_REQ", "EECE 430")}))
    assert run(with_override, E430, PREREQS, rule="R3").status == PASS
    petition = req("EECE 430", petition=True, passed_courses=frozenset())
    assert run(petition, E430, PREREQS, rule="R3").status == FAIL
    approved = replace(petition, petition_approved=True)
    assert run(approved, E430, PREREQS, rule="R3").status == PASS


def test_r3_missing_table_or_history_warns_and_names_the_data():
    r = run(req("EECE 430"), E430, rule="R3")
    assert r.status == WARN and r.missing == ("course_prereqs",)
    r = run(req("EECE 430"), E430, PREREQS, rule="R3")  # table, but no transcript
    assert r.status == WARN and r.missing == ("student course history",)


# --- R4 restrictions ----------------------------------------------------------------------

E321_1 = sec("21222", "EECE 321", ("MWF", "8:00", "8:50"), number="1")
RESTRICT = TermData(section_restrictions={"21222": Restriction(allowed_majors=frozenset({"CSE"}))})


def test_r4_pass_major_allowed():
    assert run(req("EECE 321", major="CSE"), E321_1, RESTRICT, rule="R4").status == PASS


def test_r4_fail_reserved_section_without_override():
    r = run(req("EECE 321", major="CCE"), E321_1, RESTRICT, rule="R4")
    assert r.status == FAIL and "major CCE not in CSE" in r.detail


def test_r4_matching_override_satisfies_and_codes_are_aliased():
    ok = req("EECE 321", major="CCE", overrides=frozenset({("EA_MJR", "EECE 321")}))
    assert run(ok, E321_1, RESTRICT, rule="R4").status == PASS
    wrong_override = req("EECE 321", major="CCE", overrides=frozenset({("EA_CLS", "EECE 321")}))
    assert run(wrong_override, E321_1, RESTRICT, rule="R4").status == FAIL
    alias = TermData(section_restrictions={"21222": Restriction(allowed_majors=frozenset({"ECMP"}))})
    assert run(req("EECE 321", major="CCE"), E321_1, alias, rule="R4").status == PASS


def test_r4_class_and_level_restrictions():
    term = TermData(section_restrictions={"21222": Restriction(
        allowed_classes=frozenset({"E3", "E4"}), allowed_levels=frozenset({"UG"}))})
    assert run(req("EECE 321", class_code="E3", level="UG"), E321_1, term, rule="R4").status == PASS
    r = run(req("EECE 321", class_code="E2", level="UG"), E321_1, term, rule="R4")
    assert r.status == FAIL and "class E2" in r.detail


def test_r4_missing_table_warns():
    assert run(req("EECE 321"), E321_1, rule="R4").missing == ("section_restrictions",)


# --- R5 time conflict ---------------------------------------------------------------------

def test_r5_pass_no_overlap():
    assert run(req("EECE 230", EECE350_2), EECE230_6, rule="R5").status == PASS


def test_r5_fail_lecture_overlap():
    r = run(req("EECE 230", EECE321_5), EECE230_6, rule="R5")
    assert r.status == FAIL and "TR 9:30-10:45" in r.detail and "21226" in r.detail


def test_r5_fail_lab_component_overlap():
    r = run(req("EECE 230", EECE321L_2), EECE230_1, rule="R5")
    assert r.status == FAIL and r.detail.startswith("lab M 14:00-15:45")


def test_r5_recitation_component_counts():
    with_rec = sec("40001", "EECE 210", ("MW", "8:00", "9:15"), ("F", "12:00", "12:50", "recitation"))
    held = sec("40002", "MATH 218", ("F", "12:30", "13:20"))
    r = run(req("EECE 210", held), with_rec, rule="R5")
    assert r.status == FAIL and r.detail.startswith("recitation F")


def test_r5_back_to_back_is_allowed_unless_switched_off():
    early = sec("50001", "EECE 311", ("MWF", "8:00", "8:50"))
    later = sec("50002", "EECE 290", ("MWF", "8:50", "9:40"))
    assert run(req("EECE 290", early), later, rule="R5").status == PASS
    strict = parse({**_raw(), "rules": {**_raw()["rules"],
                    "R5_time_conflict": {"mode": "hard", "allow_back_to_back": False}}})
    assert run(req("EECE 290", early), later, cfg=strict, rule="R5").status == FAIL


def test_r5_switching_sections_ignores_the_section_being_left():
    same_time = sec("21198", "EECE 230", ("TR", "9:30", "10:45"))
    assert run(req("EECE 230", same_time), EECE230_6, rule="R5").status == PASS


def test_r5_cross_listed_combined_section_is_not_a_clash_with_itself():
    combined = sec("21290", "EECE 455", ("TR", "14:00", "15:15"), cross="EECE 632")
    assert run(req("EECE 632", combined), combined, rule="R5").status == PASS


def test_r5_unknown_times_warn_instead_of_passing():
    tba = Section("60001", "EECE 290", (Meeting("", None, None),))
    r = run(req("EECE 290", EECE350_2), tba, rule="R5")
    assert r.status == WARN and r.missing == ("meeting times",)


def test_r5_unknown_timetable_warns():
    r = run(req("EECE 290", registrations_source="unknown"), EECE290_4, rule="R5")
    assert r.status == WARN and r.missing == ("student registrations",)


def test_r5_retained_section_without_meetings_warns():
    held = Section("60002", "EECE 311")
    r = run(req("EECE 290", held), EECE290_4, rule="R5")
    assert r.status == WARN and r.missing == ("meeting times",)
    assert "60002" in r.detail


def test_r5_known_clash_still_fails_with_an_untimed_retained_section():
    held = Section("60002", "EECE 311")
    r = run(req("EECE 230", held, EECE321_5), EECE230_6, rule="R5")
    assert r.status == FAIL and r.violated


# --- R6 free seat -------------------------------------------------------------------------

def test_r6_pass_free_seat():
    r = run(req("EECE 290"), EECE290_4, rule="R6")
    assert r.status == PASS and "21 free" in r.detail


def test_r6_fail_full_section():
    r = run(req("EECE 290"), EECE290_1, rule="R6")
    assert r.status == FAIL and "41/37" in r.detail


def test_r6_cap_override_satisfies():
    ok = req("EECE 290", overrides=frozenset({("EA_CAP", "EECE 290")}))
    assert run(ok, EECE290_1, rule="R6").status == PASS


def test_r6_needs_request_time_seats_and_says_so():
    unknown = sec("21212", "EECE 290", ("MWF", "9:00", "9:50"), cap=37)
    r = run(req("EECE 290"), unknown, rule="R6")
    assert r.status == WARN and "section enrolment at request time" in r.missing


# --- R7 seat increase ---------------------------------------------------------------------

LAB_SEAT = sec("21234", "EECE 321L", ("W", "14:00", "16:45", "lab"), cap=18, enrol=18)
LIMITS = TermData(approved_limits={"21234": 22})


def test_r7_pass_within_approved_limit():
    r = run(req("EECE 321L"), Option(SEAT, LAB_SEAT, extra_seats=4), LIMITS, rule="R7")
    assert r.status == PASS and "22 <= 22" in r.detail


def test_r7_fail_above_approved_limit():
    r = run(req("EECE 321L"), Option(SEAT, LAB_SEAT, extra_seats=5), LIMITS, rule="R7")
    assert r.status == FAIL and "23 > 22" in r.detail


def test_r7_default_limit_when_no_row_and_missing_table_is_named():
    no_row = TermData(approved_limits={})
    assert run(req("EECE 321L"), Option(SEAT, LAB_SEAT, extra_seats=1), no_row,
               rule="R7").status == FAIL  # default_max_extra_seats: 0
    r = run(req("EECE 321L"), Option(SEAT, LAB_SEAT, extra_seats=1), rule="R7")
    assert r.missing == ("approved_limits",)


# --- R8 room capacity ---------------------------------------------------------------------

def _bechta(n1=19, n2=20, n3=20, room="BECHTA 204"):
    return {
        crn: sec(crn, "EECE 230", ("MWF", "8:00", "8:50"), number=num, cap=25, enrol=n,
                 room=room, room_cap=60)
        for crn, num, n in (("21194", "1", n1), ("21197", "2", n2), ("21198", "3", n3))
    }


def test_r8_pass_shared_room_within_capacity():
    term = TermData(sections=_bechta(), room_capacity={"BECHTA 204": 60})
    r = run(req("EECE 230"), Option(SEAT, term.sections["21194"], extra_seats=1), term, rule="R8")
    assert r.status == PASS and "60/60" in r.detail


def test_r8_fail_combined_sections_exceed_room():
    term = TermData(sections=_bechta(), room_capacity={"BECHTA 204": 60})
    r = run(req("EECE 230"), Option(SEAT, term.sections["21194"], extra_seats=2), term, rule="R8")
    assert r.status == FAIL and "61 > 60" in r.detail


def test_r8_fail_full_lab_room():
    lab = sec("21228", "EECE 321L", ("T", "14:00", "16:45", "lab"), enrol=22, room="IOEC 511")
    term = TermData(sections={"21228": lab}, room_capacity={"IOEC 511": 22})
    assert run(req("EECE 321L"), Option(SEAT, lab, extra_seats=1), term,
               rule="R8").status == FAIL


def test_r8_room_names_are_normalised():
    term = TermData(sections=_bechta(room="BECTHA  204"), room_capacity={"BECHTA 204": 60})
    r = run(req("EECE 230"), Option(SEAT, term.sections["21194"], extra_seats=2), term, rule="R8")
    assert r.status == FAIL


def test_r8_unknown_room_or_enrolment_warns():
    nicely = sec("21300", "EECE 290", ("TR", "8:00", "9:15"), enrol=10, room="NICELY 210")
    r = run(req("EECE 290"), Option(SEAT, nicely, extra_seats=1),
            TermData(sections={"21300": nicely}), rule="R8")
    assert r.status == WARN and "capacity of room NICELY 210" in r.missing
    no_enrol = sec("21301", "EECE 290", ("TR", "8:00", "9:15"), room="BECHTA 204")
    r = run(req("EECE 290"), Option(SEAT, no_enrol, extra_seats=1),
            TermData(sections={"21301": no_enrol}, room_capacity={"BECHTA 204": 60}), rule="R8")
    assert r.status == WARN


# --- R9 room free -------------------------------------------------------------------------

E433 = sec("21275", "EECE 433", ("TR", "11:00", "12:15"), room="BECHTA 204")
ROOMS = TermData(sections={"21275": E433}, room_capacity={"BECHTA 204": 60})


def _new(days, start, end, room="BECHTA 204", instructor=None, cap=30):
    return Option(NEW, sec(None, "EECE 230", (days, start, end), room=room, cap=cap,
                           instructor=instructor))


def test_r9_pass_room_free():
    r = run(req("EECE 230"), _new("TR", "12:30", "13:45"), ROOMS, rule="R9")
    assert r.status == PASS and r.missing == ("other departments' room bookings",)


def test_r9_fail_room_taken():
    r = run(req("EECE 230"), _new("TR", "11:00", "12:15"), ROOMS, rule="R9")
    assert r.status == FAIL and "21275" in r.detail


# --- R10 instructor -----------------------------------------------------------------------

ISSA = {
    "21194": sec("21194", "EECE 230", ("MWF", "8:00", "8:50"), instructor="I. Issa"),
    "21241": sec("21241", "EECE 330", ("MWF", "10:00", "10:50"), instructor="I. Issa"),
}
AVAIL = {"I. Issa": Availability((Meeting("MWF", t("8:00"), t("17:00")),), max_sections=4)}


def test_r10_pass_free_and_available():
    term = TermData(sections=ISSA, instructor_availability=AVAIL)
    r = run(req("EECE 230"), _new("MWF", "9:00", "9:50", instructor="I. Issa"), term, rule="R10")
    assert r.status == PASS


def test_r10_fail_double_booked():
    term = TermData(sections=ISSA, instructor_availability=AVAIL)
    r = run(req("EECE 230"), _new("MWF", "10:00", "10:50", instructor="I. Issa"), term,
            rule="R10")
    assert r.status == FAIL and "21241" in r.detail


def test_r10_placeholder_and_missing_availability_warn():
    r = run(req("EECE 230"), _new("MWF", "9:00", "9:50", instructor="St."), rule="R10")
    assert r.status == WARN and "placeholder" in r.detail
    r = run(req("EECE 230"), _new("MWF", "9:00", "9:50", instructor="I. Issa"),
            TermData(sections=ISSA), rule="R10")
    assert r.status == WARN and r.missing == ("instructor_availability",)


def test_r10_load_limit():
    term = TermData(sections=ISSA, instructor_availability={
        "I. Issa": Availability((Meeting("MWF", t("8:00"), t("17:00")),), max_sections=2)})
    r = run(req("EECE 230"), _new("MWF", "9:00", "9:50", instructor="I. Issa"), term, rule="R10")
    assert r.status == FAIL and "limit 2" in r.detail


# --- R11 allowed changes ------------------------------------------------------------------

def test_r11_pass_swap_within_the_same_course():
    opt = Option(SWAP, EECE380_1, swaps=(Swap("21220", EECE311_3),))
    out = run(req("EECE 380", EECE311_4), opt)
    assert result(out, "R11").status == PASS
    assert result(out, "R5").status == PASS  # the swap clears the 10:00 clash
    assert result(out, "R6").status == PASS  # 21219 has a free seat


def test_r11_fail_drop_or_change_course():
    drop = Option(SWAP, EECE380_1, swaps=(Swap("99999", EECE311_3),))
    assert run(req("EECE 380", EECE311_4), drop, rule="R11").status == FAIL
    other_course = Option(SWAP, EECE380_1, swaps=(Swap("21220", EECE290_4),))
    r = run(req("EECE 380", EECE311_4), other_course, rule="R11")
    assert r.status == FAIL and "changes the course" in r.detail


def test_r11_limits_from_config():
    two = Option(SWAP, EECE380_1, swaps=(Swap("21220", EECE311_3), Swap("21252", EECE350_2)))
    assert run(req("EECE 380", EECE311_4, EECE350_2), two, rule="R11").status == FAIL
    assert run(req("EECE 380"), Option("REQ", EECE380_1, moves_other_students=True),
               rule="R11").status == FAIL
    no_new = parse({**_raw(), "allowed_changes": {**_raw()["allowed_changes"],
                                                  "option_types": ["REQ", "ALT"]}})
    assert run(req("EECE 230"), _new("TR", "12:30", "13:45"), cfg=no_new,
               rule="R11").status == FAIL


def test_r11_swap_without_a_free_seat_or_with_a_clash_is_caught():
    full_target = sec("21219", "EECE 311", ("MWF", "9:00", "9:50"), cap=40, enrol=40)
    opt = Option(SWAP, EECE380_1, swaps=(Swap("21220", full_target),))
    assert run(req("EECE 380", EECE311_4), opt, rule="R6").status == FAIL
    clash_target = sec("21218", "EECE 311", ("MWF", "10:00", "10:50"), cap=40, enrol=1)
    opt = Option(SWAP, EECE380_1, swaps=(Swap("21220", clash_target),))
    assert run(req("EECE 380", EECE311_4), opt, rule="R5").status == FAIL


# --- R12 credit limit ---------------------------------------------------------------------

def _credits(*held_courses):
    regs = [sec(f"7000{i}", c, ("S", f"{8 + i}:00", f"{8 + i}:50"), credits=3)
            for i, c in enumerate(held_courses)]
    term = TermData(credit_limits={"E3": 19}, course_credits={"EECE 430": 3})
    return regs, term


def test_r12_pass_within_limit():
    regs, term = _credits("EECE 310", "EECE 311", "EECE 312", "EECE 313", "EECE 314")  # 15
    assert run(req("EECE 430", *regs, class_code="E3"), E430, term, rule="R12").status == PASS


def test_r12_fail_over_limit_unless_overload_approved():
    regs, term = _credits(*[f"EECE 31{i}" for i in range(6)])  # 18 credits
    r = run(req("EECE 430", *regs, class_code="E3"), E430, term, rule="R12")
    assert r.status == FAIL and "21 credits > limit 19" in r.detail
    ok = req("EECE 430", *regs, class_code="E3", overload_approved=True)
    assert run(ok, E430, term, rule="R12").status == PASS


def test_r12_missing_limits_warn():
    assert run(req("EECE 430"), E430, rule="R12").missing == ("credit_limits", "course_credits")


# --- engine and config --------------------------------------------------------------------

def _raw():
    import yaml

    return yaml.safe_load(DEFAULT_PATH.read_text())


def test_default_config_matches_the_ticket():
    warn = {r for r, m in CFG.modes.items() if m == "warn"}
    assert {"R3", "R6", "R7", "R10", "R12"} <= warn
    assert CFG.modes["R4"] == "hard"  # missing data still warns; known restrictions block
    assert CFG.mode("R1") == CFG.mode("R5") == "hard"
    assert CFG.params["R7"]["default_max_extra_seats"] == 0


@pytest.mark.parametrize("change, message", [
    ({"rules": {"R1_course_match": {"mode": "strict"}}}, "R1_course_match.mode"),
    ({"rules": {"R13_exams": {"mode": "hard"}}}, "Unknown rule keys"),
    ({"version": 2}, "version"),
    ({"allowed_changes": {"option_types": ["MAGIC"]}}, "unknown types"),
    ({"rules": {"R7_seat_limit": {"mode": "hard", "default_max_extra_seats": -1}}}, ">= 0"),
])
def test_config_errors_name_the_problem(change, message):
    raw = _raw()
    for key, value in change.items():
        raw[key] = {**raw[key], **value} if isinstance(value, dict) and key in raw else value
    with pytest.raises(ConfigError, match=message):
        parse(raw)


def test_enabled_false_means_off_and_off_rules_are_skipped():
    raw = _raw()
    raw["rules"]["R12_credit_limit"] = {"enabled": False, "mode": "warn"}
    cfg = parse(raw)
    assert cfg.mode("R12") == "off"
    assert result(check(req("EECE 430"), E430, TermData(), cfg), "R12").status == SKIP


def test_warn_mode_keeps_the_option_but_still_records_the_violation():
    r = run(req("EECE 290"), EECE290_1, cfg=CFG, rule="R6")
    assert r.status == WARN and r.violated
    assert is_feasible(check(req("EECE 290"), EECE290_1, TermData(), CFG))


def test_order_and_stop_on_first_hard_failure():
    out = check(req("EECE 290"), EECE311_3, TermData(), HARD)
    assert [r.rule for r in out] == ["R1"] and out[0].status == FAIL
    full = check(req("EECE 290"), EECE311_3, TermData(), HARD, stop_on_fail=False)
    assert [r.rule for r in full] == list(ORDER)


def test_every_failure_names_its_rule():
    out = check(req("EECE 230", EECE321_5), EECE230_6, TermData(), CFG, stop_on_fail=False)
    for r in failures(out):
        assert r.rule in ORDER and r.name and r.detail


def test_rules_that_do_not_apply_are_skipped():
    out = run(req("EECE 290"), EECE290_4)
    for rule in ("R7", "R8", "R9", "R10"):
        assert result(out, rule).status == SKIP


def test_a_bare_section_is_req_or_alt():
    r = Request("R", student(), "EECE 290", requested_crn="21215")
    assert "REQ" in result(check(r, EECE290_4, TermData(), HARD), "R11").detail
    assert "ALT" in result(check(r, EECE290_1, TermData(), HARD, stop_on_fail=False),
                           "R11").detail


# --- clean tables: leakage guards and V_acad ----------------------------------------------

def _tables(**over):
    base = dict(
        requests=pd.DataFrame([
            {"term_code": 202620, "request_id": "Q1", "student": "S-a", "course": "EECE 290",
             "cross_listed_as": None, "requested_crn": 21215, "major": "CCE", "class_code": "E3",
             "class_level": 3, "has_petition": False, "start_time": "2025-11-13 11:00"},
            {"term_code": 202620, "request_id": "Q2", "student": "S-b", "course": "EECE 430",
             "cross_listed_as": None, "requested_crn": 21270, "major": "CCE", "class_code": "E3",
             "class_level": 3, "has_petition": False, "start_time": "2025-11-13 11:00"},
        ]),
        sections=pd.DataFrame([
            {"term_code": 202620, "crn": 21215, "course": "EECE 290", "section": "4",
             "days": "MWF", "start_minute": 600, "end_minute": 650, "room": "BECHTA 204",
             "capacity": 37, "room_capacity": 60, "instructor": "X",
             "enrollment_post_decision": 999, "credits": "3"},
            {"term_code": 202620, "crn": 21219, "course": "EECE 311", "section": "3",
             "days": "MWF", "start_minute": 540, "end_minute": 590, "room": "BECHTA 204",
             "capacity": 40, "room_capacity": 60, "instructor": "Y",
             "enrollment_post_decision": 999, "credits": "3"},
            {"term_code": 202620, "crn": 21270, "course": "EECE 430", "section": "1",
             "days": "MW", "start_minute": 660, "end_minute": 735, "room": "BECHTA 204",
             "capacity": 40, "room_capacity": 60, "instructor": "Z",
             "enrollment_post_decision": 1, "credits": "3"},
        ]),
        meetings=None,
        enrollments=pd.DataFrame([
            # Final schedule: S-a ended up in the requested section itself (post-decision).
            {"term_code": 202620, "student": "S-a", "crn": 21215, "course": "EECE 290"},
            {"term_code": 202620, "student": "S-a", "crn": 21219, "course": "EECE 311"},
        ]),
        enrollment_meetings=None,
        overrides=pd.DataFrame([
            {"term_code": 202620, "student": "S-a", "course": "EECE 290", "crn": 21215,
             "override_code": "EA_CAP", "activity_date": "2025-11-20"},  # after the request
        ]),
    )
    base.update(over)
    return base


def test_post_decision_enrolment_is_never_used_for_seats():
    r = result(Checker(_tables()).check("Q1", "21215"), "R6")
    assert r.status == WARN and r.unchecked and not r.violated  # 999 enrolled is ignored
    seats = pd.DataFrame([{"term_code": 202620, "crn": 21215, "capacity": 37, "enrollment": 37}])
    r = result(Checker(_tables(), request_time_seats=seats).check("Q1", "21215"), "R6")
    assert r.violated  # request-time seats, when supplied, are used


def test_final_schedule_is_used_for_clashes_but_not_for_r2():
    out = Checker(_tables()).check("Q1", "21215")
    assert result(out, "R2").unchecked
    assert result(out, "R5").status == PASS  # its own placement in 21215 is not a clash
    r5 = result(Checker(_tables()).check("Q1", "21219"), "R1")
    assert r5.status == FAIL  # EECE 311 is not EECE 290


def test_overrides_count_only_if_granted_before_the_request():
    ck = Checker(_tables())
    req_, _ = ck.request("Q1")
    assert req_.student.overrides == frozenset()
    earlier = _tables(overrides=pd.DataFrame([
        {"term_code": 202620, "student": "S-a", "course": "EECE 290", "crn": 21215,
         "override_code": "EA_CAP", "activity_date": "2025-11-01"}]))
    req_, _ = Checker(earlier).request("Q1")
    assert ("EA_CAP", "EECE 290") in req_.student.overrides


def test_student_missing_from_schedule_file_is_unknown_not_clash_free():
    r = result(Checker(_tables()).check("Q2", "21270"), "R5")
    assert r.status == WARN and r.missing == ("student registrations",)


def test_retained_enrollment_missing_from_section_export_is_unchecked():
    tables = _tables()
    tables["sections"] = tables["sections"][tables["sections"]["crn"] != 21219]
    r = result(Checker(tables).check("Q1", "21215"), "R5")
    assert r.status == WARN and r.missing == ("meeting times",)
    assert "21219" in r.detail


def test_new_option_is_checked_as_advisory():
    out = Checker(_tables()).check("Q1", "NEW")
    assert result(out, "R1").status == PASS
    assert "Advisory" in result(out, "R11").detail


def test_v_acad_from_the_model_metrics():
    chosen = pd.DataFrame([
        {"request_id": "Q1", "option_id": "21215", "chosen": 1, "clash_minutes": 0},
        {"request_id": "Q1", "option_id": "21219", "chosen": 0, "clash_minutes": 0},
        {"request_id": "Q2", "option_id": "21219", "chosen": 1, "clash_minutes": 0},  # wrong course
    ])
    out = M.violations(chosen, None, 0, rules=Checker(_tables()))
    assert out["V_acad"] == 1 and out["per_request"]["Q2"] == 1
    assert out["V_acad_unchecked"] == 1  # Q1: no prerequisite or restriction tables yet
    assert M.violations(chosen, None, 0)["V_acad"] is None  # unchanged without a checker


def test_v_acad_counts_warn_mode_violations():
    prereq = TermData(prereqs={"EECE 430": (("EECE 330", "pre"),)})
    bad = check(req("EECE 430", passed_courses=frozenset()), E430, prereq, CFG,
                stop_on_fail=False)
    assert result(bad, "R3").status == WARN  # option kept in warn mode...
    assert v_acad([bad])["V_acad"] == 1  # ...but the violation is still counted
    assert v_acad([bad])["by_rule"] == {"R3": 1}


def test_academic_and_shared_room_checks_work_together():
    chosen = pd.DataFrame([
        {"request_id": "Q1", "option_id": "21215", "chosen": 1, "clash_minutes": 0},
        {"request_id": "Q2", "option_id": "21219", "chosen": 1, "clash_minutes": 0},
    ])
    out = M.violations(
        chosen, pd.Series({21215: 1, 21219: 1}), 0,
        rules=Checker(_tables()), rooms={(21215, 21219): 1},
    )
    assert out["V_acad"] == 1 and out["V_acad_unchecked"] == 1
    assert out["V_cap"] == 1 and out["V_time"] == 0
    assert out["per_request"].to_dict() == {"Q1": 1, "Q2": 2}

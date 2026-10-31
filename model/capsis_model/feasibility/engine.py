"""check(request, option) -> list[RuleResult]: the one feasibility engine (SCRUM-50).

The option generator uses it to drop options; the model's evaluation uses the same function as
the independent violation checker for V_acad. One implementation, so the two cannot drift apart.
"""

from __future__ import annotations

from collections.abc import Iterable
from functools import lru_cache

from . import rules as R
from .config import Config, load_config
from .types import (
    ALT,
    FAIL,
    NEW,
    PASS,
    REQ,
    SEAT,
    SKIP,
    SWAP,
    WARN,
    Option,
    Request,
    RuleResult,
    Section,
    TermData,
)

ALL = frozenset({REQ, ALT, SWAP, SEAT, NEW})

# (rule id, name, function, option types it applies to). SCRUM-13 §2.
RULES = {
    "R1": ("Course match", R.r1_course_match, ALL),
    "R2": ("Not already registered", R.r2_not_registered, frozenset({REQ, ALT})),
    "R3": ("Prerequisites and corequisites", R.r3_prerequisites, frozenset({REQ, ALT, NEW})),
    "R4": ("Class, level and major restrictions", R.r4_restrictions, frozenset({REQ, ALT, NEW})),
    "R5": ("No time conflict", R.r5_time_conflict, ALL),
    "R6": ("Free seat", R.r6_free_seat, frozenset({REQ, ALT, SWAP})),
    "R7": ("Seat increase within limit", R.r7_seat_limit, frozenset({SEAT})),
    "R8": ("Room capacity", R.r8_room_capacity, frozenset({SEAT, NEW, SWAP})),
    "R9": ("Room free", R.r9_room_free, frozenset({NEW})),
    "R10": ("Instructor available", R.r10_instructor, frozenset({NEW})),
    "R11": ("Allowed changes only", R.r11_allowed_changes, ALL),
    "R12": ("Credit-load limit", R.r12_credit_limit, frozenset({REQ, ALT})),
}

# SCRUM-13 §4: cheapest and most decisive first.
ORDER = ("R1", "R2", "R11", "R4", "R3", "R12", "R5", "R6", "R7", "R8", "R9", "R10")

# What each violation counts as in the evaluation (SCRUM-10 metrics).
ACADEMIC_RULES = frozenset({"R1", "R2", "R3", "R4", "R12"})  # V_acad
TIME_RULES = frozenset({"R5"})  # V_time
CAPACITY_RULES = frozenset({"R6", "R7", "R8"})  # V_cap


@lru_cache(maxsize=1)
def default_config() -> Config:
    return load_config()


def as_option(request: Request, option: Option | Section) -> Option:
    """A bare section means 'place the student there': REQ if it is the requested CRN, else ALT."""
    if isinstance(option, Option):
        return option
    kind = REQ if option.crn is not None and option.crn == request.requested_crn else ALT
    return Option(kind=kind, section=option)


def check(
    request: Request,
    option: Option | Section,
    term: TermData | None = None,
    config: Config | None = None,
    *,
    stop_on_fail: bool = True,
) -> list[RuleResult]:
    """Run R1-R12 on one (request, option) in the SCRUM-13 order.

    Returns one RuleResult per rule that ran. Rules that are off or do not apply to the option
    type come back as SKIP. With stop_on_fail (the spec's behaviour) checking stops at the first
    hard failure; pass stop_on_fail=False to see every rule, e.g. to show staff all the problems.
    """
    term = term if term is not None else TermData()
    cfg = config or default_config()
    opt = as_option(request, option)
    results = []
    for rule in ORDER:
        name, fn, applies = RULES[rule]
        mode = cfg.mode(rule)
        if mode == "off":
            results.append(RuleResult(rule, name, SKIP, mode, "Rule is off in the config"))
            continue
        if opt.kind not in applies:
            results.append(RuleResult(rule, name, SKIP, mode, f"Does not apply to {opt.kind}"))
            continue
        out = fn(request, opt, term, cfg)
        if out.ok is True:
            status = PASS
        elif out.ok is False:
            status = FAIL if mode == "hard" else WARN
        else:  # cannot decide: never a silent pass, never a guessed failure
            status = WARN
        results.append(
            RuleResult(rule, name, status, mode, out.detail, out.missing, violated=out.ok is False)
        )
        if status == FAIL and stop_on_fail:
            break
    return results


def is_feasible(results: Iterable[RuleResult]) -> bool:
    """True when no hard rule failed (warnings keep the option)."""
    return not any(r.status == FAIL for r in results)


def failures(results: Iterable[RuleResult]) -> list[RuleResult]:
    """Every FAIL and WARN, each naming its rule, for staff and for `rule_checks`."""
    return [r for r in results if r.status in (FAIL, WARN)]


def violations(results: Iterable[RuleResult], rules: frozenset[str] = ACADEMIC_RULES) -> list[RuleResult]:
    """Rules in `rules` whose condition is broken, whatever their mode (warn still counts)."""
    return [r for r in results if r.rule in rules and r.violated]


def v_acad(checked: Iterable[list[RuleResult]]) -> dict:
    """V_acad over a final assignment: one entry per chosen option.

    Returns the number of chosen options with at least one academic violation, plus how many
    could not be fully checked because academic data is missing (so a 0 is never overstated).
    """
    bad = unchecked = 0
    by_rule: dict[str, int] = {}
    for results in checked:
        found = violations(results)
        if found:
            bad += 1
            for r in found:
                by_rule[r.rule] = by_rule.get(r.rule, 0) + 1
        elif any(r.rule in ACADEMIC_RULES and r.unchecked for r in results):
            unchecked += 1
    return {"V_acad": bad, "unchecked": unchecked, "by_rule": by_rule}

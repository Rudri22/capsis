"""CAP-SIS feasibility rules engine (SCRUM-13 spec, SCRUM-50 implementation).

    from capsis_model.feasibility import check, Request, Student, Section, Meeting
    results = check(request, section, term)          # list[RuleResult], one per rule
    [r for r in results if r.status == "FAIL"]       # every failure names its rule

The rules are plain Python over the dataclasses in `types`; `tables` builds them from the
pipeline's clean tables. Modes and limits live in feasibility.yaml.
"""

from .config import Config, ConfigError, load_config
from .engine import (
    ACADEMIC_RULES,
    CAPACITY_RULES,
    ORDER,
    RULES,
    TIME_RULES,
    check,
    failures,
    is_feasible,
    v_acad,
    violations,
)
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
    Availability,
    Meeting,
    Option,
    Request,
    Restriction,
    RuleResult,
    Section,
    Student,
    Swap,
    TermData,
    course_codes,
)

__all__ = [
    "ACADEMIC_RULES", "ALT", "Availability", "CAPACITY_RULES", "Config", "ConfigError", "FAIL",
    "Meeting", "NEW", "ORDER", "Option", "PASS", "REQ", "RULES", "Request", "Restriction",
    "RuleResult", "SEAT", "SKIP", "SWAP", "Section", "Student", "Swap", "TIME_RULES", "TermData",
    "WARN", "check", "course_codes", "failures", "is_feasible", "load_config", "v_acad",
    "violations",
]

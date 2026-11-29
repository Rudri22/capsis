"""Load and validate feasibility.yaml. Staff change modes and limits here, never in code."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from ..allocation import major_matches
from .types import OPTION_TYPES

DEFAULT_PATH = Path(__file__).with_name("feasibility.yaml")
MODES = ("hard", "warn", "off")

# Config key -> rule id, in rule-number order.
RULE_KEYS = {
    "R1_course_match": "R1",
    "R2_not_registered": "R2",
    "R3_prerequisites": "R3",
    "R4_restrictions": "R4",
    "R5_time_conflict": "R5",
    "R6_free_seat": "R6",
    "R7_seat_limit": "R7",
    "R8_room_capacity": "R8",
    "R9_room_free": "R9",
    "R10_instructor": "R10",
    "R11_allowed_changes": "R11",
    "R12_credit_limit": "R12",
}


class ConfigError(ValueError):
    pass


@dataclass
class Config:
    modes: dict[str, str]  # rule id -> hard / warn / off
    params: dict[str, dict]  # rule id -> extra settings (e.g. default_max_extra_seats)
    option_types: tuple[str, ...]
    max_swaps_per_student: int
    move_non_requesting_students: bool
    new_section_is_advisory: bool
    overrides_satisfy: dict[str, frozenset[str]]  # rule id -> override codes that satisfy it
    petition_satisfies: frozenset[str]
    placeholder_instructors: frozenset[str]
    major_aliases: dict[str, frozenset[str]] = field(default_factory=dict)
    class_aliases: dict[str, frozenset[str]] = field(default_factory=dict)
    room_aliases: dict[str, str] = field(default_factory=dict)  # misspelling -> building

    def same_major(self, a: str | None, b: str | None) -> bool:
        return bool(major_matches(a, [b]) if b is not None else False) or _same(
            a, b, self.major_aliases
        )

    def same_class(self, a: str | None, b: str | None) -> bool:
        return _same(a, b, self.class_aliases)

    def mode(self, rule: str) -> str:
        return self.modes[rule]

    def with_modes(self, **modes: str) -> Config:
        """Copy with some modes changed, e.g. cfg.with_modes(R3="hard")."""
        new = copy.deepcopy(self)
        for rule, mode in modes.items():
            if rule not in new.modes or mode not in MODES:
                raise ConfigError(f"Unknown rule or mode: {rule}={mode}")
            new.modes[rule] = mode
        return new


def _same(a, b, aliases: dict[str, frozenset[str]]) -> bool:
    if a is None or b is None:
        return False
    a, b = str(a).upper(), str(b).upper()
    if a == b:
        return True
    return any(a in group and b in group for group in aliases.values())


def _aliases(raw, where: str) -> dict[str, frozenset[str]]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} must map a code to a list of equivalent codes")
    return {str(k).upper(): frozenset(str(v).upper() for v in vals) | {str(k).upper()}
            for k, vals in raw.items()}


def parse(data: dict) -> Config:
    """Validate a loaded YAML document. Every error names the key, so a typo cannot pass silently."""
    if not isinstance(data, dict):
        raise ConfigError("The config must be a YAML mapping")
    if data.get("version") != 1:
        raise ConfigError("Unsupported config version (expected version: 1)")
    rules = data.get("rules") or {}
    unknown = set(rules) - set(RULE_KEYS)
    if unknown:
        raise ConfigError(f"Unknown rule keys: {', '.join(sorted(unknown))}")
    missing = set(RULE_KEYS) - set(rules)
    if missing:
        raise ConfigError(f"Missing rule keys: {', '.join(sorted(missing))}")

    modes, params = {}, {}
    for key, rule in RULE_KEYS.items():
        entry = dict(rules[key] or {})
        if entry.pop("enabled", True) is False:  # SCRUM-13 draft spelling of "off"
            entry["mode"] = "off"
        mode = entry.pop("mode", None)
        if mode not in MODES:
            raise ConfigError(f"{key}.mode must be one of {', '.join(MODES)} (got {mode!r})")
        modes[rule] = mode
        params[rule] = entry

    extra = params["R7"].get("default_max_extra_seats", 0)
    if not isinstance(extra, int) or isinstance(extra, bool) or extra < 0:
        raise ConfigError("R7_seat_limit.default_max_extra_seats must be a whole number >= 0")
    if not isinstance(params["R5"].get("allow_back_to_back", True), bool):
        raise ConfigError("R5_time_conflict.allow_back_to_back must be true or false")

    changes = data.get("allowed_changes") or {}
    types = tuple(changes.get("option_types", OPTION_TYPES))
    bad = set(types) - set(OPTION_TYPES)
    if bad:
        raise ConfigError(f"allowed_changes.option_types has unknown types: {', '.join(sorted(bad))}")
    swaps = changes.get("max_swaps_per_student", 1)
    if not isinstance(swaps, int) or isinstance(swaps, bool) or swaps < 0:
        raise ConfigError("allowed_changes.max_swaps_per_student must be a whole number >= 0")

    by_rule: dict[str, set[str]] = {r: set() for r in RULE_KEYS.values()}
    for code, rule_ids in (data.get("overrides_satisfy") or {}).items():
        for rule in rule_ids or []:
            if rule not in by_rule:
                raise ConfigError(f"overrides_satisfy.{code} names unknown rule {rule}")
            by_rule[rule].add(str(code).upper())
    petition = set(data.get("petition_satisfies") or [])
    if petition - set(by_rule):
        raise ConfigError("petition_satisfies names an unknown rule")

    return Config(
        modes=modes,
        params=params,
        option_types=types,
        max_swaps_per_student=swaps,
        move_non_requesting_students=bool(changes.get("move_non_requesting_students", False)),
        new_section_is_advisory=bool(changes.get("new_section_is_advisory", True)),
        overrides_satisfy={r: frozenset(c) for r, c in by_rule.items()},
        petition_satisfies=frozenset(petition),
        placeholder_instructors=frozenset(
            str(x).strip().lower() for x in data.get("placeholder_instructors") or []
        ),
        major_aliases=_aliases(data.get("major_aliases"), "major_aliases"),
        class_aliases=_aliases(data.get("class_aliases"), "class_aliases"),
        room_aliases={
            str(k).upper(): str(v).upper() for k, v in (data.get("room_aliases") or {}).items()
        },
    )


def load_config(path: str | Path | None = None) -> Config:
    """Read feasibility.yaml (the packaged default when no path is given)."""
    p = Path(path) if path else DEFAULT_PATH
    with p.open(encoding="utf-8") as fh:
        return parse(yaml.safe_load(fh))

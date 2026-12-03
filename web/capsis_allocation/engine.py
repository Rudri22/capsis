"""One resource-constrained allocator; adapters supply facts, never solver code.

Objectives are solved in order: placements, recorded priority, score minus resource
costs, projected section balance, stable input order. Each completed objective is
locked before solving the next. All returned integer solutions are independently
checked, including feasible incumbents returned at the shared time limit.
"""

from dataclasses import dataclass, field
from math import ceil, floor, isfinite
from time import monotonic
from typing import Hashable

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix, vstack

from .eligibility import major_matches


class AllocationError(ValueError):
    pass


@dataclass(frozen=True)
class Candidate:
    request: Hashable
    resources: dict = field(default_factory=dict)
    priority: float = 0
    value: float = 0
    allowed: bool = True
    major: str | None = None
    allowed_majors: tuple[str, ...] = ()
    major_exception_approved: bool = False


@dataclass(frozen=True)
class Resource:
    remaining: float
    extra_limit: int = 0
    extra_unit: float = 1
    extra_cost: float = 0
    expansion_group: Hashable | None = None
    # Optional projected occupancy balancing. One peak variable per course group.
    balance_group: Hashable | None = None
    occupied: float = 0
    capacity: float | None = None


@dataclass(frozen=True)
class Result:
    chosen: tuple[int, ...]
    additions: dict
    status: str
    optimal: bool
    completed_objectives: tuple[str, ...]
    stopped_at: str | None = None
    placement_upper_bound: int | None = None
    elapsed_seconds: float = 0
    objective_values: dict = field(default_factory=dict)

    @property
    def diagnostics(self):
        return {
            "status": self.status,
            "optimal": self.optimal,
            "placements": len(self.chosen),
            "placement_upper_bound": self.placement_upper_bound,
            "completed_objectives": list(self.completed_objectives),
            "stopped_at": self.stopped_at,
            "elapsed_seconds": round(self.elapsed_seconds, 4),
            "objective_values": self.objective_values,
        }


def _finite(value, label, minimum=None):
    try:
        valid = (
            not isinstance(value, (bool, np.bool_))
            and isfinite(value)
            and (minimum is None or value >= minimum)
        )
    except TypeError:
        valid = False
    if not valid:
        raise AllocationError(f"Invalid {label}: expected a finite value")


def allocate(
    candidates, resources, *, conflicts=(), expansion_limits=None, time_limit=15, stable_order=True,
    balance_before_score=False,
):
    started = monotonic()
    candidates = list(candidates)
    resources = dict(resources)
    expansion_limits = dict(expansion_limits or {})
    if type(balance_before_score) is not bool:
        raise AllocationError("The balance-before-preference policy must be a boolean.")
    _finite(time_limit, "time limit", 0.001)
    nx = len(candidates)
    if not nx:
        return Result((), {}, "Optimal (no candidates)", True, (), placement_upper_bound=0)
    for candidate in candidates:
        if not isinstance(candidate.allowed, (bool, np.bool_)) or not isinstance(
            candidate.major_exception_approved, (bool, np.bool_)
        ):
            raise AllocationError("Eligibility and exception flags must be true/false booleans.")
        try:
            hash(candidate.request)
        except TypeError as exc:
            raise AllocationError("Each request needs a stable hashable identifier.") from exc
        if candidate.request is None:
            raise AllocationError("Each request needs an identifier.")
        if not isinstance(candidate.allowed_majors, (tuple, list, set, frozenset)) or any(
            not isinstance(code, str) or not code.strip() for code in candidate.allowed_majors
        ):
            raise AllocationError("Allowed majors must be a sequence of nonempty major codes.")
        _finite(candidate.priority, "priority")
        _finite(candidate.value, "score")
        for key, amount in candidate.resources.items():
            if key not in resources:
                raise AllocationError(f"Unknown resource: {key}")
            _finite(amount, "resource consumption", 0)
    for resource in resources.values():
        _finite(resource.remaining, "remaining resource", 0)
        _finite(resource.extra_limit, "expansion limit", 0)
        if int(resource.extra_limit) != resource.extra_limit:
            raise AllocationError("Expansion limits must be integers")
        _finite(resource.extra_unit, "expansion size", 0.000001)
        _finite(resource.extra_cost, "expansion cost", 0)
        if (
            resource.expansion_group is not None
            and resource.expansion_group not in expansion_limits
        ):
            raise AllocationError("Expansion group has no authorized limit")
        if resource.balance_group is not None:
            _finite(resource.capacity, "balancing capacity", 0.000001)
            _finite(resource.occupied, "occupancy", 0)
    for limit in expansion_limits.values():
        _finite(limit, "group expansion limit", 0)
    extra = {
        key: nx + i
        for i, (key, r) in enumerate((item for item in resources.items() if item[1].extra_limit))
    }
    groups = list(
        dict.fromkeys(r.balance_group for r in resources.values() if r.balance_group is not None)
    )
    peak = {key: nx + len(extra) + i for i, key in enumerate(groups)}
    # Convex secondary balance prevents a fixed full section from masking poor
    # distribution among the remaining sections. Seat consumption must be integral.
    spread_limits = {}
    balancing_demands = {}
    for candidate in candidates:
        for key, amount in candidate.resources.items():
            if resources[key].balance_group is None:
                continue
            if amount != int(amount):
                raise AllocationError("Balancing resources require integer seat consumption.")
            demands = balancing_demands.setdefault(key, {})
            demands[candidate.request] = max(demands.get(candidate.request, 0), amount)
    for key, resource in resources.items():
        if resource.balance_group is None:
            continue
        by_request_max = balancing_demands.get(key, {})
        maximum = floor(
            min(
                sum(by_request_max.values()),
                resource.remaining + resource.extra_limit * resource.extra_unit,
            )
        )
        if maximum:
            spread_limits[key] = maximum
    spread = {key: nx + len(extra) + len(peak) + i for i, key in enumerate(spread_limits)}
    n = nx + len(extra) + len(peak) + len(spread)
    upper = np.full(n, np.inf)
    upper[:nx] = [
        int(
            c.allowed
            and (c.major_exception_approved or major_matches(c.major, c.allowed_majors) is True)
        )
        for c in candidates
    ]
    for key, index in extra.items():
        upper[index] = resources[key].extra_limit
    integer = np.zeros(n)
    integer[: nx + len(extra)] = 1
    rows, lower, maxima = [], [], []

    def constraint(entries, maximum, minimum=-np.inf):
        rows.append(entries)
        lower.append(minimum)
        maxima.append(maximum)

    by_request = {}
    usages = {key: {} for key in resources}
    for index, candidate in enumerate(candidates):
        by_request.setdefault(candidate.request, {})[index] = 1
        for key, amount in candidate.resources.items():
            usages[key][index] = amount
    for entries in by_request.values():
        constraint(entries, 1)
    for key, resource in resources.items():
        entries = dict(usages[key])
        if key in extra:
            entries[extra[key]] = -resource.extra_unit
        constraint(entries, resource.remaining)
        if resource.balance_group is not None:
            entries = {i: a / resource.capacity for i, a in usages[key].items()}
            entries[peak[resource.balance_group]] = -1
            constraint(entries, -resource.occupied / resource.capacity)
        if key in spread:
            for count in range(spread_limits[key] + 1):
                slope = 2 * (resource.occupied + count) / resource.capacity**2
                entries = {i: amount * slope for i, amount in usages[key].items()}
                entries[spread[key]] = -1
                constraint(entries, count**2 / resource.capacity**2)
    for group, limit in expansion_limits.items():
        constraint({extra[k]: 1 for k in extra if resources[k].expansion_group == group}, limit)
    for a, b in conflicts:
        if a == b or not (0 <= a < nx and 0 <= b < nx):
            raise AllocationError("Invalid incompatible candidate pair")
        constraint({a: 1, b: 1}, 1)

    objectives = []
    for name, values in (
        ("placements", [1] * nx),
        ("priority", [c.priority for c in candidates]),
        ("score", [c.value for c in candidates]),
    ):
        vector = np.zeros(n)
        vector[:nx] = values
        if name == "score":
            for key, index in extra.items():
                vector[index] = -resources[key].extra_cost
        objectives.append((name, vector))
    balance = np.zeros(n)
    for index in peak.values():
        balance[index] = -1
    objectives.append(("balance", balance))
    spread_objective = np.zeros(n)
    for index in spread.values():
        spread_objective[index] = -1
    objectives.append(("balance_spread", spread_objective))
    if balance_before_score:
        order = {name: index for index, name in enumerate(
            ("placements", "priority", "balance", "balance_spread", "score")
        )}
        objectives.sort(key=lambda item: order[item[0]])
    stable = np.zeros(n)
    stable[:nx] = np.arange(nx, 0, -1) / nx
    if stable_order:
        objectives.append(("stable_order", stable))
    deadline = started + time_limit
    incumbent = None
    completed = []
    optimal = True
    stopped_at = None
    stop_reason = "time limit"
    placement_upper_bound = len(by_request)
    coordinates = [
        (row, index, amount)
        for row, entries in enumerate(rows)
        for index, amount in entries.items()
        if amount
    ]
    matrix = coo_matrix(
        (
            [v for _, _, v in coordinates],
            ([r for r, _, _ in coordinates], [i for _, i, _ in coordinates]),
        ),
        shape=(len(rows), n),
    ).tocsr()
    for name, objective in objectives:
        if not np.any(objective):
            continue
        remaining = deadline - monotonic()
        if remaining <= 0:
            optimal = False
            stopped_at = name
            break
        result = milp(
            -objective,
            integrality=integer,
            bounds=Bounds(np.zeros(n), upper),
            constraints=LinearConstraint(matrix, lower, maxima),
            options={"time_limit": remaining, "mip_rel_gap": 0},
        )
        if result.x is None:
            if incumbent is None:
                raise AllocationError(f"No validated allocation: {result.message}")
            optimal = False
            stopped_at = name
            stop_reason = "time limit" if getattr(result, "status", 1) == 1 else "solver stopped"
            break
        values = np.asarray(result.x).copy()
        if values.shape != (n,) or not np.isfinite(values).all():
            raise AllocationError("Solver returned non-finite values")
        rounded = np.rint(values[: nx + len(extra)])
        if np.max(np.abs(values[: nx + len(extra)] - rounded)) > 1e-5:
            raise AllocationError("Solver returned a fractional allocation")
        values[: nx + len(extra)] = rounded
        actual = matrix @ values
        if (
            np.any(values < -1e-6)
            or np.any(values > upper + 1e-6)
            or np.any(actual < np.asarray(lower) - 1e-6)
            or np.any(actual > np.asarray(maxima) + 1e-6)
        ):
            raise AllocationError("Solver allocation violates a constraint")
        incumbent = values
        if name == "placements":
            bound = getattr(result, "mip_dual_bound", None)
            if result.success:
                placement_upper_bound = int(round(sum(values[:nx])))
            elif bound is not None and isfinite(bound):
                placement_upper_bound = min(placement_upper_bound, floor(-bound + 1e-6))
        if not result.success:
            optimal = False
            stopped_at = name
            stop_reason = "time limit" if getattr(result, "status", 1) == 1 else "solver stopped"
            break
        completed.append(name)
        best = float(objective @ values)
        # Count is integral; later stages cannot sacrifice a resolved request.
        tolerance = 0 if name == "placements" else 1e-7
        matrix = vstack([matrix, coo_matrix(objective.reshape(1, -1))], format="csr")
        lower.append(best - tolerance)
        maxima.append(np.inf)
    if incumbent is None:
        raise AllocationError("Time limit reached before finding an allocation")
    chosen = tuple(np.flatnonzero(incumbent[:nx] > 0.5))
    # Report only expansions actually required by chosen placements, even if their
    # configured cost is zero and the solver left unnecessary extra capacity on.
    additions = {}
    for key in extra:
        consumed = sum(candidates[i].resources.get(key, 0) for i in chosen)
        needed = max(
            0, ceil((consumed - resources[key].remaining - 1e-7) / resources[key].extra_unit)
        )
        if needed:
            additions[key] = needed
    return Result(
        chosen,
        additions,
        "Optimal" if optimal else f"Feasible ({stop_reason}; {stopped_at} unfinished)",
        optimal,
        tuple(completed),
        stopped_at,
        placement_upper_bound,
        monotonic() - started,
        {name: float(objective @ incumbent) for name, objective in objectives if np.any(objective)},
    )

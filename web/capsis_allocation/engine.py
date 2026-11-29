"""One resource-constrained allocator; adapters supply facts, never solver code.

The website's legacy policy and the opt-in course_access research policy use the
same constraints and solver. Research stages put balance before requested sections
and learned scores. Completed stages are locked; every returned integer solution
is independently checked, including incumbents at the shared time limit.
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


class AllocationTimeout(AllocationError):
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
    requested: bool = False
    disruption: float = 0
    senior_access: bool = False
    category_preference: float = 0


@dataclass(frozen=True)
class Resource:
    remaining: float
    extra_limit: int = 0
    extra_unit: float = 1
    extra_cost: float = 0
    expansion_group: Hashable | None = None
    # Fixed projected-occupancy targets, grouped by course.
    balance_group: Hashable | None = None
    occupied: float = 0
    capacity: float | None = None
    # An authorized optional opening, represented by one binary expansion unit.
    opening: bool = False


@dataclass(frozen=True)
class SeniorSeatPreference:
    allowance_pp: float = 0
    baseline_seniors: dict = field(default_factory=dict)
    baseline_access: dict = field(default_factory=dict)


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
    objective_policy: str = "legacy"
    balance_tolerance_pp: float = 0
    balance: tuple[dict, ...] = ()
    stage_results: dict = field(default_factory=dict)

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
            "objective_policy": self.objective_policy,
            "balance_tolerance_pp": self.balance_tolerance_pp,
            "balance": list(self.balance),
            "stage_results": self.stage_results,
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
    candidates,
    resources,
    *,
    conflicts=(),
    expansion_limits=None,
    time_limit=15,
    stable_order=True,
    objective_policy="legacy",
    balance_tolerance_pp=0,
    department_section_grants=None,
    required_requests=(),
    senior_preference=None,
    use_category_preference=False,
):
    """Allocate facts supplied by an adapter, without inferring missing evidence.

    Each request must denote one distinct student/course accommodation; duplicate
    submissions must share that identifier. Resource inventory must include every
    offered section and fixed, approved balancing target, even without candidates.
    This low-level API does not verify the provenance of those supplied facts.

    course_access locks access, recorded priorities, minimum authorized openings,
    per-course fill-rate gaps, and then dispersion. Requested sections, disruption,
    resource cost and learned scores follow. Zero tolerance preserves each course's
    gap and squared-fill dispersion from one jointly feasible balance plan. An
    explicitly nonzero tolerance relaxes gap bounds and leaves dispersion as a
    balance-stage preference; the final dispersion is still reported.

    A department benchmark supplies counts of new grants on the same fixed section
    inventory. It sets a minimum access count and a hard maximum fill gap per course.
    Once those targets hold, section preference may improve before tightening balance.
    Each required request must receive exactly one option, including a retained seat.
    """
    started = monotonic()
    candidates = list(candidates)
    required_requests = set(required_requests)
    resources = dict(resources)
    expansion_limits = dict(expansion_limits or {})
    _finite(time_limit, "time limit", 0.001)
    if objective_policy not in ("legacy", "course_access"):
        raise AllocationError("Unknown objective policy")
    _finite(balance_tolerance_pp, "balance tolerance", 0)
    if balance_tolerance_pp > 100 or (objective_policy == "legacy" and balance_tolerance_pp):
        raise AllocationError("Balance tolerance must be 0..100 and requires course_access policy")
    research = objective_policy == "course_access"
    if not isinstance(use_category_preference, bool) or (use_category_preference and not research):
        raise AllocationError("Category preference requires the course_access policy")
    nx = len(candidates)
    for candidate in candidates:
        if any(
            not isinstance(flag, (bool, np.bool_))
            for flag in (candidate.allowed, candidate.major_exception_approved, candidate.requested,
                         candidate.senior_access)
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
        _finite(candidate.disruption, "disruption", 0)
        _finite(candidate.category_preference, "category preference", 0)
        if candidate.category_preference > 1:
            raise AllocationError("Category preference must be between zero and one")
        for key, amount in candidate.resources.items():
            if key not in resources:
                raise AllocationError(f"Unknown resource: {key}")
            _finite(amount, "resource consumption", 0)
    if required_requests - {candidate.request for candidate in candidates}:
        raise AllocationError("Every required request must have at least one option")
    for resource in resources.values():
        _finite(resource.remaining, "remaining resource", 0)
        _finite(resource.extra_limit, "expansion limit", 0)
        if int(resource.extra_limit) != resource.extra_limit:
            raise AllocationError("Expansion limits must be integers")
        _finite(resource.extra_unit, "expansion size", 0.000001)
        _finite(resource.extra_cost, "expansion cost", 0)
        if not isinstance(resource.opening, (bool, np.bool_)) or (
            resource.opening and resource.extra_limit != 1
        ):
            raise AllocationError("An opening must be a boolean flag with one authorized expansion")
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
    inventory = {}
    for key, resource in resources.items():
        if resource.balance_group is not None:
            inventory.setdefault(resource.balance_group, []).append(key)
    benchmark = department_section_grants is not None
    if senior_preference is not None:
        _finite(senior_preference.allowance_pp, "E4 balance allowance", 0)
        if not benchmark or senior_preference.allowance_pp > 100:
            raise AllocationError(
                "E4 preference requires a department benchmark and an allowance of 0..100"
            )
    department_access, department_gaps = {}, {}
    if benchmark:
        if not research or balance_tolerance_pp:
            raise AllocationError(
                "A department benchmark requires course_access with zero tolerance"
            )
        if not inventory or any(r.opening for r in resources.values()):
            raise AllocationError("A department benchmark needs a fixed offered-section inventory")
        reference_sections = {key for keys in inventory.values() for key in keys}
        if (
            not isinstance(department_section_grants, dict)
            or set(department_section_grants) != reference_sections
        ):
            raise AllocationError(
                "Department grants must cover every offered section, including zero"
            )
        for count in department_section_grants.values():
            if type(count) is not int or count < 0:
                raise AllocationError("Department section grants must be nonnegative integers")
        for candidate in candidates:
            section_use = [
                amount for key, amount in candidate.resources.items()
                if key in reference_sections and amount
            ]
            if section_use != [1]:
                raise AllocationError("A department benchmark counts one course seat per placement")
        for group, keys in inventory.items():
            department_access[group] = sum(department_section_grants[k] for k in keys)
            fills = [
                (resources[k].occupied + department_section_grants[k]) / resources[k].capacity
                for k in keys
            ]
            if len(keys) > 1:
                department_gaps[group] = max(fills) - min(fills)

    def balance_report(chosen, reference=None):
        report = []
        for group, keys in inventory.items():
            sections = []
            for key in keys:
                r = resources[key]
                final = r.occupied + sum(candidates[i].resources.get(key, 0) for i in chosen)
                sections.append(
                    {
                        "resource": str(key),
                        "capacity": r.capacity,
                        "starting_enrollment": r.occupied,
                        "final_enrollment": final,
                        "fill": final / r.capacity,
                    }
                )
            fills = [s["fill"] for s in sections]
            applicable = len(keys) > 1
            mean = sum(fills) / len(fills)
            ref = reference.get(group) if reference is not None else None
            report.append(
                {
                    "course": str(group),
                    "sections": sections,
                    "final_gap_pp": 100 * (max(fills) - min(fills)) if applicable else None,
                    "mean_absolute_deviation_pp": 100
                    * sum(abs(f - mean) for f in fills)
                    / len(fills)
                    if applicable
                    else None,
                    "reference_gap_pp": 100 * ref if ref is not None and applicable else None,
                }
            )
            if benchmark:
                access = sum(s["final_enrollment"] - s["starting_enrollment"] for s in sections)
                department_gap = department_gaps.get(group)
                report[-1].update(
                    department_access=department_access[group],
                    access_change=access - department_access[group],
                    department_gap_pp=None if department_gap is None else 100 * department_gap,
                    gap_change_pp=(
                        None if department_gap is None
                        else 100 * ((max(fills) - min(fills)) - department_gap)
                    ),
                )
        return tuple(report)

    if not nx:
        if any(department_access.values()):
            raise AllocationError("No allocation can meet department access and balance targets")
        return Result(
            (),
            {},
            "Optimal (no candidates)",
            True,
            (),
            placement_upper_bound=0,
            objective_policy=objective_policy,
            balance_tolerance_pp=balance_tolerance_pp,
            balance=balance_report(()),
        )
    extra = {
        key: nx + i
        for i, (key, r) in enumerate((item for item in resources.items() if item[1].extra_limit))
    }
    groups = [group for group, keys in inventory.items() if not research or len(keys) > 1]
    peak = {key: nx + len(extra) + i for i, key in enumerate(groups)}
    # Convex secondary balance prevents a fixed full section from masking poor
    # distribution among the remaining sections. Seat consumption must be integral.
    spread_limits = {}
    balancing_demands = {}
    for candidate in candidates:
        for key, amount in candidate.resources.items():
            if resources[key].balance_group not in groups:
                continue
            if amount != int(amount):
                raise AllocationError("Balancing resources require integer seat consumption.")
            demands = balancing_demands.setdefault(key, {})
            demands[candidate.request] = max(demands.get(candidate.request, 0), amount)
    for key, resource in resources.items():
        if resource.balance_group not in groups:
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
    for group, gap in department_gaps.items():
        allowance = senior_preference.allowance_pp / 100 if senior_preference else 0
        upper[peak[group]] = gap + allowance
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
    for request, entries in by_request.items():
        constraint(entries, 1, 1 if request in required_requests else -np.inf)
    for group, minimum in department_access.items():
        entries = {
            index: amount
            for key in inventory[group]
            for index, amount in usages[key].items()
            if amount
        }
        if senior_preference:
            minimum = max(minimum, senior_preference.baseline_access.get(group, 0))
            seniors = {index: 1 for index in entries if candidates[index].senior_access}
            baseline = senior_preference.baseline_seniors.get(group, 0)
            constraint(seniors, np.inf, baseline)
            if senior_preference.allowance_pp and group in department_gaps:
                allowance = senior_preference.allowance_pp / 100
                # With the same E4 access as the strict plan, the original gap
                # still applies. The separate bound caps any increase at allowance.
                constraint({peak[group]: 1, **{i: -allowance for i in seniors}},
                           department_gaps[group] - allowance * baseline)
        constraint(entries, np.inf, minimum)
    for key, resource in resources.items():
        entries = dict(usages[key])
        if key in extra:
            entries[extra[key]] = -resource.extra_unit
        constraint(entries, resource.remaining)
        if resource.balance_group is not None and not research:
            entries = {i: a / resource.capacity for i, a in usages[key].items()}
            entries[peak[resource.balance_group]] = -1
            constraint(entries, -resource.occupied / resource.capacity)
        if key in spread:
            for count in range(spread_limits[key] + 1):
                slope = 2 * (resource.occupied + count) / resource.capacity**2
                entries = {i: amount * slope for i, amount in usages[key].items()}
                entries[spread[key]] = -1
                constraint(entries, count**2 / resource.capacity**2)
    if research:
        # Both directions for every section pair define max(fill) - min(fill).
        # Denominators are constants, never expansion decisions.
        for group in groups:
            for a in inventory[group]:
                for b in inventory[group]:
                    if a == b:
                        continue
                    ra, rb = resources[a], resources[b]
                    entries = {i: amount / ra.capacity for i, amount in usages[a].items()}
                    for i, amount in usages[b].items():
                        entries[i] = entries.get(i, 0) - amount / rb.capacity
                    entries[peak[group]] = -1
                    constraint(entries, rb.occupied / rb.capacity - ra.occupied / ra.capacity)
    for group, limit in expansion_limits.items():
        constraint({extra[k]: 1 for k in extra if resources[k].expansion_group == group}, limit)
    for a, b in conflicts:
        if a == b or not (0 <= a < nx and 0 <= b < nx):
            raise AllocationError("Invalid incompatible candidate pair")
        constraint({a: 1, b: 1}, 1)

    def candidate_objective(values):
        vector = np.zeros(n)
        vector[:nx] = values
        return vector

    objectives = [
        ("placements", candidate_objective([1] * nx)),
        ("priority", candidate_objective([c.priority for c in candidates])),
    ]
    score = candidate_objective([c.value for c in candidates])
    costs = candidate_objective([-c.disruption for c in candidates])
    openings = np.zeros(n)
    for key, index in extra.items():
        costs[index] = -resources[key].extra_cost
        openings[index] = -int(resources[key].opening)
    balance = np.zeros(n)
    for index in peak.values():
        balance[index] = -1
    spread_objective = np.zeros(n)
    for index in spread.values():
        spread_objective[index] = -1
    if research:
        requested = ("requested", candidate_objective([int(c.requested) for c in candidates]))
        balance_stages = [("balance_gap", balance), ("balance_spread", spread_objective)]
        objectives.append(("openings", openings))
        if senior_preference:
            objectives.append(
                ("senior_access", candidate_objective([int(c.senior_access) for c in candidates]))
            )
        preference_stages = (
            [requested, *balance_stages]
            if benchmark and not senior_preference else [*balance_stages, requested]
        )
        if use_category_preference:
            category = ("tree_category", candidate_objective(
                [c.category_preference for c in candidates]
            ))
            # Never trade away course access or the applicable balance stages.
            position = next(i for i, stage in enumerate(preference_stages)
                            if stage[0] == "balance_spread") + 1
            preference_stages.insert(position, category)
        objectives.extend(preference_stages)
        objectives.extend([("disruption", costs), ("score", score)])
    else:
        for key, index in extra.items():
            score[index] = -resources[key].extra_cost
        objectives.extend(
            [("score", score), ("balance", balance), ("balance_spread", spread_objective)]
        )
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
    gap_rows = {}
    balance_reference = {}
    stage_results = {}

    def actual_gaps(values):
        result = {}
        for group in groups:
            fills = [
                (resources[k].occupied + sum(a * values[i] for i, a in usages[k].items()))
                / resources[k].capacity
                for k in inventory[group]
            ]
            result[group] = max(fills) - min(fills)
        return result

    def lock_upper(entries, maximum):
        nonlocal matrix
        row = np.zeros(n)
        for index, amount in entries.items():
            row[index] = amount
        index = len(lower)
        matrix = vstack([matrix, coo_matrix(row.reshape(1, -1))], format="csr")
        lower.append(-np.inf)
        maxima.append(maximum + 1e-7)
        return index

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
        gap = getattr(result, "mip_gap", None)
        bound = getattr(result, "mip_dual_bound", None)
        stage_results[name] = {
            "optimal": bool(result.success),
            "status": getattr(result, "status", None),
            "relative_gap": float(gap) if gap is not None and isfinite(gap) else None,
            "objective_upper_bound": -float(bound)
            if bound is not None and isfinite(bound)
            else None,
        }
        if result.x is None:
            if incumbent is None:
                if benchmark and getattr(result, "status", None) == 2:
                    raise AllocationError(
                        "No feasible allocation meets department access and balance targets"
                    )
                if getattr(result, "status", None) == 1:
                    raise AllocationTimeout("Time limit reached before finding an allocation")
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
        if research and name == "balance_gap":
            balance_reference = actual_gaps(values)
            for group, gap in balance_reference.items():
                gap_rows[group] = lock_upper({peak[group]: 1}, gap)
            # Lock a jointly feasible vector, not independently optimal targets.
            continue
        if research and name == "balance_spread":
            balance_reference = actual_gaps(values)
            for group, gap in balance_reference.items():
                maxima[gap_rows[group]] = gap + balance_tolerance_pp / 100 + 1e-7
                if balance_tolerance_pp == 0:
                    indices = {spread[k]: 1 for k in inventory[group] if k in spread}
                    # Actual integer loads define the bound, not loose epigraph values.
                    dispersion = 0
                    for k in inventory[group]:
                        r = resources[k]
                        used = sum(a * values[i] for i, a in usages[k].items())
                        dispersion += ((r.occupied + used) ** 2 - r.occupied**2) / r.capacity**2
                    if indices:
                        lock_upper(indices, dispersion)
            continue
        # Count is integral; later stages cannot sacrifice a resolved request.
        tolerance = 0 if name == "placements" else 1e-7
        matrix = vstack([matrix, coo_matrix(objective.reshape(1, -1))], format="csr")
        lower.append(best - tolerance)
        maxima.append(np.inf)
    if incumbent is None:
        raise AllocationTimeout("Time limit reached before finding an allocation")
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
        objective_policy,
        balance_tolerance_pp,
        balance_report(chosen, balance_reference),
        stage_results,
    )


"""DataFrame adapter to the shared allocator; no separate optimization logic."""

from collections import Counter

import pandas as pd

from .allocation import AllocationError, Candidate, Resource, allocate
from .data import NEW


def allocate_rows(
    f,
    free,
    *,
    max_added,
    seat_cost,
    new_cost,
    new_capacity,
    max_new_sections=None,
    rooms=None,
    allowed=None,
    conflicts=(),
    moves=False,
    sections=None,
):
    """Translate research options and explicitly simulated resources into common inputs."""
    f = f.reset_index(drop=True).copy()
    if f.empty:
        f["chosen"] = pd.Series(dtype=int)
        f.attrs.update(added={}, new=[], status="Optimal (no candidates)")
        return f
    invalid = f.option_id.ne(NEW) & (f.crn.isna() | f.crn.le(0) | f.crn.mod(1).ne(0))
    if invalid.any():
        raise AllocationError(
            "Each existing-section option must have a valid positive integer CRN."
        )
    used = f["crn"]
    if moves:
        used = pd.concat([used, f["move_to"]])
    crns = sorted(set(used.dropna().astype(int)))
    own = set(f.loc[f["tier"].isin([0, 1, 2]), "crn"].dropna().astype(int)) if moves else set(crns)
    resources = {}
    for crn in crns:
        limit = max_added if crn in own else 0
        remaining = float(free.get(crn, 0)) if free is not None else 0
        section = None
        if sections is not None and "crn" in sections:
            matched = sections[pd.to_numeric(sections.crn, errors="coerce") == crn]
            section = matched.iloc[0] if not matched.empty else None
        balance_capacity = None
        if section is not None:
            room = section.get("room_capacity")
            balance_capacity = room if room is not None and pd.notna(room) else section.capacity
        # Known physical room limits must not be overridden by a simulation allowance.
        if sections is not None and {"crn", "room_capacity", "capacity"} <= set(sections):
            rows = sections[pd.to_numeric(sections.crn, errors="coerce") == crn]
            if not rows.empty:
                r = rows.iloc[0]
                if pd.notna(r.room_capacity) and pd.notna(r.capacity):
                    occupied = max(0, float(r.capacity) - remaining)
                    physical_left = max(0, float(r.room_capacity) - occupied)
                    remaining = min(remaining, physical_left)
                    limit = min(limit, max(0, int(physical_left - remaining)))
        resources[("section", crn)] = Resource(
            remaining,
            extra_limit=limit,
            extra_cost=seat_cost,
            balance_group=section.course
            if balance_capacity is not None and pd.notna(balance_capacity) and balance_capacity > 0
            else None,
            capacity=float(balance_capacity)
            if balance_capacity is not None and pd.notna(balance_capacity) and balance_capacity > 0
            else None,
            occupied=max(
                0, float(section.capacity) - (float(free.get(crn, 0)) if free is not None else 0)
            )
            if section is not None and pd.notna(section.capacity)
            else 0,
        )
    courses = list(dict.fromkeys(f.loc[f.option_id == NEW, "course"]))
    caps = sections.groupby("course")["capacity"].median().to_dict() if sections is not None else {}
    for course in courses:
        cap = caps.get(course)
        cap = float(cap) if cap is not None and pd.notna(cap) and cap > 0 else new_capacity
        resources[("new", course)] = Resource(
            0,
            extra_limit=1,
            extra_unit=cap,
            extra_cost=new_cost,
            expansion_group="new_sections" if max_new_sections is not None else None,
        )
    room_groups = list((rooms or {}).items())
    for i, (_, remaining) in enumerate(room_groups):
        resources[("room", i)] = Resource(float(remaining))
    candidates = []
    for i, row in f.iterrows():
        consumption = Counter()
        used_crns = []
        if row.option_id == NEW:
            consumption[("new", row.course)] = 1
        elif pd.notna(row.crn):
            used_crns.append(int(row.crn))
        if moves and pd.notna(row.move_to):
            used_crns.append(int(row.move_to))
        for crn in used_crns:
            consumption[("section", crn)] += 1
            for j, (group, _) in enumerate(room_groups):
                if crn in group:
                    consumption[("room", j)] += 1
        majors = row.get("allowed_majors", ())
        if majors is None or isinstance(majors, float) and pd.isna(majors):
            majors = ()
        elif isinstance(majors, str):
            majors = tuple(v.strip() for v in majors.split(",") if v.strip())
        elif not isinstance(majors, (tuple, list, set, frozenset)):
            raise AllocationError("Allowed majors must be a list of codes or comma-separated codes.")
        priority = row.get("priority", 0)
        priority = 0 if pd.isna(priority) else float(priority)
        candidates.append(
            Candidate(
                row.request_id,
                dict(consumption),
                priority=priority,
                value=float(row.value),
                allowed=bool(allowed[i]) if allowed is not None else True,
                major=row.get("major"),
                allowed_majors=tuple(majors),
                major_exception_approved=row.get("major_exception_approved", False) in (True, 1),
            )
        )
    result = allocate(
        candidates,
        resources,
        conflicts=conflicts,
        expansion_limits={"new_sections": max_new_sections} if max_new_sections is not None else {},
        time_limit=60,
    )
    f["chosen"] = 0
    if result.chosen:
        f.loc[list(result.chosen), "chosen"] = 1
    f.attrs.update(
        added={key[1]: value for key, value in result.additions.items() if key[0] == "section"},
        new=[key[1] for key in result.additions if key[0] == "new"],
        status=result.status,
        objectives=list(result.completed_objectives),
        allocation_diagnostics=result.diagnostics,
    )
    return f

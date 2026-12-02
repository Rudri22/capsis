"""Turn each allocation decision into concrete staff action steps.

The tree says WHAT (category) and the explainer says WHY. This adds HOW:
the exact operational steps a coordinator follows to carry the decision out --
including the capacity-increase arithmetic (from/to seats, room ceiling, how
many students are waiting on that same section).

Reads the corrected allocation (real occupancy) plus the section roster and
physical room sizes, and emits one 'Staff action steps' string per request.
"""
import re, io, zipfile
from pathlib import Path
import pandas as pd

import os
# Base paths (override with env vars to run from another layout).
ROOT = Path(os.environ.get("CAPSIS_ROOT", Path(__file__).resolve().parents[2]))
SB = Path(os.environ.get("CAPSIS_SPRING_BUILD", Path(__file__).with_name("build")))
CLEAN = SB / "clean"

# physical room sizes (department table) -- same mapping as the feature build
_rooms = pd.read_csv(io.BytesIO(zipfile.ZipFile(ROOT / "last_final_data/other data/resis source tables.zip").read("rooms.csv")), dtype=str)
PHYS = dict(zip(_rooms.room, pd.to_numeric(_rooms.capacity, errors="coerce")))
BLD = {"Ray Irani Oxy Eng'g Complex": "IOEC", "Bechtel Engineering Building": "BECHTA",
       "Munib &Angela Masri Complex": "MAMC", "CCC Science Research Blg.(SRB)": "SRB",
       "Dar AlHandasah Shair&P Arch B.": "ARCH", "Raymond Ghosn Building": "RGB",
       "Annex": "ANNEX", "Van Dyck Hall": "VANDYK"}


def physical_size(loc):
    if not loc or str(loc).strip().upper() == "TBA":
        return None
    m = re.match(r"^(.*?)\s+([A-Za-z]?\d+[A-Za-z-]*|ELH)$", str(loc).strip())
    if not m:
        return None
    code = BLD.get(m.group(1).strip())
    if not code:
        return None
    room = re.sub(r"^M(?=\d)", "", m.group(2))
    v = PHYS.get(f"{code} {room}")
    return int(v) if v is not None and not pd.isna(v) else None


# course expansion ceilings (learned from history): the most seats this course
# has ever been grown per section. Caps the water-fill so labs the department
# never expands (e.g. EECE 451L -> 2, EECE 462L -> 0) aren't inflated.
try:
    _CC = pd.read_csv(Path(__file__).with_name("course_ceilings.csv"))
    COURSE_CEILING = dict(zip(_CC.course, _CC.ceiling))
except FileNotFoundError:
    COURSE_CEILING = {}


def _balanced_expansion(course, sec, occ, waiting):
    """Spread `waiting` extra students across ALL of a course's full sections,
    keeping section occupancy level (water-filling) and never exceeding each
    section's physical room OR the course's historical expansion ceiling.
    Returns {crn: {cur, cap, new_cap, add}} and the number still unseated."""
    rows = sec[sec.course == course]
    course_ceiling = COURSE_CEILING.get(course)   # seats-per-section the dept has historically added
    plan = {}
    for crn, s in rows.iterrows():
        cap = int(s.cap) if pd.notna(s.cap) else 0
        e = int(occ.get(crn, 0))
        phys = physical_size(s.room) or cap
        phys = max(phys, e, cap)
        # a section can grow to its physical room, but never past published + the
        # course's historical ceiling (if we have history for the course)
        ceil = phys if course_ceiling is None else min(phys, cap + int(course_ceiling))
        ceil = max(ceil, e)
        plan[crn] = {"cur": e, "cap": cap, "proj": e, "ceil": ceil}
    # water-fill: each seat goes to the section with the lowest projected occupancy
    # that still has physical headroom -> levels the sections
    seated = 0
    for _ in range(waiting):
        cand = [c for c, p in plan.items() if p["proj"] < p["ceil"]]
        if not cand:
            break
        target = min(cand, key=lambda c: (plan[c]["proj"], c))
        plan[target]["proj"] += 1
        seated += 1
    out = {}
    for crn, p in plan.items():
        new_cap = max(p["cap"], p["proj"])
        out[crn] = {"cur": p["cur"], "cap": p["cap"], "new_cap": new_cap,
                    "add": new_cap - p["cap"], "ceil": p["ceil"]}
    return out, waiting - seated


def build_steps():
    a = pd.read_csv(SB / "features/spring_allocation.csv", dtype=str, keep_default_na=False)
    enr = pd.read_csv(CLEAN / "enrollments.csv", dtype=str, keep_default_na=False)
    occ = enr.groupby("crn").size().to_dict()
    sec = pd.read_csv(CLEAN / "sections.csv", dtype=str, keep_default_na=False).drop_duplicates("crn").set_index("crn")
    sec["cap"] = pd.to_numeric(sec.capacity, errors="coerce")

    def info(crn):
        if crn not in sec.index:
            return None
        s = sec.loc[crn]
        cap = int(s.cap) if pd.notna(s.cap) else 0
        e = int(occ.get(crn, 0))
        phys = physical_size(s.room) or cap
        return {"cap": cap, "enr": e, "phys": max(phys, e, cap), "room": s.room,
                "seats_left": max(0, cap - e), "room_left": max(0, max(phys, e, cap) - e)}

    # waiting students per COURSE (everyone the allocator couldn't seat in an open seat)
    inc_rows = a[a.Outcome.str.startswith("full - capacity increase")]
    course_waiting = inc_rows.groupby("Course").size().to_dict()
    # one balanced expansion plan per course, spread across its full sections
    EXPANSION = {}
    for course, w in course_waiting.items():
        EXPANSION[course] = _balanced_expansion(course, sec, occ, int(w))

    def plan_text(course):
        plan, overflow = EXPANSION[course]
        parts = [f"CRN {crn} {d['cap']}→{d['new_cap']} (+{d['add']})"
                 for crn, d in sorted(plan.items()) if d["add"] > 0]
        txt = "; ".join(parts) if parts else "no section can expand"
        if overflow > 0:
            txt += f"; {overflow} student(s) still unseated → open a new section"
        return txt

    steps = []
    for r in a.itertuples():
        oc, reqc, alloc = r.Outcome, r._4, r._6  # Requested CRN, Allocated CRN (positional)
        reqc = getattr(r, "Requested CRN", reqc)
        alloc = getattr(r, "Allocated CRN", alloc)
        i = info(reqc) if reqc else None
        if i is None and oc in ("placed in requested section", "placed in another section") and alloc:
            i = info(alloc)

        if oc == "placed in requested section":
            s = f"Register the student in CRN {reqc} ({i['seats_left']} published seat(s) open). No capacity change needed."
        elif oc == "already registered in requested section":
            s = f"No action — the student is already enrolled in CRN {reqc}."
        elif oc == "placed in another section":
            ai = info(alloc)
            s = (f"Requested CRN {reqc} is full ({i['enr']}/{i['cap']}). "
                 f"Register the student in CRN {alloc} instead — same course, {ai['seats_left']} seat(s) open. No capacity change needed.")
        elif oc == "placed (any section)":
            s = f"Student is flexible on section. Register in CRN {alloc} (open seat). No capacity change needed."
        elif oc.startswith("full - capacity increase"):
            course = r.Course
            waiting = course_waiting.get(course, 1)
            s = (f"CRN {reqc} is full ({i['enr']}/{i['cap']}). {waiting} student(s) are waiting on this course "
                 f"across its full sections. Rather than maxing one section, spread the increase to keep sections "
                 f"balanced — recommended: {plan_text(course)}. "
                 f"STEP: approve the balanced increase above, then register this student into one of the expanded "
                 f"sections (respecting their timetable).")
        elif oc.startswith("full - no room to expand"):
            det = f"CRN {reqc} is full ({i['enr']}/{i['cap']}) and its room ({i['room']}) is at its physical limit ({i['phys']}). " if i else "The requested section is full and its room is at its physical limit. "
            s = det + "Cannot expand in place. STEP: open a new section (or relocate to a larger room) for this course."
        elif oc == "new section (staff review)":
            s = ("All existing sections of this course are full with no room to expand. "
                 "STEP: open a new section for the course and assign a room/time.")
        elif oc == "rejected (catalogue)":
            s = ("Do not place. The student's class standing is below the level the department has ever "
                 "admitted to this course, so prerequisites cannot be met. STEP: advise the student to take "
                 "the prerequisite course(s) first.")
        else:
            s = "Refer to a coordinator."
        steps.append(s)

    a["Staff action steps"] = steps
    return a


if __name__ == "__main__":
    out = build_steps()
    out.to_csv(SB / "features/spring_allocation_with_steps.csv", index=False)
    # show one worked example per decision type
    seen = set()
    for _, r in out.iterrows():
        if r["Outcome"] not in seen:
            seen.add(r["Outcome"])
            print(f"[{r['Outcome']}]  {r['Course']} {r['Student year']}")
            print("   ", r["Staff action steps"])
            print()
    print("wrote", SB / "features/spring_allocation_with_steps.csv", f"({len(out)} rows)")

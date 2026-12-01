"""Run the real tree -> PR#53 joint optimizer on prospective Spring 202720.

The last-and-final `run_system` is wired for RETROSPECTIVE replay (it requires a
confirmed Fall timetable or a historical reconstruction). Spring 202720 is a
genuinely unseen, forward-looking term with empty sections, so we replicate the
same stages at the `propose()` level, which has no retrospective requirement:

  feasibility check (real PR#53 checker)  ->  tree prediction (10-input model)
  ->  standing/catalogue guard  ->  joint allocator (propose)

No registrations are modified; sections start empty (occupied=0) and seats come
from each section's published capacity. Room resources carry the physical room
size for capacity-increase evidence only; base placement binds on section seats.
"""
import sys, re, json
from pathlib import Path
import pandas as pd
import joblib

import os
# Base paths (override with env vars to run from another layout).
# ROOT = repo checkout; SB = Spring 202720 build dir holding clean/ and features/.
ROOT = Path(os.environ.get("CAPSIS_ROOT", Path(__file__).resolve().parents[2]))
SB = Path(os.environ.get("CAPSIS_SPRING_BUILD", "/home/claude/spring-build"))
LAF = ROOT / "last-and-final-system"
CLEAN = SB / "clean"
TERM = "202720"
BAD = {"202720-0071", "202720-0197", "202720-0252"}
MODEL = ROOT / "local-output/verify-refactor/models/tree_selected_inputs_final.joblib"

# PR#53 import order (same as the Fall runner / competition build)
sys.path[:0] = [str(LAF), str(LAF / "pr53/web"), str(LAF / "replay_model"), str(ROOT / "model")]
from feasibility_stage import create_checker, check_options
from joint_stage import propose
from candidate_evidence import SeatEvidence, RoomEvidence
from capsis_allocation import Resource
from model_selection import SELECTED_INPUTS
from standing_guard import build_floors, apply_guard, YEAR

LVL_OF = {v: k for k, v in YEAR.items()}
# priority_context accepts E1..E4 or 'graduate'; GR/PhD both map to graduate
CLASS_LABEL = {1: "E1", 2: "E2", 3: "E3", 4: "E4", 5: "graduate", 6: "graduate"}


def class_label(v):
    try:
        return CLASS_LABEL.get(int(float(v)))
    except (TypeError, ValueError):
        return None


def read(p):
    return pd.read_csv(p, dtype=str, keep_default_na=False)


def num(x):
    try:
        f = float(x)
        return int(f) if f.is_integer() else f
    except (TypeError, ValueError):
        return None


# ---- current RESIS occupancy + physical room sizes -----------------------
# Sections are NOT empty: students have already registered. Each section starts
# at its current enrolled count, and requesters compete for the seats left.
# A full section in a larger physical room can still expand up to the room size.
import re as _re, zipfile as _zip, io as _io
import numpy as _np
_enr = read(CLEAN / "enrollments.csv")
OCCUPIED = _enr.groupby("crn").size().to_dict()          # full roster count per CRN
ENROLLED_PAIRS = set(zip(_enr.student, _enr.crn))        # (student, crn) already registered

_rooms = pd.read_csv(_io.BytesIO(_zip.ZipFile(ROOT / "last_final_data/other data/resis source tables.zip").read("rooms.csv")), dtype=str)
PHYS = dict(zip(_rooms.room, pd.to_numeric(_rooms.capacity, errors="coerce")))
BLD = {"Ray Irani Oxy Eng'g Complex": "IOEC", "Bechtel Engineering Building": "BECHTA",
       "Munib &Angela Masri Complex": "MAMC", "CCC Science Research Blg.(SRB)": "SRB",
       "Dar AlHandasah Shair&P Arch B.": "ARCH", "Raymond Ghosn Building": "RGB",
       "Annex": "ANNEX", "Van Dyck Hall": "VANDYK"}


def physical_size(loc):
    if not loc or loc.strip().upper() == "TBA":
        return None
    m = _re.match(r"^(.*?)\s+([A-Za-z]?\d+[A-Za-z-]*|ELH)$", loc.strip())
    if not m:
        return None
    code = BLD.get(m.group(1).strip())
    if not code:
        return None
    room = _re.sub(r"^M(?=\d)", "", m.group(2))
    v = PHYS.get(f"{code} {room}")
    return int(v) if v is not None and not pd.isna(v) else None


# ---- 1. requests ---------------------------------------------------------
req = read(CLEAN / "requests.csv")
req = req[~req.request_id.isin(BAD)].set_index("request_id", drop=False)
rtab = pd.read_csv(SB / "features/spring_request_table.csv", dtype=str, keep_default_na=False).set_index("request_id")
assert set(req.index) == set(rtab.index), "request cohort mismatch"

raw_requests = []
for rid, r in req.iterrows():
    raw = str(r.requested_crn_raw).strip()
    crns = re.findall(r"(?<!\d)\d{5}(?!\d)", raw)
    # Per the department's instruction, the 13 requests whose single requested
    # section could not be parsed (multiple CRNs listed, e.g. "21298 or 21299",
    # or free text) are treated as any-section: any feasible section is acceptable.
    any_section = not str(r.requested_crn).strip()
    raw_requests.append({
        "request_id": rid, "student": str(r.student), "term_code": TERM,
        "course": r.course, "is_lab": str(r.is_lab).lower() == "true",
        "requested_crn": str(r.requested_crn) if r.requested_crn else "",
        "requested_crns": crns, "any_section": any_section,
        "class_level": class_label(rtab.loc[rid, "class_level"]),
        "year": YEAR.get(int(float(rtab.loc[rid, "class_level"])), rtab.loc[rid, "class_level"]),
        # already holding their requested section (registered but still filed a request)
        "already_registered_crn": (str(r.requested_crn) if r.requested_crn
                                   and (str(r.student), str(r.requested_crn)) in ENROLLED_PAIRS else None),
        "submitted_at": r.completion_time or None,
        "course_group": r.course,
        "semester_type": "spring",
        "technical_elective": None,
        "graduating_this_term": None,
    })
request_ids = set(req.index)

# ---- 2. sections / rooms / resources ------------------------------------
sec = read(CLEAN / "sections.csv")
sec = sec[sec.term_code.eq(TERM)].drop_duplicates("crn").set_index("crn", drop=False)
resources, seat_ev, room_keys_by_crn = {}, {}, {}
for crn, s in sec.iterrows():
    cap = num(s.capacity)
    if cap is None or cap <= 0:
        continue
    occ = int(OCCUPIED.get(crn, 0))                       # current RESIS enrollment
    phys = physical_size(s.room) or cap                   # physical room ceiling
    phys = max(phys, occ, cap)                            # never below what's already seated
    seats_left = max(0, cap - occ)                        # published seats still open
    room_left = max(0, phys - occ)                        # physical headroom for expansion
    skey = "section:" + crn
    resources[skey] = Resource(remaining=seats_left, capacity=cap, occupied=occ,
                               balance_group=str(s.course))
    rkey = "room:" + crn                                  # physical room (pre-assigned by registrar)
    resources[rkey] = Resource(remaining=room_left)
    room_keys_by_crn[crn] = [rkey]
    seat_ev[crn] = (skey, [rkey], SeatEvidence(capacity=cap, enrollment=occ,
                                               rooms=(RoomEvidence(rkey, room_left),)))

# ---- 3. options frame (real request/option pairs, base sections only) ----
opt = read(CLEAN / "options.csv")
opt = opt[opt.request_id.isin(request_ids) & opt.is_new_section_option.ne("True")]
options = []
for o in opt.itertuples():
    crn = str(o.candidate_crn)
    if crn not in seat_ev:
        continue
    skey, rkeys, ev = seat_ev[crn]
    options.append({"request_id": str(o.request_id), "term_code": TERM, "crn": crn,
                    "section_resource": skey, "room_resources": rkeys, "seat_evidence": ev})

# ---- 4. real feasibility check ------------------------------------------
checker = create_checker(str(CLEAN))
checks = check_options(checker, TERM, [(o["request_id"], o["crn"]) for o in options])
for o, c in zip(options, checks):
    r5 = next(x for x in c["rules"] if x["rule"] == "R5")
    o["hard_failure"] = c["hard_failure"]
    # R5 is advisory (warn): only a CONFIRMED violation is a blocking clash.
    # An unconfirmed WARN (violated=False, e.g. TBA/online timing) is advisory
    # and must not sideline the student from placement; it stays visible in the
    # feasibility rules so staff/student can resolve timing.
    o["clash"] = bool(r5["violated"])
    o["advisory_clash"] = r5["status"] == "WARN" and not r5["violated"]
    o["feasibility_rules"] = c["rules"]

# ---- 5. tree predictions + standing/catalogue guard ---------------------
# The 10-input tree predictions + standing guard already live in
# spring_predictions_guarded.csv (produced by predict_spring.py + standing_guard.py);
# the allocator consumes them directly.
guard_pred = pd.read_csv(SB / "features/spring_predictions_guarded.csv").set_index("Request ID")
rejected_by_guard = set(guard_pred.index[guard_pred["Model recommendation"].str.startswith("rejected (catalogue")])

pred_map = {}
for rid in request_ids:
    p = guard_pred.loc[rid, "Model recommendation"]
    pred_map[rid] = "rejected" if rid in rejected_by_guard else p

for r in raw_requests:
    r["prediction"] = pred_map[r["request_id"]]

# ---- 6. joint allocator --------------------------------------------------
result = propose(TERM, raw_requests, options, resources,
                 resource_term_code=TERM, use_tree_decisions=True)

# physical headroom per section: can THIS section expand into its own room?
crn_room_left = {crn: sum(rm.remaining or 0 for rm in ev.rooms) for crn, (_, _, ev) in seat_ev.items()}

# ---- 7. assemble per-request placements ---------------------------------
proposals = {o["request_id"]: o for o in result["proposals"]}
in_tt = result.get("requested_section_in_timetable", {})
review = result.get("staff_review", {})
rows = []
for r in raw_requests:
    rid = r["request_id"]
    o = proposals.get(rid)
    placed = o["crn"] if o else ""
    reqc = r["requested_crn"]
    if r.get("already_registered_crn"):
        status, placed = "already registered in requested section", r["already_registered_crn"]
    elif not placed:
        if rid in rejected_by_guard:
            status = "rejected (catalogue)"
        elif r["prediction"] == "new section":
            status = "new section (staff review)"
        elif crn_room_left.get(reqc, 0) > 0:
            status = "full - capacity increase (room has space)"
        else:
            status = "full - no room to expand (staff review)"
    elif r["any_section"]:
        status = "placed (any section)"
    elif placed == reqc:
        status = "placed in requested section"
    else:
        status = "placed in another section"
    rows.append({"Request ID": rid, "Course": r["course"], "Student year": r["year"],
                 "Requested CRN": reqc, "Tree prediction": r["prediction"],
                 "Allocated CRN": placed, "Outcome": status,
                 "Staff review note": review.get(rid, "")})

out = pd.DataFrame(rows)
out.to_csv(SB / "features/spring_allocation.csv", index=False)
diag = result.get("primary_optimizer_diagnostics", {})
print("ALLOCATOR optimal:", diag.get("optimal"), "| status:", diag.get("status"),
      "| fallback_used:", result.get("fallback_used"),
      "| placements:", diag.get("placements"), "| upper_bound:", diag.get("placement_upper_bound"),
      "| elapsed:", diag.get("elapsed_seconds"), "s")
print("placed:", sum(bool(p) for p in proposals.values() if p), "of", len(raw_requests))
print()
print("OUTCOME DISTRIBUTION")
print(out["Outcome"].value_counts().to_string())
print()
print("catalogue rejections carried through:", sorted(rejected_by_guard))
print("wrote", SB / "features/spring_allocation.csv")

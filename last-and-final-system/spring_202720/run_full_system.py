"""A-to-Z Spring 202720 run: the full system, reproducibly, end to end.

  10-input tree (routing) + standing guard (eligibility)
     + course-ceiling expansion (capacity)  -->  allocator (places students)

Sections start at REAL current enrollment. The expansion head sets each full
section's ceiling = published + min(physical room headroom, course ceiling), so
the allocator places students into expanded capacity up to what the room AND the
course's own history allow. Deterministic: same inputs -> identical outputs.

Outputs (written next to this script, under results/):
  spring_full_decisions.csv  -- one row per request: tree, guard, final outcome
  spring_capacity_plan.csv   -- sections to grow, by how many, vs course ceiling
"""
import sys, os, re, io, zipfile, hashlib, warnings
from pathlib import Path
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("CAPSIS_ROOT", HERE.parents[1]))
SB = Path(os.environ.get("CAPSIS_SPRING_BUILD", HERE / "build")); CLEAN = SB / "clean"
sys.path[:0] = [str(ROOT / "last-and-final-system"), str(ROOT / "last-and-final-system/pr53/web"),
                str(ROOT / "last-and-final-system/replay_model"), str(ROOT / "model")]
from feasibility_stage import create_checker, check_options
from joint_stage import propose
from candidate_evidence import SeatEvidence, RoomEvidence
from capsis_allocation import Resource
import standing_guard as SG

TERM = "202720"; BAD = {"202720-0071", "202720-0197", "202720-0252"}
num = lambda s: pd.to_numeric(s, errors="coerce"); rd = lambda p: pd.read_csv(p, dtype=str, keep_default_na=False)
YEAR = {1: "E1", 2: "E2", 3: "E3", 4: "E4", 5: "graduate", 6: "graduate"}
CL = {1: "E1", 2: "E2", 3: "E3", 4: "E4", 5: "graduate", 6: "graduate"}
clab = lambda v: CL.get(int(float(v))) if str(v).strip() not in ("", "nan") else None

# physical room sizes
_rooms = pd.read_csv(io.BytesIO(zipfile.ZipFile(ROOT / "last_final_data/other data/resis source tables.zip").read("rooms.csv")), dtype=str)
PHYS = dict(zip(_rooms.room, num(_rooms.capacity)))
BLD = {"Ray Irani Oxy Eng'g Complex": "IOEC", "Bechtel Engineering Building": "BECHTA", "Munib &Angela Masri Complex": "MAMC",
       "CCC Science Research Blg.(SRB)": "SRB", "Dar AlHandasah Shair&P Arch B.": "ARCH", "Raymond Ghosn Building": "RGB", "Annex": "ANNEX", "Van Dyck Hall": "VANDYK"}
def physical_size(loc):
    if not loc or str(loc).strip().upper() == "TBA": return None
    m = re.match(r"^(.*?)\s+([A-Za-z]?\d+[A-Za-z-]*|ELH)$", str(loc).strip())
    if not m: return None
    code = BLD.get(m.group(1).strip())
    if not code: return None
    v = PHYS.get(f"{code} {re.sub(r'^M(?=\\d)', '', m.group(2))}")
    return int(v) if v is not None and not pd.isna(v) else None

COURSE_CEILING = dict(zip(*[rd(HERE / "course_ceilings.csv")[c] for c in ("course", "ceiling")]))
COURSE_CEILING = {k: int(v) for k, v in COURSE_CEILING.items()}

# ---- data -----------------------------------------------------------------
req = rd(CLEAN / "requests.csv"); req = req[~req.request_id.isin(BAD)].set_index("request_id", drop=False)
rtab = rd(SB / "features/spring_request_table.csv").set_index("request_id")
enr = rd(CLEAN / "enrollments.csv"); OCC = enr.groupby("crn").size().to_dict(); PAIRS = set(zip(enr.student, enr.crn))
sec = rd(CLEAN / "sections.csv"); sec = sec[sec.term_code.eq(TERM)].drop_duplicates("crn").set_index("crn", drop=False); sec["pub"] = num(sec.capacity)
spring_dem = req.groupby("requested_crn").size().to_dict()

# ---- Step 1+2: tree predictions + standing guard --------------------------
guard = rd(SB / "features/spring_predictions_guarded.csv").set_index("Request ID")
rejected_guard = set(guard.index[guard["Model recommendation"].str.startswith("rejected (catalogue")])

# ---- Step 3: course-ceiling expansion per section -------------------------
def allowed_expansion(crn):
    s = sec.loc[crn]; pub = int(s.pub) if pd.notna(s.pub) else 0; o = int(OCC.get(crn, 0))
    phys = physical_size(s.room) or pub
    room_headroom = max(0, max(phys, o, pub) - max(pub, o))
    cc = COURSE_CEILING.get(s.course)
    demand = max(0, int(spring_dem.get(crn, 0)))
    cap_by_hist = room_headroom if cc is None else min(room_headroom, cc)
    return int(min(demand, cap_by_hist)), pub, o, phys, (cc if cc is not None else "n/a")

# ---- Step 4: allocator with expanded ceilings -----------------------------
resources, seat_ev, EXP = {}, {}, {}
for crn in sec.index:
    pub = int(sec.loc[crn, "pub"]) if pd.notna(sec.loc[crn, "pub"]) else 0
    if pub <= 0: continue
    add, _, o, phys, cc = allowed_expansion(crn); EXP[crn] = dict(add=add, pub=pub, occ=o, phys=phys, ceil=cc)
    ceil = max(pub + add, o)
    skey, rkey = "section:" + crn, "room:" + crn
    resources[skey] = Resource(remaining=max(0, ceil - o), capacity=ceil, occupied=o, balance_group=str(sec.loc[crn, "course"]))
    resources[rkey] = Resource(remaining=max(0, ceil - o))
    seat_ev[crn] = (skey, [rkey], SeatEvidence(capacity=ceil, enrollment=o, rooms=(RoomEvidence(rkey, max(0, ceil - o)),)))

raws = []
for rid, r in req.iterrows():
    crns = re.findall(r"(?<!\d)\d{5}(?!\d)", str(r.requested_crn_raw))
    raws.append(dict(request_id=rid, student=str(r.student), term_code=TERM, course=r.course, is_lab=str(r.is_lab).lower() == "true",
                     requested_crn=str(r.requested_crn) if r.requested_crn else "", requested_crns=crns, any_section=not str(r.requested_crn).strip(),
                     class_level=clab(rtab.loc[rid, "class_level"]),
                     already_registered_crn=(str(r.requested_crn) if r.requested_crn and (str(r.student), str(r.requested_crn)) in PAIRS else None),
                     submitted_at=r.completion_time or None, course_group=r.course, semester_type="spring", technical_elective=None, graduating_this_term=None,
                     prediction=("rejected" if rid in rejected_guard else guard.loc[rid, "Model recommendation"]),
                     year=YEAR.get(int(float(rtab.loc[rid, "class_level"])), rtab.loc[rid, "class_level"])))
opt = rd(CLEAN / "options.csv"); opt = opt[opt.request_id.isin(set(req.index)) & opt.is_new_section_option.ne("True")]
options = []
for o in opt.itertuples():
    crn = str(o.candidate_crn)
    if crn not in seat_ev: continue
    skey, rkeys, ev = seat_ev[crn]
    options.append(dict(request_id=str(o.request_id), term_code=TERM, crn=crn, section_resource=skey, room_resources=rkeys, seat_evidence=ev))
checker = create_checker(str(CLEAN))
checks = check_options(checker, TERM, [(o["request_id"], o["crn"]) for o in options])
for o, c in zip(options, checks):
    r5 = next(x for x in c["rules"] if x["rule"] == "R5"); o["hard_failure"] = c["hard_failure"]; o["clash"] = bool(r5["violated"]); o["feasibility_rules"] = c["rules"]
result = propose(TERM, raws, options, resources, resource_term_code=TERM, use_tree_decisions=True)
placed = {p["request_id"]: p["crn"] for p in result["proposals"] if p}

# ---- Step 5: per-request output + capacity plan ---------------------------
load = {}
for rid, crn in placed.items(): load[crn] = load.get(crn, 0) + 1
rows = []
for r in raws:
    rid = r["request_id"]; crn = placed.get(rid); reqc = r["requested_crn"]
    if r["already_registered_crn"]: outcome = "already registered"
    elif rid in rejected_guard: outcome = "rejected (catalogue)"
    elif not crn:
        outcome = ("new section (staff review)" if r["prediction"] == "new section"
                   else "needs decision: over-subscribed beyond course's expansion norm")
    else:
        beyond = (OCC.get(crn, 0) + load.get(crn, 0)) > EXP.get(crn, {}).get("pub", 1e9)
        base = "placed (any section)" if r["any_section"] else ("placed in requested section" if crn == reqc else "placed in another section")
        outcome = base + (" [via capacity increase]" if beyond else "")
    rows.append(dict(request_id=rid, course=r["course"], student_year=r["year"], requested_crn=reqc,
                     tree_recommendation=r["prediction"], allocated_crn=crn or "", outcome=outcome))
out = pd.DataFrame(rows)
(HERE / "results").mkdir(exist_ok=True)
out.to_csv(HERE / "results/spring_full_decisions.csv", index=False)

plan = [dict(course=sec.loc[c, "course"], crn=c, published=e["pub"], current_enrolled=e["occ"],
             seats_to_add=max(0, OCC.get(c, 0) + load.get(c, 0) - e["pub"]), course_ceiling=e["ceil"], physical_room=e["phys"])
        for c, e in EXP.items() if (OCC.get(c, 0) + load.get(c, 0)) > e["pub"]]
cap = pd.DataFrame(plan).sort_values(["course", "crn"]) if plan else pd.DataFrame()
cap.to_csv(HERE / "results/spring_capacity_plan.csv", index=False)

h = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()[:12]
print("=== Spring 202720 full-system run ===")
print("requests:", len(out))
print(out.outcome.value_counts().to_string())
print()
print("placed into expanded capacity (requests):", int(out.outcome.str.contains("via capacity increase").sum()))
print("sections to grow:", len(cap), "| total seats to add:", int(cap.seats_to_add.sum()) if len(cap) else 0)
print()
print("REPRODUCIBILITY HASHES:")
print("  decisions:", h(HERE / "results/spring_full_decisions.csv"))
print("  capacity :", h(HERE / "results/spring_capacity_plan.csv"))

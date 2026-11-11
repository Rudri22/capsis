"""Department decision policy on top of the learned scores (--policy).

The department's rules are preferences the decision leans towards; the learned model still
decides. Every option gets a value

    value = assign_bonus + w_score * score - lean * (rule penalties)

and a joint integer program picks at most one option per request (or none: reject) so that the
total value is highest within seats, shared rooms and the new-section budget.

Rule penalties (lean = 1; 0 ignores the rules, 2 follows them twice as strongly):
  tier   0 requested section (free seat, or added seats within the room and the per-section cap)
         1 another section of the same course
         2 requested course after moving one of the student's other courses to another section
         3 elective only: another course of the same focus area that fits and has seats
         4 a new section (also new_section_cost per course opened): avoided unless needed
  eligibility: a request that breaks a rule in ELIGIBILITY_RULES is placed only when the model is
         confident staff would grant it (score above about 0.5 for the requested section);
         otherwise it is rejected, with the reason
  schedule fit: extra idle hours in the student's day, and crowded sections

Student schedules are the final schedule minus the requested course, the convention the option
features already use; like free seats, this is a simulation input for past terms, never a feature.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

from .data import NEW
from .features import _catalogue, _norm_course

# Restrictions the decision leans against (penalised, not forbidden); remove a key to ignore it.
ELIGIBILITY_RULES = {
    "below_senior_standing": "the course requires senior standing",
    "prerequisite_same_term": "a prerequisite is requested in the same term, so not completed",
    "registration_prereq": "registration flagged a missing prerequisite",
    "registration_major": "registration flagged a major restriction",
    "registration_class": "registration flagged a class-level restriction",
}
TIER_PENALTY = {0: 0.0, 1: 0.2, 2: 0.4, 3: 0.6, 4: 0.8}
KIND = {0: "requested", 1: "alternative", 2: "schedule_change", 3: "other_course", 4: "new_section"}


@dataclass
class PolicyConfig:
    lean: float = 1.0  # how strongly the decision follows the department's rules
    assign_bonus: float = 3.0  # value of helping a student
    w_score: float = 1.0  # learned preference (how staff rank options and students)
    ineligible_penalty: float = 3.5  # with assign_bonus 3: placed only if the score clears ~0.5
    w_idle: float = 0.1  # per extra idle hour in the student's day (capped at 3 h)
    w_fill: float = 0.1  # crowded sections last (0 empty .. 1 full)
    seat_cost: float = 0.05  # per added seat
    new_section_cost: float = 0.5  # per course that gets a new section, on top of tier 4
    max_other_courses: int = 3  # elective suggestions per request


def ineligible(frame: pd.DataFrame, rules=ELIGIBILITY_RULES) -> pd.Series:
    """request_id -> reason, for requests that break an eligibility rule."""
    r = frame.drop_duplicates("request_id").set_index("request_id")
    err = r["error_type"].astype(str)
    checks = {
        "below_senior_standing": r["rule_below_standing"] == 1,
        "prerequisite_same_term": r["rule_requested_own_prerequisite"] == 1,
        "registration_prereq": err == "prereq",
        "registration_major": err == "major",
        "registration_class": err == "class",
    }
    reasons = pd.Series("", index=r.index)
    for key, hit in checks.items():
        if key in rules:
            reasons[hit & (reasons == "")] = rules[key]
    return reasons[reasons != ""]


# ---- schedules ---------------------------------------------------------------------------------
def _overlap(a, b) -> int:
    (da, sa, ea), (db, sb, eb) = a, b
    if not isinstance(da, str) or not isinstance(db, str):
        return 0
    return max(0, min(ea, eb) - max(sa, sb)) * len(set(da) & set(db))


def _idle(meets) -> float:
    """Idle minutes per week between a student's first and last class each day."""
    total = 0.0
    for day in "MTWRFSU":
        spans = sorted((s, e) for d, s, e in meets if isinstance(d, str) and day in d)
        if len(spans) > 1:
            total += max(e for _, e in spans) - spans[0][0] - sum(e - s for s, e in spans)
    return max(total, 0.0)


class TermSchedule:
    """Sections, meetings, seats and student schedules of one term."""

    def __init__(self, term: int, clean_dir, sections: pd.DataFrame, free: pd.Series):
        d = Path(clean_dir)
        sec = sections[sections["term_code"] == term].drop_duplicates("crn").copy()
        sec["crn"] = sec["crn"].astype(int)
        sec["c"] = sec["course"].map(_norm_course)
        self.sections = sec.set_index("crn")
        m = pd.read_csv(d / "meetings.csv")
        m = m[m["term_code"] == term]
        self.meets = {
            int(c): list(zip(g["days"], g["start_minute"], g["end_minute"], strict=True))
            for c, g in m.groupby("crn")
        }
        for (
            crn,
            s,
        ) in self.sections.iterrows():  # sections without meeting rows: use their own times
            if crn not in self.meets and isinstance(s["days"], str):
                self.meets[crn] = [(s["days"], s["start_minute"], s["end_minute"])]
        em = pd.read_csv(d / "enrollment_meetings.csv")
        em = em[em["term_code"] == term].assign(c=lambda x: x["course"].map(_norm_course))
        self.student = {s: g for s, g in em.groupby("student")}
        self.free = free
        self.requested = {}  # student -> courses requested this term (set_requests)

    def set_requests(self, frame: pd.DataFrame) -> None:
        r = frame.drop_duplicates("request_id")
        self.requested = r.groupby("student")["course"].apply(lambda c: set(c.map(_norm_course)))
        self.requested = self.requested.to_dict()

    def schedule(self, student, drop_course=None):
        """The student's courses before any request is decided: final schedule minus every course
        they requested this term (each request's outcome is decided jointly, not assumed)."""
        g = self.student.get(student)
        if g is None:
            return None
        drop = set(self.requested.get(student, set()))
        if drop_course is not None:
            drop.add(_norm_course(drop_course))
        return g[~g["c"].isin(drop)]

    def clash(self, crn, sched) -> int:
        mine = self.meets.get(int(crn), [])
        return sum(
            _overlap(a, (o.days, o.start_minute, o.end_minute))
            for a in mine
            for o in sched.itertuples()
        )

    def idle_added(self, crn, sched) -> float:
        base = list(zip(sched["days"], sched["start_minute"], sched["end_minute"], strict=True))
        return (_idle(base + self.meets.get(int(crn), [])) - _idle(base)) / 60

    def seats(self, crn) -> float:
        return float(self.free.get(int(crn), 0.0)) if self.free is not None else 0.0

    def fill(self, crn) -> float:
        cap = self.sections["capacity"].get(int(crn), np.nan)
        if not cap or np.isnan(cap):
            return 1.0
        return float(np.clip(1 - self.seats(crn) / cap, 0, 1))


# ---- extra options -------------------------------------------------------------------------------
def schedule_change_options(req, targets, ts: TermSchedule) -> list[dict]:
    """Rule 5: a section of the requested course that clashes with exactly one of the student's
    courses, which has another section with a free seat that clashes with nothing."""
    sched = ts.schedule(req.student, req.course)
    if sched is None:
        return []
    out = []
    for t in targets:
        clashing = {
            o.crn: o.c
            for o in sched.itertuples()
            if any(_overlap(a, (o.days, o.start_minute, o.end_minute)) for a in ts.meets.get(t, []))
        }
        if len(clashing) != 1:
            continue
        ((old, course),) = clashing.items()
        rest = sched[sched["c"] != course]
        for new in ts.sections.index[ts.sections["c"] == course]:
            if new == old or ts.seats(new) < 1 or ts.clash(new, rest):
                continue
            if any(_overlap(a, b) for a in ts.meets.get(new, []) for b in ts.meets.get(t, [])):
                continue
            out.append(
                {"crn": t, "move_course": course, "move_from": int(old), "move_to": int(new)}
            )
            break
    return out


def other_course_options(req, ts: TermSchedule, requested, cfg: PolicyConfig) -> list[dict]:
    """Rule 4: for an elective, sections of other courses in the same focus area of the student's
    major that the student is eligible for, has not taken, fits the schedule and have a free seat."""
    courses, programs = _catalogue()
    major, course = str(req.major).upper().strip(), _norm_course(req.course)
    focus = programs[(programs["major"] == major) & (programs["role"] == "focus_area")]
    areas = set(focus.loc[focus["course"] == course, "area"])
    if not areas:
        return []
    sched = ts.schedule(req.student, req.course)
    if sched is None:
        return []
    taken = set(sched["c"]) | requested
    level = req.class_level
    cands = []
    for c in set(focus.loc[focus["area"].isin(areas), "course"]) - {course} - taken:
        rule = courses.loc[c] if c in courses.index else None
        if rule is not None and rule["standing"] and not (level >= 4):
            continue
        if (
            rule is not None
            and set(re.findall(r"[A-Z]{4} \d{3}[A-Z]?", rule["prerequisites"])) & requested
        ):
            continue  # a prerequisite is requested this term, so not completed
        for crn in ts.sections.index[ts.sections["c"] == c]:
            if ts.seats(crn) >= 1 and not ts.clash(crn, sched):
                cands.append(
                    {
                        "crn": int(crn),
                        "course": c,
                        "idle": ts.idle_added(crn, sched),
                        "fill": ts.fill(crn),
                    }
                )
    cands.sort(key=lambda x: (x["idle"], x["fill"]))
    return cands[: cfg.max_other_courses]


def build_policy_rows(frame: pd.DataFrame, ts: TermSchedule, cfg: PolicyConfig) -> pd.DataFrame:
    """All options of one term with their tier and value (higher is better)."""
    rows = []
    reqs = frame.drop_duplicates("request_id").set_index("request_id")
    requested_by = (
        reqs.reset_index()
        .groupby("student")["course"]
        .apply(lambda s: set(s.map(_norm_course)))
        .to_dict()
    )
    bad = ineligible(frame)
    ts.set_requests(frame)
    for rid, opts in frame.groupby("request_id", sort=False):
        req = reqs.loc[rid]
        low = float(opts["score"].min())  # the model never saw other courses
        sched = ts.schedule(req.student, req.course)
        clashing = {}  # clashing section -> its model score
        for o in opts.itertuples():
            base = {
                "request_id": rid,
                "student": req.student,
                "course": req.course,
                "score": o.score,
                "move_from": None,
                "move_to": None,
                "move_course": None,
            }
            if o.option_id == NEW:
                rows.append(
                    base | {"option_id": NEW, "crn": np.nan, "tier": 4, "idle": 0.0, "fill": 0.0}
                )
                continue
            crn = int(o.option_id)
            if sched is not None:
                clash = ts.clash(crn, sched)
            else:  # no schedule on record: fall back to the option's own clash feature
                clash = pd.to_numeric(o.clash_minutes, errors="coerce")
            if clash and clash > 0:
                clashing[crn] = o.score
                continue
            idle = ts.idle_added(crn, sched) if sched is not None else 0.0
            tier = 0 if o.is_requested_section == 1 else 1
            rows.append(
                base
                | {
                    "option_id": str(crn),
                    "crn": crn,
                    "tier": tier,
                    "idle": idle,
                    "fill": ts.fill(crn),
                }
            )
        for ch in schedule_change_options(req, list(clashing), ts):
            rows.append(
                {
                    "request_id": rid,
                    "student": req.student,
                    "course": req.course,
                    "score": clashing[ch["crn"]],
                    "option_id": str(ch["crn"]),
                    "crn": ch["crn"],
                    "tier": 2,
                    "idle": 0.0,
                    "fill": ts.fill(ch["crn"]),
                    "move_from": ch["move_from"],
                    "move_to": ch["move_to"],
                    "move_course": ch["move_course"],
                }
            )
        if req.rule_focus_area == 1 and req.rule_required_for_major != 1:
            for oc in other_course_options(req, ts, requested_by.get(req.student, set()), cfg):
                rows.append(
                    {
                        "request_id": rid,
                        "student": req.student,
                        "course": oc["course"],
                        "score": low,
                        "option_id": str(oc["crn"]),
                        "crn": oc["crn"],
                        "tier": 3,
                        "idle": oc["idle"],
                        "fill": oc["fill"],
                        "move_from": None,
                        "move_to": None,
                        "move_course": None,
                    }
                )
    p = pd.DataFrame(rows)
    if p.empty:
        return p
    # the eligibility penalty applies to the requested course only; other electives were checked
    p["ineligible"] = p["request_id"].isin(bad.index) & (p["tier"] != 3)
    p["value"] = option_value(p, cfg)
    # each row is clash-free on its own; combinations are kept apart in solve_policy and checked
    # independently by schedule_violations, which supplies V_time for policy runs
    p["clash_minutes"] = np.nan
    return p


def option_value(p: pd.DataFrame, cfg: PolicyConfig) -> pd.Series:
    """Learned score plus the value of helping, minus the department's rule penalties (x lean)."""
    penalty = (
        p["tier"].map(TIER_PENALTY)
        + cfg.ineligible_penalty * p["ineligible"]
        + cfg.w_idle * p["idle"].clip(0, 3)
        + cfg.w_fill * p["fill"]
    )
    return cfg.assign_bonus + cfg.w_score * p["score"] - cfg.lean * penalty


# ---- one student's combined week --------------------------------------------------------------
def _row_meets(r, ts: TermSchedule, with_move: bool = True) -> list:
    """Meetings an option adds to the student's week: its section and, for a schedule change, the
    section the other course moves to. New sections have no time yet, so add none."""
    out = list(ts.meets.get(int(r["crn"]), [])) if pd.notna(r["crn"]) else []
    if with_move and pd.notna(r["move_to"]):
        out += ts.meets.get(int(r["move_to"]), [])
    return out


def compatible(a, b, ts: TermSchedule) -> bool:
    """Whether two options of one student, from different requests, can both be chosen."""
    if _norm_course(a["course"]) == _norm_course(b["course"]):
        return False  # the same course twice
    same_move = pd.notna(a["move_to"]) and a["move_to"] == b["move_to"]
    if pd.notna(a["move_course"]) and a["move_course"] == b["move_course"] and not same_move:
        return False  # the same course moved to two different sections
    ma, mb = _row_meets(a, ts), _row_meets(b, ts, with_move=not same_move)
    return not any(_overlap(x, y) for x in ma for y in mb)


def incompatible_pairs(f: pd.DataFrame, ts: TermSchedule) -> list[tuple[int, int]]:
    """Row pairs (same student, different requests) whose combined schedule clashes or
    contradicts itself; the solver may choose at most one of each pair."""
    pairs = []
    for _, g in f.groupby("student"):
        if g["request_id"].nunique() < 2:
            continue
        idx = list(g.index)
        for i, a in enumerate(idx):
            for b in idx[i + 1 :]:
                ra, rb = f.loc[a], f.loc[b]
                if ra["request_id"] != rb["request_id"] and not compatible(ra, rb, ts):
                    pairs.append((a, b))
    return pairs


def schedule_violations(sol: pd.DataFrame, ts: TermSchedule) -> pd.Series:
    """Independent check of every student's final week (their schedule before the requests, moves
    applied, chosen sections added): request_id -> 1 if its chosen option clashes with anything
    else in that week or contradicts another chosen move."""
    out = pd.Series(0, index=pd.Index(sol["request_id"].unique()))
    ch = sol[sol["chosen"] == 1]
    for student, g in ch.groupby("student"):
        bad, moved = set(), {}
        for r in g.itertuples():
            if pd.notna(r.move_course):
                prev = moved.get(r.move_course)
                if prev is not None and prev[1] != r.move_to:
                    bad |= {r.request_id, prev[0]}
                moved[r.move_course] = (r.request_id, r.move_to)
        week = []  # (owning request or None, crn, meeting)
        base = ts.schedule(student)
        if base is not None:
            for o in base.itertuples():
                if o.c not in moved:
                    week.append((None, o.crn, (o.days, o.start_minute, o.end_minute)))
        for owner, to in moved.values():
            week += [(owner, int(to), m) for m in ts.meets.get(int(to), [])]
        for r in g.itertuples():
            if pd.notna(r.crn):
                week += [(r.request_id, int(r.crn), m) for m in ts.meets.get(int(r.crn), [])]
        for i, (oa, ca, ma) in enumerate(week):
            for ob, cb, mb in week[i + 1 :]:
                if ca != cb and (oa or ob) and _overlap(ma, mb):
                    bad |= {x for x in (oa, ob) if x}
        out[list(bad)] = 1
    return out


# ---- joint decision ------------------------------------------------------------------------------
def solve_policy(
    rows: pd.DataFrame,
    ts: TermSchedule,
    max_added_seats: int,
    cfg: PolicyConfig,
    rooms: dict | None = None,
    max_new_sections: int | None = None,
) -> pd.DataFrame:
    """Pick at most one row per request: maximise total value minus added-seat and new-section costs,
    within free seats (plus added seats for the requested course's own sections), shared rooms and
    the new-section budget. Returns rows with `chosen`; .attrs['added'] and .attrs['new']."""
    f = rows.reset_index(drop=True).copy()
    if f.empty:
        f["chosen"] = []
        f.attrs.update(added={}, new=[])
        return f
    own = set(f.loc[f["tier"].isin([0, 1, 2]), "crn"].dropna().astype(int))
    used = pd.concat([f["crn"], f["move_to"]]).dropna().astype(int)
    crns = sorted(set(used))
    courses = sorted(f.loc[f["option_id"] == NEW, "course"].unique())
    reqs = list(dict.fromkeys(f["request_id"]))
    groups = [(g, s) for g, s in (rooms or {}).items() if set(g) & set(crns)]
    pairs = incompatible_pairs(f, ts)
    nx, nd, ny = len(f), len(crns), len(courses)
    c = np.concatenate(
        [
            -f["value"].to_numpy(),
            np.full(nd, cfg.lean * cfg.seat_cost),
            np.full(ny, cfg.lean * cfg.new_section_cost),
        ]
    )
    ub = np.concatenate(
        [np.ones(nx), [max_added_seats if k in own else 0 for k in crns], np.ones(ny)]
    )
    budget = int(max_new_sections is not None and ny > 0)
    nrows = len(reqs) + nd + ny + len(groups) + budget + len(pairs)
    A = lil_matrix((nrows, nx + nd + ny))
    lo, hi = [], []
    r_index = {r: i for i, r in enumerate(reqs)}
    for j, rid in enumerate(f["request_id"]):
        A[r_index[rid], j] = 1
    lo += [0] * len(reqs)
    hi += [1] * len(reqs)
    base = len(reqs)
    pos = {k: base + i for i, k in enumerate(crns)}
    for col in ("crn", "move_to"):
        for j, k in enumerate(f[col]):
            if pd.notna(k):
                A[pos[int(k)], j] += 1
    for i, k in enumerate(crns):
        A[base + i, nx + i] = -1
        lo.append(-np.inf)
        hi.append(ts.seats(k))
    base += nd
    cap_new = ts.sections.groupby("course")["capacity"].median().to_dict()
    for i, course in enumerate(courses):
        for j in np.where((f["option_id"] == NEW).to_numpy() & (f["course"] == course).to_numpy())[
            0
        ]:
            A[base + i, j] = 1
        cap = cap_new.get(course, np.nan)
        A[base + i, nx + nd + i] = -(cap if pd.notna(cap) and cap > 0 else 20)
        lo.append(-np.inf)
        hi.append(0.0)
    base += ny
    for i, (group, seats) in enumerate(groups):
        for col in ("crn", "move_to"):
            for j in np.where(f[col].isin(group).to_numpy())[0]:
                A[base + i, j] += 1
        lo.append(-np.inf)
        hi.append(float(seats))
    base += len(groups)
    if budget:
        for i in range(ny):
            A[base, nx + nd + i] = 1
        lo.append(-np.inf)
        hi.append(float(max_new_sections))
    base += budget
    # one student's chosen options must fit together in one week
    for k, (a, b) in enumerate(pairs):
        A[base + k, a] = 1
        A[base + k, b] = 1
        lo.append(-np.inf)
        hi.append(1.0)
    res = milp(
        c,
        integrality=np.ones(len(c)),
        bounds=Bounds(np.zeros(len(c)), ub),
        constraints=LinearConstraint(A.tocsr(), np.array(lo, float), np.array(hi, float)),
        options={"time_limit": 60},
    )
    if res.x is None:
        raise RuntimeError(f"policy optimizer failed: {res.message}")
    x = np.round(res.x).astype(int)
    f["chosen"] = x[:nx]
    f.attrs["added"] = {k: int(v) for k, v in zip(crns, x[nx : nx + nd], strict=True) if v}
    f.attrs["new"] = [k for k, v in zip(courses, x[nx + nd :], strict=True) if v]
    return f


def actions(frame: pd.DataFrame, sol: pd.DataFrame, ts: TermSchedule) -> pd.DataFrame:
    """One line per request telling staff what to do and why."""
    bad = ineligible(frame)
    chosen = sol[sol["chosen"] == 1].set_index("request_id") if len(sol) else sol
    sec = ts.sections["section"]

    def name(crn):
        s = sec.get(int(crn))
        return f"{ts.sections['course'].get(int(crn))}-{int(s) if pd.notna(s) else '?'} (CRN {int(crn)})"

    out = []
    for rid, req in frame.drop_duplicates("request_id").set_index("request_id").iterrows():
        if rid not in chosen.index and rid in bad.index:
            out.append((rid, "reject_ineligible", f"Reject: {bad[rid]}"))
            continue
        if rid not in chosen.index:
            out.append(
                (
                    rid,
                    "reject_no_fit",
                    "Reject: no seat, schedule change or elective fits "
                    "within the room limits and new-section budget",
                )
            )
            continue
        r = chosen.loc[rid]
        kind = KIND[int(r["tier"])]
        if kind == "new_section":
            text = f"Open a new section of {req['course']} and place the student there"
        elif kind == "schedule_change":
            text = (
                f"Move the student's {r['move_course']} from {name(r['move_from'])} to "
                f"{name(r['move_to'])}, then place them in {name(r['crn'])}"
            )
        elif kind == "other_course":
            text = (
                f"Suggest {name(r['crn'])} instead of {req['course']}: same focus area, fits the "
                "schedule, has seats"
            )
        else:
            added = sol.attrs["added"].get(int(r["crn"]), 0)
            where = "the requested section" if kind == "requested" else "another section"
            text = f"Place in {name(r['crn'])} ({where})" + (
                f"; this section gets {added} added seat(s) in total" if added else ": free seat"
            )
        if rid in bad.index and kind != "other_course":
            text += f" (needs an override: {bad[rid]})"
            kind += "_override"
        out.append((rid, kind, text))
    return pd.DataFrame(out, columns=["request_id", "action", "instruction"])

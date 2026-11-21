"""Understand the development data: who asks, what staff decide, and what goes with each decision.

Development terms only (202520 Spring 2024-25, 202610 Fall 2025-26). The locked test term 202620
is never read here, and 202710 is still provisional. Aggregates only; no student rows are written.

    python data_report.py            # writes outputs/data_report/data_report.html
    python data_report.py --stats    # prints the numbers behind the report
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from capsis_model.data import load
from capsis_model.department import department_features, load_department
from capsis_model.evaluate import make_frame
from capsis_model.schedules import (
    load_schedule_meetings,
    load_schedules,
    load_section_meetings,
    request_time_clashes,
    schedule_features,
)

TERMS = {202520: "Spring 2024-25", 202610: "Fall 2025-26"}
CLASSES = {"placed_requested": "Requested section", "placed_alternative": "Another section",
           "placed_new_section": "New section", "rejected": "Rejected"}
OUT = Path("outputs/data_report")


def tables():
    t = load("data/clean")
    dec = t.decisions[t.decisions["term_code"].isin(TERMS)].copy()
    req = t.requests[t.requests["term_code"].isin(TERMS)].copy()
    sched = load_schedules("data/request_time")
    dev = t.options[t.options["term_code"].isin(TERMS)]  # never the locked test term
    clash = request_time_clashes(dev, t.requests, sched,
                                 load_schedule_meetings("data/request_time"),
                                 load_section_meetings("data/clean"))
    # clashes with the request-time schedule; options = the sections listed at form close
    f = make_frame(t, clash_minutes=clash, drop_opened=True)
    f = f[f["term_code"].isin(TERMS)]
    f = schedule_features(f, sched)
    f = department_features(f, load_department("data/clean", "data/resis"), t.requests, t.decisions)
    return t, dec, req, f


def request_table(dec, req, f) -> pd.DataFrame:
    """One row per usable training request: the form, the requested section and the decision."""
    asked = f[f["is_requested_section"] == 1].drop_duplicates("request_id").set_index("request_id")
    r = f.drop_duplicates("request_id").set_index("request_id")[
        ["term_code", "student", "course", "outcome", "major", "class_level", "error_type",
         "has_petition", "has_student_note", "note_time_conflict", "note_graduating",
         "note_focus_area", "note_required_course", "is_lab", "course_level",
         "hours_since_form_open", "submit_rank", "requests_this_term", "n_submissions",
         "sections_of_course", "n_existing_options", "course_total_requests_per_seat",
         "student_registered_sections", "student_overrides_before"]].copy()
    for c in ["capacity", "free_seats_at_open", "room_seats_left_at_open", "clash_minutes",
              "earlier_requests_for_section", "section_requests_per_seat",
              "n_clash_free_alternatives", "start_minute", "instructor"]:
        r[f"asked_{c}"] = asked[c].reindex(r.index)
    r["asked_listed"] = r.index.isin(asked.index)
    d = dec.set_index("request_id")
    r["label_source"] = d["label_source"].reindex(r.index)
    r["section_from"] = d["section_from"].reindex(r.index)
    r["schedule_disagrees"] = d["schedule_disagrees"].reindex(r.index).fillna(False).astype(bool)
    r["decision"] = r["outcome"].map(CLASSES)
    r["term"] = r["term_code"].map(TERMS)
    return r


def mix(r: pd.DataFrame, by: str, order=None) -> pd.DataFrame:
    """Decision shares (%) for each value of `by`, with the number of requests."""
    m = pd.crosstab(r[by], r["decision"], normalize="index") * 100
    m = m.reindex(columns=[c for c in CLASSES.values() if c in m.columns])
    m["requests"] = r[by].value_counts()
    return m.reindex(order) if order is not None else m


def seats_bin(v):
    if pd.isna(v):
        return "unknown"
    return "full (0 or less)" if v <= 0 else "1-3 free" if v <= 3 else "4-10 free" if v <= 10 else "over 10 free"


SEAT_ORDER = ["full (0 or less)", "1-3 free", "4-10 free", "over 10 free", "unknown"]


def stats(t, dec, req, f, r) -> dict:
    s = {}
    s["raw"] = pd.crosstab(dec["outcome"], dec["term_code"])
    s["sizes"] = pd.DataFrame({
        "form requests": req.groupby("term_code").size(),
        "usable for training": r.groupby("term_code").size(),
        "students": r.groupby("term_code")["student"].nunique(),
        "courses": r.groupby("term_code")["course"].nunique(),
        "options per request": f.groupby("term_code").size() / r.groupby("term_code").size(),
    }).rename(index=TERMS).rename_axis(None)
    s["by_term"] = mix(r, "term")
    s["error"] = mix(r, "error_type")
    year = r["class_level"].map(lambda v: f"Year {int(v)}" if pd.notna(v) else "unknown")
    s["class"] = mix(r.assign(year=year), "year")
    s["major"] = mix(r, "major")
    s["petition"] = mix(r, "has_petition")
    s["graduating"] = mix(r, "note_graduating")
    s["conflict_note"] = mix(r, "note_time_conflict")
    s["lab"] = mix(r, "is_lab")
    r = r.assign(seats=r["asked_free_seats_at_open"].map(seats_bin))
    s["seats"] = mix(r, "seats", SEAT_ORDER)
    s["seats_term"] = {TERMS[k]: mix(g, "seats", SEAT_ORDER) for k, g in r.groupby("term_code")}
    clash = np.where(r["asked_clash_minutes"].isna(), "unknown",
                     np.where(r["asked_clash_minutes"] > 0, "clashes", "clash-free"))
    s["clash"] = mix(r.assign(clash=clash), "clash", ["clash-free", "clashes", "unknown"])
    alts = r["n_clash_free_alternatives"] if "n_clash_free_alternatives" in r else r["asked_n_clash_free_alternatives"]
    altb = np.where(alts.isna(), "unknown", np.where(alts == 0, "none", np.where(alts == 1, "1", "2 or more")))
    s["alternatives"] = mix(r.assign(alts=altb), "alts", ["none", "1", "2 or more", "unknown"])
    q = pd.qcut(r["submit_rank"], 4, labels=["first quarter", "second", "third", "last quarter"])
    s["timing"] = mix(r.assign(q=q), "q", ["first quarter", "second", "third", "last quarter"])
    dem = pd.qcut(r["course_total_requests_per_seat"].rank(method="first"), 4,
                  labels=["lowest quarter", "second", "third", "highest quarter"])
    s["demand"] = mix(r.assign(dem=dem), "dem", ["lowest quarter", "second", "third", "highest quarter"])
    top = r["course"].value_counts().head(15).index
    s["courses"] = mix(r[r["course"].isin(top)], "course").sort_values("requests", ascending=False)
    s["label_quality"] = pd.crosstab([r["term"]], [r["label_source"]])
    s["assumed"] = r.groupby("term")["section_from"].apply(lambda x: int((x == "assumed_requested").sum()))
    s["disagree"] = r.groupby("term")["schedule_disagrees"].sum()

    # alternatives: the section staff chose vs the other existing sections of the same request
    alt_ids = r.index[r["outcome"] == "placed_alternative"]
    a = f[f["request_id"].isin(alt_ids) & (f["is_new_section_option"].astype(float) == 0)
          & (f["is_requested_section"] == 0)].copy()
    a["chosen"] = a["label"].eq(1).map({True: "chosen section", False: "other sections"})
    asked = f[f["request_id"].isin(alt_ids) & (f["is_requested_section"] == 1)]
    s["alt_compare"] = pd.DataFrame({
        "clash-free %": pd.concat([a.groupby("chosen")["opt_clash_free"].mean() * 100,
                                   pd.Series({"requested section": asked["opt_clash_free"].mean() * 100})]),
        "median free seats": pd.concat([a.groupby("chosen")["free_seats_at_open"].median(),
                                        pd.Series({"requested section": asked["free_seats_at_open"].median()})]),
        "median earlier requests per seat": pd.concat([a.groupby("chosen")["section_requests_per_seat"].median(),
                                                       pd.Series({"requested section": asked["section_requests_per_seat"].median()})]),
    })
    gap = (a[a["label"] == 1].set_index("request_id")["start_minute"]
           - asked.set_index("request_id")["start_minute"]).dropna()
    s["alt_same_time"] = float((gap == 0).mean() * 100)
    s["alt_time_gap_median_h"] = float(gap.abs().median() / 60)

    # new sections: per course and term
    new = r[r["outcome"] == "placed_new_section"]
    s["new_courses"] = new.groupby(["term", "course"]).size().sort_values(ascending=False).head(12)
    s["new_n_courses"] = new.groupby("term")["course"].nunique()
    s["new_share_by_course_demand"] = s["demand"]["New section"]

    # missing values per input, % of existing-section option rows
    cols = ["major", "class_level", "error_type", "hours_since_form_open", "capacity", "room_capacity",
            "start_minute", "instructor", "clash_minutes", "free_seats_at_open",
            "student_registered_sections", "cap_overrides_before", "course_extra_seats_prev_term"]
    ex = f[f["is_new_section_option"].astype(float) == 0]
    miss = ex.groupby("term_code")[cols].agg(lambda x: (x.isna() | x.astype(str).isin(["NA", "nan"])).mean() * 100).T
    s["missing"] = miss.rename(columns=TERMS).round(1)

    ct = course_terms(r)
    has_new = r.set_index(["term", "course"]).index.isin(ct.index[ct["new"] > 0])
    s["without_new"] = mix(r[~has_new], "term")
    s["per_seat_new"] = float(ct.loc[ct["new"] > 0, "per_seat"].median())
    s["per_seat_other"] = float(ct.loc[ct["new"] == 0, "per_seat"].median())
    s["year1_230_290"] = int(r[(r["class_level"] == 1) & r["course"].isin(["EECE 230", "EECE 290"])].shape[0])
    s["n_alt"] = int(len(alt_ids))
    s["n_rejected"] = int((r["outcome"] == "rejected").sum())
    s["not_placed_capacity"] = int(((dec["term_code"] == 202610) & (dec["outcome"] == "not_placed")
                                    & (dec["error_type"] == "capacity")).sum())
    small = []
    for name, col in [("petition attached", "has_petition"), ("note: graduating", "note_graduating"),
                      ("note: time conflict", "note_time_conflict"), ("note: required course", "note_required_course"),
                      ("lab course", "is_lab")]:
        m = mix(r, col)
        if 1.0 in m.index:
            small.append(m.loc[1.0].rename(name))
    small.append(mix(r.assign(all="all requests"), "all").iloc[0].rename("all requests"))
    s["small"] = pd.DataFrame(small)
    return s


def course_terms(r: pd.DataFrame) -> pd.DataFrame:
    g = r.groupby(["term", "course"])
    return pd.DataFrame({
        "requests": g.size(),
        "new": g.apply(lambda x: int((x["outcome"] == "placed_new_section").sum())),
        "per_seat": g["course_total_requests_per_seat"].first(),
    })


# ---- report ----------------------------------------------------------------------------------
LIGHT = {"Requested section": "#2a78d6", "Another section": "#eb6834", "New section": "#1baf7a",
         "Rejected": "#eda100"}
DARK = {"#2a78d6": "#3987e5", "#eb6834": "#d95926", "#1baf7a": "#199e70", "#eda100": "#c98500"}


def stacked(m: pd.DataFrame, title: str, label: str) -> str:
    """100% stacked horizontal bars of decision shares, one bar per group."""
    import plotly.graph_objects as go

    m = m.dropna(subset=["requests"])
    rows = [f"{i} (n={int(n)})" for i, n in zip(m.index, m["requests"], strict=True)]
    fig = go.Figure()
    for c in [c for c in CLASSES.values() if c in m.columns]:
        v = m[c].fillna(0)
        fig.add_bar(y=rows, x=v, name=c, orientation="h", marker={"color": LIGHT[c], "line": {"width": 2, "color": "#fcfcfb"}},
                    text=[f"{x:.0f}%" if x >= 10 else "" for x in v], textposition="inside", insidetextanchor="middle",
                    textfont={"color": "#ffffff", "size": 12},
                    customdata=m["requests"], hovertemplate=f"<b>%{{y}}</b><br>{c}: %{{x:.1f}}%<extra></extra>")
    fig.update_layout(barmode="stack", bargap=0.35, height=90 + 38 * len(rows),
                      margin={"l": 10, "r": 10, "t": 10, "b": 40},
                      xaxis={"range": [0, 100], "ticksuffix": "%", "gridcolor": "#e8e7e3", "zeroline": False, "title": None},
                      yaxis={"autorange": "reversed", "title": None, "automargin": True},
                      legend={"orientation": "h", "y": -0.18 if len(rows) > 3 else -0.35, "x": 0, "traceorder": "normal"})
    return figure(fig, title, m)


def bars(s: pd.Series, title: str, color: str, xlabel: str) -> str:
    import plotly.graph_objects as go

    fig = go.Figure(go.Bar(y=list(s.index), x=s.values, orientation="h", marker={"color": color},
                           hovertemplate="<b>%{y}</b><br>%{x}<extra></extra>", text=s.values, textposition="outside",
                           textfont={"color": "#52514e"}))
    fig.update_layout(height=80 + 32 * len(s), bargap=0.35, margin={"l": 10, "r": 30, "t": 10, "b": 40},
                      xaxis={"gridcolor": "#e8e7e3", "title": {"text": xlabel}},
                      yaxis={"autorange": "reversed", "automargin": True})
    return figure(fig, title, s.to_frame(xlabel))


def figure(fig, title: str, data) -> str:
    fig.update_layout(paper_bgcolor="#fcfcfb", plot_bgcolor="#fcfcfb",
                      font={"family": "system-ui, -apple-system, Segoe UI, sans-serif", "color": "#0b0b0b", "size": 13})
    html = fig.to_html(full_html=False, include_plotlyjs=False, config={"displayModeBar": False, "responsive": True})
    return (f'<figure><figcaption>{title}</figcaption>{html}'
            f'<details><summary>Table</summary>{table(data)}</details></figure>')


def table(d) -> str:
    d = d.copy()
    if isinstance(d, pd.Series):
        d = d.to_frame()
    return d.round(1).to_html(classes="t", na_rep="–", border=0)


def page(s: dict, ct: pd.DataFrame) -> str:
    bt = s["by_term"]
    sp, fa = bt.loc["Spring 2024-25"], bt.loc["Fall 2025-26"]
    new_ct = ct[ct["new"] > 0].sort_values("new", ascending=False)
    n_ct, n_new, n_newreq = len(ct), len(new_ct), int(new_ct["new"].sum())
    seats, clash, alts = s["seats"], s["clash"], s["alternatives"]
    ac = s["alt_compare"]
    raw = s["raw"].rename(columns=TERMS).rename_axis(index=None, columns=None)
    new_bar = pd.Series(new_ct["new"].to_numpy(), index=[f"{c}, {t}" for t, c in new_ct.index])
    without = s["without_new"]
    sections = [
        ("1. What is in the data", f"""
<p>Two development terms. The locked test term (Spring 2025-26) is not read, and Fall 2026-27 is
still provisional. One <b>request</b> is one student asking for one course on the override form.</p>
{table(s["sizes"])}
<p>Not every form request has a usable decision. Every outcome the pipeline found:</p>
{table(raw)}
<ul>
<li><b>Already registered</b> ({raw.loc["already_registered"].iloc[0]} in Spring, 27% of its requests): the student was already in the course.</li>
<li><b>Not placed</b> ({raw.loc["not_placed"].iloc[1]} in Fall): no staff note or override, and the student is not in the course in the final schedule. These are inferred, low confidence, and left out of training. {s["not_placed_capacity"]} of the Fall ones are capacity requests, so many may be silent rejections. If they are, real rejections are far more common than the 5 labelled ones.</li>
<li>Training uses placed and rejected requests with high or medium confidence whose answer is among the options: {int(s["sizes"]["usable for training"].sum())} requests.</li>
</ul>"""),
        ("2. What staff decide", f"""
{stacked(bt, "Staff's decision, by term", "Term")}
<p>Spring and Fall look very different: new sections for {sp["New section"]:.0f}% of Spring requests
against {fa["New section"]:.0f}% in Fall, and the requested section for {sp["Requested section"]:.0f}% against
{fa["Requested section"]:.0f}%. Rejections are almost absent ({s["n_rejected"]} requests).</p>"""),
        ("3. New sections are a course decision", f"""
<p>New sections happen in only <b>{n_new} of {n_ct} course-terms</b>, and they account for all {n_newreq}
new-section requests. When the department opens a section for a course, most of that course's requesters go to it.</p>
{bars(new_bar, "Requests placed in a new section, by course and term", LIGHT["New section"], "requests")}
<p>Take out the course-terms that got a new section, and the two terms look almost the same:</p>
{stacked(without, "Staff's decision in courses that got no new section", "Term")}
<p>So the decision has <b>two levels</b>: first the department decides, per course and term, whether to open a
section (courses with a new section had a median {s["per_seat_new"]:.2f} requests per published seat, against
{s["per_seat_other"]:.2f} for the rest); then, inside a course, each student gets the requested section or another
one. The Spring/Fall difference is mostly about which courses got a new section, not about staff deciding differently.
First-year students' {s["class"].loc["Year 1", "New section"]:.0f}% new-section rate is the same effect: {s["year1_230_290"]} of their
{int(s["class"].loc["Year 1", "requests"])} requests are for EECE 230 and EECE 290.</p>"""),
        ("4. What goes with getting the requested section", f"""
{stacked(seats, "Decision by free seats in the requested section when the form opened", "Free seats")}
<p>A full section does not stop staff: {seats.loc["full (0 or less)", "Requested section"]:.0f}% of requests for a full
section still got it (staff add seats). With more than 10 free seats, every request got it.</p>
{stacked(clash, "Decision by whether the requested section clashes with the student's other courses", "Requested section")}
<p>A clash lowers the chance of getting the requested section from {clash.loc["clash-free", "Requested section"]:.0f}%
to {clash.loc["clashes", "Requested section"]:.0f}%.</p>
{stacked(alts, "Decision by how many other clash-free sections the student could take", "Other clash-free sections")}
<p>The clearest pattern: with <b>no other clash-free section</b>, {alts.loc["none", "Requested section"]:.0f}% get the
requested section; with two or more, only {alts.loc["2 or more", "Requested section"]:.0f}%. Staff move students when there is
somewhere to move them.</p>"""),
        ("5. When staff move a student", f"""
<p>For the {s["n_alt"]} requests placed in another section, the section staff chose compared with the other sections they could
have chosen, and with the section the student asked for:</p>
{table(ac)}
<p>The chosen section is almost always clash-free ({ac.loc["chosen section", "clash-free %"]:.0f}%, against
{ac.loc["other sections", "clash-free %"]:.0f}% for the sections not chosen) and has seats left (median
{ac.loc["chosen section", "median free seats"]:.0f}, against {ac.loc["other sections", "median free seats"]:.0f}).
{s["alt_same_time"]:.0f}% of moves keep the same start time as the requested section (median shift
{s["alt_time_gap_median_h"]:.1f} hours), often a sibling section of the same lecture or lab. About a quarter of moved students had
asked for a section that clashed.</p>"""),
        ("6. Who asks, and when", f"""
{stacked(s["class"], "Decision by year of study", "Year")}
<p>Seniors (year 4) get the requested section {s["class"].loc["Year 4", "Requested section"]:.0f}% of the time, the most of any large group. Year 1 is mostly
EECE 230 and EECE 290 (Section 3).</p>
{stacked(s["error"].drop(index=["NA"], errors="ignore"), "Decision by the registration error on the form", "Error")}
<p>Class-restriction requests are moved more often ({s["error"].loc["class", "Another section"]:.0f}% to another section) and
rarely get a new section. Prerequisite requests are the only group with several rejections (3 of 18).</p>
{stacked(s["timing"], "Decision by when the request was submitted (quarters of the term's requests)", "Submitted")}
<p>Late requests are moved more often: {s["timing"].loc["last quarter", "Another section"]:.0f}% of the last quarter go to
another section, against about 20% before.</p>
<p>Smaller groups (few requests, so read with care):</p>
{table(s["small"])}"""),
        ("7. The most requested courses", f"""
{stacked(s["courses"], "Decision for the 15 most requested courses (both terms)", "Course")}
<p>Each course has its own pattern: EECE 290 and EECE 482 are almost all new sections, EECE 330 and EECE 331 mostly
moves, EECE 430 and EECE 693 mostly the requested section.</p>"""),
        ("8. Data quality", f"""
<p>Where each training label comes from (staff note = decoded from the staff's comment, most reliable):</p>
{table(s["label_quality"])}
<ul>
<li><b>Assumed labels:</b> {s["assumed"].get("Spring 2024-25", 0)} Spring requests (31%) and {s["assumed"].get("Fall 2025-26", 0)}
Fall requests were recorded as "placed in the requested section" because the note said placed without naming a section.</li>
<li><b>Note and final schedule disagree:</b> {int(s["disagree"].get("Spring 2024-25", 0))} Spring and {int(s["disagree"].get("Fall 2025-26", 0))} Fall requests.</li>
</ul>
<p>Missing values, % of existing-section option rows. Spring is missing a third of its schedule-based inputs because a third
of its requesters are not in the schedule file:</p>
{table(s["missing"])}"""),
        ("9. What this suggests for the decision tree", """
<ul>
<li><b>Split the decision in two.</b> Whether a course gets a new section is a course-and-term decision (7 cases in the
development data); whether a student gets the requested section or another one is a per-request decision with clear
drivers. A tree for each is easier to read than one tree for everything.</li>
<li><b>Likely first splits</b> for the per-request tree: number of other clash-free sections, whether the requested
section clashes, free seats, error type, how late the request came.</li>
<li><b>Seven new-section cases are very few to learn from.</b> This is a question for the department: how they decide to
open a section (demand, rooms, an instructor's availability).</li>
<li><b>Clarify the "not placed" requests</b> with the department: if they are silent rejections, the data has about 60
rejections instead of 5.</li>
</ul>
<p>These are patterns in two terms of data, one variable at a time; they show what goes together, not what causes what.</p>"""),
    ]
    import plotly.offline

    body = "".join(f"<section><h2>{h}</h2>{c}</section>" for h, c in sections)
    toc = "".join(f'<li>{h}</li>' for h, _ in sections)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>CAP-SIS Data Report</title>
<style>
:root {{ color-scheme: light; --surface:#fcfcfb; --ink:#0b0b0b; --ink2:#52514e; --rule:#e8e7e3; --accent:#2a78d6; }}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{ color-scheme: dark; --surface:#1a1a19; --ink:#f0efec; --ink2:#c3c2b7; --rule:#3a3936; --accent:#3987e5; }} }}
:root[data-theme="dark"] {{ color-scheme: dark; --surface:#1a1a19; --ink:#f0efec; --ink2:#c3c2b7; --rule:#3a3936; --accent:#3987e5; }}
body {{ margin:0; background:var(--surface); color:var(--ink); font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif; }}
main {{ max-width:920px; margin:0 auto; padding:24px 16px 64px; }}
h1 {{ font-size:26px; margin:0 0 4px; }} h2 {{ font-size:20px; margin:40px 0 8px; padding-top:16px; border-top:1px solid var(--rule); }}
.sub {{ color:var(--ink2); margin:0 0 16px; }}
figure {{ margin:16px 0; }} figcaption {{ font-weight:600; margin-bottom:4px; }}
details summary {{ color:var(--ink2); cursor:pointer; font-size:13px; }}
table.t {{ border-collapse:collapse; font-size:13px; margin:8px 0; display:block; overflow-x:auto; max-width:100%; }}
table.t th, table.t td {{ padding:4px 10px; border-bottom:1px solid var(--rule); text-align:right; white-space:nowrap; }}
table.t th {{ color:var(--ink2); font-weight:600; }}
ul.toc {{ color:var(--ink2); padding-left:0; list-style:none; }}
</style>
<script>{plotly.offline.get_plotlyjs()}</script></head>
<body><main>
<h1>CAP-SIS Data Report</h1>
<p class="sub">Development terms Spring 2024-25 and Fall 2025-26. Aggregates only. Hover any bar for its value; each chart has a table under it.</p>
<ul class="toc">{toc}</ul>
{body}
</main>
<script>
(function () {{
  const dark = {DARK!r};
  function apply() {{
    const t = document.documentElement.dataset.theme;
    const isDark = t ? t === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    const bg = isDark ? "#1a1a19" : "#fcfcfb", ink = isDark ? "#f0efec" : "#0b0b0b", grid = isDark ? "#3a3936" : "#e8e7e3";
    document.querySelectorAll(".plotly-graph-div").forEach(function (g) {{
      Plotly.relayout(g, {{ paper_bgcolor: bg, plot_bgcolor: bg, "font.color": ink, "xaxis.gridcolor": grid }});
      g.data.forEach(function (tr, i) {{
        const base = tr._light || tr.marker.color; tr._light = base;
        Plotly.restyle(g, {{ "marker.color": isDark ? (dark[base] || base) : base, "marker.line.color": bg }}, [i]);
      }});
    }});
  }}
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", apply);
  window.addEventListener("load", apply);
}})();
</script></body></html>"""


def show(s: dict):
    pd.set_option("display.width", 200)
    for k, v in s.items():
        print(f"\n=== {k}")
        print(v.round(1).to_string() if hasattr(v, "round") else v)


if __name__ == "__main__":
    t, dec, req, f = tables()
    r = request_table(dec, req, f)
    s = stats(t, dec, req, f, r)
    if "--stats" in sys.argv:
        show(s)
    else:
        OUT.mkdir(parents=True, exist_ok=True)
        path = OUT / "data_report.html"
        path.write_text(page(s, course_terms(r)), encoding="utf-8")
        print(f"report: {path}")

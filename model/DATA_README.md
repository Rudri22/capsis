# CAP-SIS data: what it contains and what it shows

Written 7 November 2026, before the decision-tree work. It covers the two development terms only:
202520 (Spring 2024-25) and 202610 (Fall 2025-26). At that time the locked test term was 202620; since 15 Nov 2026 it is development data and the locked term is 202710 (DATA_CLEANING.md decision 58).
Every number here is an aggregate count or share; no student data is in this file.

- The full audit of every input, its cut-off and its coverage is in [DATA_SPEC.md](DATA_SPEC.md).
- The charts behind these numbers come from `data_report.py` (see the last section).

## 1. One request, and the options staff can choose from

A **request** is one student asking, on the override form, for one course (usually naming a
section). Staff answer each request with one of four decisions:

| Decision | Meaning |
|---|---|
| Requested section | the student gets the section they asked for |
| Another section | the student is moved to another existing section of the course |
| New section | staff open a new section and place the student there |
| Rejected | no placement |

The training table stores each request as several **options**: one row for every listed section
of the requested course, plus one row called `NEW` (open a new section). The option staff chose has
`label = 1`; every other option has `label = 0`. A rejected request has no option with `label = 1`.

Example: a student asks for section 3 of a course with 4 sections. The request has 5 option rows:

| Option | Means | `label` |
|---|---|---|
| Section 1 | move the student here | 0 |
| Section 2 | move the student here | 0 |
| **Section 3** | the section they asked for | **1** if staff gave it |
| Section 4 | move the student here | 0 |
| NEW | open a new section | 0 |

The options are the sections listed **when the form closed**. A section staff opened afterwards
appears in the final schedule, but it is left out: listing it would give away the decision to open
it (see the note at the end of this section).

In the development terms, 645 usable requests make 2,975 option rows. A request has between 2
options (a course with one section: that section or `NEW`) and 13 (a course with 12 sections, such
as EECE 230). Most have 2 to 5.

| | Spring 2024-25 | Fall 2025-26 |
|---|---|---|
| Form requests | 276 | 542 |
| Usable for training | 182 | 463 |
| Students | 143 | 284 |
| Courses | 30 | 35 |
| Options per request (average) | 5.5 | 4.3 |

Spring averages more options because more of its requests are for courses with many sections
(EECE 230 and EECE 321L, 12 options each), and it has fewer requests overall.

**Note: sections opened after the form.** Of the 10 sections staff placed new-section students in,
7 had not been asked for by any student on the form (most with capacity 0, 5 or 10); they were opened
after the form and are left out. The other 3 had been asked for by students on the form, so they
already existed and stay. Before 8 November 2026 these 7 sections were listed as options, which
leaked the new-section decision into every input computed from the section list (number of
sections, clash-free alternatives, relative capacity and rank).

**Two ways to frame the output** (decision 2 in DATA_SPEC.md):

- **Option-level:** one row per option, with the question "is this the option staff chose?" This is
  what the GB and GNN models used, so results compare directly.
- **Request-level:** one row per request, with the question "requested section, another section, new
  section or rejected?" There are 645 rows, and a decision tree on them is easier to read.

## 2. What staff decide

| | Requested section | Another section | New section | Rejected |
|---|---|---|---|---|
| Spring 2024-25 (182) | 45% | 24% | 30% | 2% |
| Fall 2025-26 (463) | 62% | 24% | 13% | 0.4% |

Only 5 requests are labelled rejected.

## 3. New sections are a course decision

New sections were opened in only **7 of 65 course-terms**. When staff open one, most of that
course's requesters go into it.

| Term | Course | Requesters placed in a new section |
|---|---|---|
| Fall 2025-26 | EECE 455 | 35 |
| Spring 2024-25 | EECE 290 | 24 |
| Fall 2025-26 | EECE 482 | 21 |
| Spring 2024-25 | EECE 230 | 14 |
| Spring 2024-25 | EECE 461 | 13 |
| Fall 2025-26 | EECE 442 | 6 |
| Spring 2024-25 | EECE 321L | 3 |

Without those 7 course-terms, the two terms look the same:

| | Requested section | Another section | Rejected |
|---|---|---|---|
| Spring 2024-25 (104) | 71% | 26% | 3% |
| Fall 2025-26 (340) | 74% | 25% | 0.6% |

So the gap between Spring (30% new sections) and Fall (13%) comes from which courses got a new
section, not from a different way of deciding. The same goes for first-year students' 71%
new-section rate: 44 of their 49 requests are for EECE 230 and EECE 290.

## 4. What goes with getting the requested section

Shares of requests that got the requested section, both terms together. Clashes are computed
against the student's schedule at request time (final schedule without the sections staff granted),
not the final schedule:

| Situation | Requested section | Requests |
|---|---|---|
| No other clash-free section of the course | 77% | 164 |
| One other clash-free section | 61% | 215 |
| Two or more other clash-free sections | 45% | 250 |
| The requested section is clash-free | 63% | 480 |
| The requested section clashes with the student's schedule | 46% | 72 |
| The requested section is full (0 free seats or fewer) | 55% | 233 |
| 1–3 free seats | 68% | 129 |
| Over 10 free seats | 100% | 28 |
| Note says the course is required | 91% | 11 |
| All requests | 57% | 645 |

When the student has nowhere else to go, staff usually add a seat (77% get the requested section;
most of the rest get a new section); even a full section still gives the requested section 55% of
the time. With the opened sections wrongly listed, this first row read 94%: the new-section
requests had been counted as having an alternative.

Measured against the final schedule instead, a clash looked stronger (66% against 38%): part of
that came from sections staff granted later, which the request-time schedule leaves out.

## 5. When staff move a student

Of the 153 requests moved to another existing section:

| | Clash-free | Median free seats |
|---|---|---|
| The section staff chose | 91% | 2 |
| The other sections staff did not choose | 56% | 0 |
| The section the student asked for | 82% | 1 |

46% of the chosen sections start at the same time as the requested one; the median gap is half an
hour. Staff pick a section that fits the student's schedule and has room.

Requests are moved more often when:

- they come late: 35% of the last quarter of requests go to another section, against 14–22% before;
- the registration error is a class restriction: 40%, against 20% for capacity errors.

## 6. Data quality

| Issue | Size |
|---|---|
| "Not placed": no staff note, no override, and the student is not in the course at the end. These may be silent rejections. Most were capacity requests. | 5 (Spring), 57 (Fall) |
| Spring labels where the placed section was assumed to be the requested one, without evidence | 56 of 182 (31%) |
| Labels from the final schedule only (medium confidence) | 17 (Spring), 78 (Fall) |
| Staff note and final schedule disagree | 10 (Spring), 37 (Fall) |
| No request-time schedule (so no clash data) | 32% of Spring option rows, 4% of Fall |
| No free-seat count | 36% of Spring option rows, 7% of Fall |
| No submission time | 15% of Spring option rows |

If the "not placed" requests are rejections, there are about 60 rejections, not 5. This is a
question for the department.

The proposed cleaning for each issue is in DATA_SPEC.md, Section 4.

## 7. What this suggests for the decision tree

Two small trees instead of one large one:

1. **Per course and term:** does the course get a new section? There are only 7 positive cases, so
   the department's own rule for opening sections would help more than a model.
2. **Per request:** requested section or another section. The clearest first splits are the number
   of clash-free alternatives, whether the requested section clashes, free seats, the error type
   and how late the request came.

These are one-variable-at-a-time patterns: they show what goes together, not what causes what.

## Regenerate the numbers

From `model/`, with the clean tables in `data/clean`, the Resis exports in `data/resis` and the
request-time schedules in `data/request_time` (all git-ignored):

```powershell
python data_report.py          # writes outputs/data_report/data_report.html (charts and tables)
python data_report.py --stats  # prints every number in this file
```

The report reads the development terms only and writes into `outputs/`, which is git-ignored.

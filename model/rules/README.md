# Course and program restrictions

Public rules from the **AUB Undergraduate Catalogue 2025-26**, Department of Electrical and Computer
Engineering. No student data. These feed the feasibility checks (SCRUM-13) and the explanation of
rejections.

| File | What |
|---|---|
| `catalog_2025_26.txt` | Source: each course's rule sentences as published (descriptions removed) |
| `build_rules.py` | Parses the source and the curricula into the two CSVs below |
| `course_rules.csv` | One row per course code: prerequisites, pre/corequisites, standing, credit exclusions, other conditions |
| `program_courses.csv` | Per major (CCE, CSE, ECE): required courses with their study-plan term and year, focus-area electives, restricted labs |

Rebuild after editing the source, from `model/`:

```bash
python rules/build_rules.py
```

## Reading `course_rules.csv`

- `prerequisites`: completed before the term, e.g. `EECE 330 AND (MATH 218 OR MATH 219) AND (STAT 230 OR STAT 233)`.
  The catalogue's "A or B and C" is read as "(A or B) and C".
- `pre_or_corequisites`: completed before, or taken in the same term (e.g. EECE 310L needs EECE 310).
- `standing`: `senior` (20 courses, e.g. EECE 455, 461, 693) or `senior or graduate`.
- `credit_exclusions`: cannot both count for credit (e.g. EECE 350 and EECE 351; EECE 330 and CMPS 202).
- `other_conditions`: GPA, credit counts, approvals (EECE 499, FEAA 500), non-major notes.
- `needs_review = 1`: did not parse into the fields above. Only EECE 698 / MECH 650, which has two
  alternative routes; read `catalogue_text`.
- Cross-listed codes (EECE 490/690/MECH 534/MECH 658) each get a row with the same rules.

## Coverage and limits

- 89% of requests in 202520-202620 are for a course in this table. Not covered: special topics
  EECE 503X / 798X (topic and prerequisites change each term) and EECE 466 / 610, which are not in
  the 2025-26 catalogue.
- Rules are the 2025-26 edition. 202520 (Spring 2024-25) followed the 2024-25 catalogue, which may differ.
- Edits to the published text, for parsing only: "ECCE 666" -> "EECE 666", "Math 218" -> "MATH 218",
  "EECE460" -> "EECE 460". Graduate listings with the same rules are folded into the undergraduate row;
  the graduate listing of EECE 691 says "senior standing" while EECE 491 says "EECE 340".
- Checking whether a student **meets** a prerequisite needs their completed courses (transcript),
  which the clean data does not contain. The overrides file shows which restrictions staff waived
  (`EA_REQ` prerequisite, `EA_CLS` class, `EA_MJR` major, `EA_TC` time conflict, `EA_CAP` capacity).

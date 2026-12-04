# Team contributions

The links identify work by member across the project. Git history on `main` reflects how the release was integrated. Some original work appears under the account that merged or imported it, so the original PRs, commits, and task records provide attribution.

| Team member | Contributions | Project record |
|---|---|---|
| **Rudy** (`Rudri22`) | Department-facing application integration, including semester setup, intake, schedule inputs, and the release walkthrough. Consolidated the final application, comparison evidence, and reproducible reviewer task. | [Department workflow and intake PR](https://github.com/Rudri22/capsis/pull/51), [semester setup PR](https://github.com/Rudri22/capsis/pull/54), [review handoff PR](https://github.com/Rudri22/capsis/pull/76) |
| **Karen El Helayel** (`kae44-hub`) | Built the machine-learning model. Explored a graph neural network early on, then switched to decision trees and tested variations in inputs, depth, leaf size and thresholds against random forest and gradient boosting, leading to the final ten-input tree the website uses. | [Decision tree PR](https://github.com/Rudri22/capsis/pull/49), [final tree release PR](https://github.com/Rudri22/capsis/pull/70), [model decision log](https://github.com/Rudri22/capsis/blob/8b7b0403d53c8ad3e7b1df46328eb392037636de/model/DATA_CLEANING.md) |
| **Jad Faddoul** (`JadF10`) | Built the request review queue and decision screen, and implemented the feasibility rules engine covering rules R1–R12 as a standalone module in `model/capsis_model/feasibility/`; the website applies its own timetable and capacity checks (`web/engine/feasibility.py`, `web/workflow/physical_capacity.py`). | [Review queue PR](https://github.com/Rudri22/capsis/pull/12), [decision screen PR](https://github.com/Rudri22/capsis/pull/30), [feasibility rules PR](https://github.com/Rudri22/capsis/pull/43) |

We worked closely as a team throughout the project and made key decisions together.

## Estimated hours

The project ran for about 12 weeks: about 6 weeks of research and data
collection with the department, tracked in Jira Sprint 1
([audit](../docs/jira-audit-2026-10-29.md)), then about 6 weeks of building and
evaluation in this repository.

| Member | Research & data, ~6 weeks | Build & evaluation, ~6 weeks | Total |
|---|---:|---:|---:|
| Rudy (`Rudri22`) | 5 h/week (~30 h) | 16 h/week (~96 h) | ~126 h |
| Karen El Helayel (`kae44-hub`) | 5 h/week (~30 h) | 14 h/week (~84 h) | ~114 h |
| Jad Faddoul (`JadF10`) | 5 h/week (~30 h) | 5 h/week (~30 h) | ~60 h |
| **Team** | **15 h/week (~90 h)** | **35 h/week (~210 h)** | **~300 h** |

These are self-reported estimates made by each member on 4 December 2026.
Hours were not tracked during the project.

## Activity across all pull requests

GitHub's contributor graph counts only commits on `main` that are linked to an
account. Most model work happened on experiment branches whose results were
integrated into `main` later, so that graph undercounts it. The counts below
cover the team’s snapshot of the first 85 pull requests (429 unique commits),
counted on 4 December 2026.

| Member | Pull requests opened (merged) | Unique commits in PRs | Active |
|---|---:|---:|---|
| Rudy (`Rudri22`) | 57 (51) | 259 | 22 Oct – 4 Dec |
| Karen El Helayel (`kae44-hub`) | 25 (6) | 155 | 23 Oct – 4 Dec |
| Jad Faddoul (`JadF10`; commits as `jadfaddoul2006-eng`) | 3 (3) | 4 | 24 – 29 Oct |

Eleven further commits were made with an AI coding assistant. Commit counts do not
measure effort or hours.

**Final-day pull requests #91, #93 and #94 (after the snapshot).** These were
Karen's work: Karen El Helayel (`kae44-hub`) directed an AI coding assistant
(Claude), which wrote the changes, and they were pushed from Karen's account.
Rudy reviewed and merged them as code owner. The two commits in PR #91
(`b182056`, `b473335`) show Rudy's name as author only because the assistant set
that author name by mistake; they are not Rudy's work. PR #91 also contains a
later commit (`7b02858`) that this note does not cover. Commits in #93 and #94
use an assistant author name.

[Karen's PRs](https://github.com/Rudri22/capsis/pulls?q=is%3Apr+author%3Akae44-hub) ·
[Jad's PRs](https://github.com/Rudri22/capsis/pulls?q=is%3Apr+author%3AJadF10) ·
[Rudy's PRs](https://github.com/Rudri22/capsis/pulls?q=is%3Apr+author%3ARudri22)

[Sprint 2 tasks and ownership](../docs/tasks/sprint-2/README.md) · [Selected model and workflow](../docs/model-release-pr70.md)

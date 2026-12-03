# Final project documentation

Start with [the final release](../final/README.md), its [manifest](../final/manifest.json) and [latest results](../final/results/fall/README.md). Earlier studies are [experiments](../experiments/README.md).

For the reviewed application release, start with [current workflow](current-workflow.txt),
[grading evidence](grading-evidence.txt), and the [final criterion map](final-review.json).
Older task/design pages preserve history and do not override the selected release.

- [Student Google Form and ML input handoff](ml-inputs.md)
- [Shared allocation engine, constraints and objective order](shared-optimizer.md)
- [Optimizer audit, fixes and verification](optimizer-audit.md)
- [Department semester setup and editable templates](semester-setup.md)
- [Student schedule matching and training Excel format](department-schedules.md)
- [Google Forms connection and response copying](google-forms.md)

Start with the [Sprint 2 task directory](tasks/sprint-2/README.md) to find a task by number, category, owner, or branch.
Use the [complete file map](file-map.md) to understand a file you are looking at.

## Categories

| Category | What belongs here |
|---|---|
| Platform and shared foundation | Docker, Django configuration, login, roles, schema, shared layout, CI |
| Scoring and background jobs | Suggestion rules, generation jobs, progress UI |
| Data import and validation | Uploads, templates, row validation |
| Demo data and fixtures | Synthetic demo generation and separate test fixtures |
| Reporting and exports | Dashboard charts, filters, exports |
| Review list and navigation | Queue search, filters, pagination |
| Request decisions and audit trail | Schedule preview, approve/revise/reject, immutable audit history |

Source code stays in its Django application so imports, migrations, routes, and Docker builds continue to work.
The task directory provides a separate, readable category for each piece of work and links directly to its source.
Shared files can belong to more than one task; they are listed in each relevant task record.

Completed task records stay in their original folders. Keep their implementation links and verification evidence after completion.
For local setup, see the [project README](../README.md). For branch and review rules, see [CONTRIBUTING](../CONTRIBUTING.md).

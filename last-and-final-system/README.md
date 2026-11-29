# Last and final system: research prototype

This branch contains the PR #53 joint allocation engine and feasibility rule files, the tree/allocator adapter, replay code, and tests. Fall results are in `../last_final_data/other data/Fall replay - summary.md`.

Approved stage order: non-allocating PR #53 checks, approved 34- or 11-input decision tree, then PR #53 joint allocation. Prerequisites are disabled; known clashes are advisory and affect priority. Unknown clash/priority evidence currently triggers staff review. The robust clash diagnostic checks all available timed versions and only recovers no-overlap cases when every observed version agrees; missing or potentially conflicting meetings remain unknown. Spring E4 priority, review of tied cases, and proposals for capacity increase are modeled. Rejection and new-section predictions go to staff review. Historical course counts are used only for a tentative capacity-expansion scenario.

## Running locally

The replay scripts currently require the separate local `work/fall_private` clean tables, archived section data, reconstructed timetables and fitted models as well as `work/capsis_allocator/model/released/selected_tree.json`. These support inputs are not all committed in this branch. On the original workspace with those files present, Python 3.12 with numpy 2.2.6, pandas 2.2.3, scipy 1.15.2, scikit-learn 1.6.1, PyYAML 6.0.3 and joblib 1.6.0 ran:

```powershell
python last-and-final-system/audit_training_prechecks.py
python last-and-final-system/train_final_models.py
python last-and-final-system/build_robust_clashes.py
python last-and-final-system/run_fall_replay.py
```

Results are saved under the local `work/fall_private/last_final` directory. The checked-in review output is a retrospective experiment, not a production deployment or a fully independent prospective test.

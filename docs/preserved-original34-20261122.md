# Preserve Karen's original34 reference

Keep branch `archive/karen-original34-20261122` when cleaning up experiment branches.
This reference is not a new experimental model, a deployment or a promotion.

The preserved source is based on commit `2c278fa5f2d34d8f8d1c24d90e5de8c7a24221b3`.
All 51 project-code/rule/dependency files in the frozen backup match this commit's Git blobs.
All 64 files recorded in the original training manifest were copied with matching SHA-256 hashes.
Two source files changed after fitting; the exact historical versions were recovered by hash.

## Data and model checkpoint

- Original 34-input reference: 930 requests / 470 students; development terms 202520, 202610, 202620.
- Grouped development tree accuracy: 67.74193548387096%. This is not final-test accuracy.
- Original saved development tree SHA-256: `f50e7dcf25de95842933e04d102d7a2c3b1014d383725f377ad8b6465e03c16b`.
- Exact 34-input CSV SHA-256: `39bcf4fb14f4d706837b7ae9c2d948033f5ccfc23e2c86c64939e0175255eabe`.
- Fitted tree, encoder, five fold bundles, forward models, predictions, memberships,
  rules, source exports, schema, environment versions and receipts are archived separately.
- Earlier approximately 68.28% run's saved reports/predictions/rules are retained separately.
- No source data or original model was changed. No retraining or final holdout scoring occurred.
- The frozen directory contains 113 hashed payload files plus its manifest.
  All files and ZIP contents were verified; the copied tree loads using the copied source.

The complete backup ZIP and a separate private-data ZIP are held by Karen outside
experiment directories. They contain departmental records and trained model artifacts;
those private bytes are not pushed to GitHub. This branch preserves code and restoration tools.
Historical schedule/occupancy reconstruction and label uncertainty limitations remain.

## Restore from the complete ZIP

Extract to a new directory and use a separate environment with the recorded versions.
From the extracted root:

```powershell
python archive_tools/verify_original34_freeze.py --root .
python archive_tools/verify_original34_freeze.py --root . --smoke
```

The smoke check loads this trusted, hash-verified model and runs inference on eight
existing development rows. It does not fit anything or evaluate a holdout.

## Restore from the private-data ZIP plus this branch

Clone this branch outside the data extraction directory. Extract the private-data ZIP
to another new directory; it includes `FREEZE_MANIFEST.json`, inputs, model artifacts,
source exports and reports, but omits project code. Then run from the code checkout:

```powershell
python archive_tools/restore_original34_private_backup.py --code-root . --data-root PATH_TO_EXTRACTED_PRIVATE_BACKUP --smoke
```

The tool copies only manifest-listed matching code files, refuses conflicting
contents, and verifies the restored archive. It does not change original experiments.
The five originally recorded library versions are pinned in the backup; the additional
captured package list describes the archive-time environment, not historical proof.

Do not use this preservation branch as an experimental working branch. Make a new
copy for future work. Preserving this reference does not authorize deleting any other branch.

"""Run the validated form-only configuration, checking the same inputs before fitting."""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from uuid import uuid4

MODEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODEL))

from capsis_model.safe_training import run_form_only  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clean", required=True)
    parser.add_argument("--out-root", default=str(MODEL / "outputs/guarded"))
    parser.add_argument("--preflight-only", action="store_true")
    parser.add_argument("--quick", action="store_true", help="tree only; omit reference models")
    args = parser.parse_args()
    tag = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid4().hex[:8]
    root = Path(args.out_root) / tag
    configuration = dict(
        depths=(2, 3, 4, 5), leaf=5, weighting="none", seed=0, new_section_bar=0.7, quick=args.quick
    )
    try:
        run_form_only(args.clean, root / "preflight", preflight_only=True, **configuration)
        manifest = json.loads((root / "preflight/manifest.json").read_text(encoding="utf-8"))
        print(f"Preflight passed: {root / 'preflight/report.md'}", flush=True)
        if not args.preflight_only:
            run_form_only(
                args.clean,
                root / "training",
                expected_source_hashes=manifest["source_sha256_before"],
                **configuration,
            )
            print(f"Report: {root / 'training/report.md'}")
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

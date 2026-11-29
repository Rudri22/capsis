"""Run the exact PR #53 feasibility rules without allocating a section.

The caller supplies a term-aware PR #53 Checker and explicitly enumerated options.
Warnings remain warnings; no missing field is treated as a confirmed pass.
"""
from dataclasses import asdict
from pathlib import Path
import sys


def create_checker(clean_dir, *, confirmed_fall_dir=None, historical_dir=None, **kwargs):
    """Use PR #53 rules with prerequisites off and clashes as warnings."""
    pr53_web = Path(__file__).resolve().parent / 'pr53' / 'web'
    sys.path.insert(0, str(pr53_web))
    import capsis_allocation
    if Path(capsis_allocation.__file__).resolve().parent != pr53_web / 'capsis_allocation':
        raise ImportError('The checker requires the pinned PR #53 allocation package')
    from capsis_model.feasibility import load_config
    from capsis_model.feasibility.tables import Checker
    import capsis_model.feasibility as feasibility
    expected = Path(__file__).resolve().parent / 'pr53' / 'model' / 'capsis_model' / 'feasibility'
    actual = Path(feasibility.__file__).resolve().parent
    for name in ('__init__.py', 'config.py', 'engine.py', 'rules.py', 'tables.py', 'types.py', 'feasibility.yaml'):
        if (actual / name).read_bytes() != (expected / name).read_bytes():
            raise ImportError(f'The feasibility source differs from pinned PR #53: {name}')

    if "config" in kwargs:
        raise ValueError("The approved clash policy cannot be silently overridden")
    config = load_config().with_modes(R3="off", R5="warn")
    if confirmed_fall_dir is not None:
        from confirmed_fall_checker import ConfirmedFallChecker
        return ConfirmedFallChecker.from_clean(clean_dir, config=config,
                                               timetable_dir=confirmed_fall_dir,
                                               historical_dir=historical_dir, **kwargs)
    if historical_dir is not None:
        raise ValueError('Fall timetable source must also be specified')
    return Checker.from_clean(clean_dir, config=config, **kwargs)


def check_options(checker, term_code, pairs):
    """Check request/option pairs within one declared semester, without optimization."""
    if term_code is None or isinstance(term_code, bool) or not str(term_code).strip():
        raise ValueError("A semester code is required")
    pairs = list(pairs)
    if len(set(pairs)) != len(pairs):
        raise ValueError("Duplicate request/option pair")
    checked = []
    for request_id, option_id in pairs:
        row = checker._requests.get(str(request_id))
        if row is None:
            raise ValueError(f"Unknown request: {request_id}")
        if str(int(row["term_code"])) != str(term_code):
            raise ValueError(f"Request {request_id} belongs to a different semester")
        results = checker.check(request_id, option_id, stop_on_fail=False)
        checked.append({"request_id": str(request_id), "option_id": str(option_id),
                        "hard_failure": any(r.status == "FAIL" for r in results),
                        "has_warnings": any(r.status == "WARN" for r in results),
                        "rules": [asdict(r) for r in results]})
    return checked

"""Exercise the headline replay command on an analytically checkable synthetic case."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError

from core.models import Term
from workflow import demo_tree
from workflow.management.commands import audit_operational_comparison as comparison
from workflow.management.commands.audit_pipeline_evidence import department_state


def run():
    if settings.SESSION_COOKIE_NAME != "capsis_criterion10_session":
        raise RuntimeError("Use a new synthetic reviewer fixture.")
    term = Term.objects.get(code="202710")
    if not term.audit_set.filter(
            action="historical_requests_replayed", data__synthetic=True).exists():
        raise RuntimeError("This is not synthetic data.")
    before = department_state(term, demo_tree._roster(term))
    directory = Path(settings.DATABASES["default"]["NAME"]).parent
    with TemporaryDirectory(prefix="comparison-test-", dir=directory) as folder:
        root = Path(folder)
        department = root / "department.csv"
        department.write_text("request_id,outcome,placed_crn\n"
                              "UI-REQUEST-001,placed_requested,99001\n", encoding="utf-8")
        expectations = {
            comparison.SELECTED_NAME: {"requests": 1, "offers_or_confirmations": 1,
                                       "unresolved_reviews": 0, "preferred_section_offers": 0,
                                       "other_section_offers": 1,
                                       "exact_department_crn_matches": 0},
            comparison.REQUESTED_NAME: {"requests": 1, "offers_or_confirmations": 1,
                                        "unresolved_reviews": 0, "preferred_section_offers": 1,
                                        "other_section_offers": 0,
                                        "exact_department_crn_matches": 1},
            comparison.POLICY_NAME: {"requests": 1, "offers_or_confirmations": 1,
                                     "unresolved_reviews": 0, "preferred_section_offers": 1,
                                     "other_section_offers": 0, "exact_department_crn_matches": 1},
        }
        paths = {
            comparison.SELECTED_NAME: root / "final/results/fall/results.json",
            comparison.REQUESTED_NAME: root / "final/results/baselines/requested-only.json",
            comparison.POLICY_NAME: root / "experiments/model-studies"
            / "Retrospective capacity diagnostics"
            / "stronger-standalone-rule.json",
        }
        for name, path in paths.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            value = ({"summary": {"tree_allocator": expectations[name]}}
                     if name == comparison.SELECTED_NAME else
                     {"predictors": {name: {"summary": expectations[name]}}})
            path.write_text(json.dumps(value), encoding="utf-8")
        options = {"term": term.code, "prepared_inputs": demo_tree.PREPARED_INPUTS,
                   "department_decisions": department}
        with patch.object(comparison, "ROOT", root):
            report_path = root / "matched.json"
            call_command("audit_operational_comparison", output=report_path, **options)
            matched = json.loads(report_path.read_bytes())
            assert matched["all_checks_passed"]
            # Corrupt the expected count and require a visible failure. This
            # prevents a comparison receipt from reporting success unconditionally.
            selected_path = paths[comparison.SELECTED_NAME]
            wrong = json.loads(selected_path.read_bytes())
            wrong["summary"]["tree_allocator"]["offers_or_confirmations"] = 2
            selected_path.write_text(json.dumps(wrong), encoding="utf-8")
            try:
                call_command("audit_operational_comparison",
                             output=root / "mismatch.json", **options)
            except CommandError:
                mismatch = json.loads((root / "mismatch.json").read_bytes())
                assert not mismatch["all_checks_passed"]
            else:
                raise AssertionError("An incorrect expectation was accepted.")
    assert department_state(term, demo_tree._roster(term)) == before
    return {"synthetic": True, "three_arms_match_hand_calculated_counts": True,
            "incorrect_expectation_refused": True, "department_state_unchanged": True,
            "all_checks_passed": True,
            "scope": "Command integration check on one synthetic case. Expected counts are "
                     "hand-specified; only expectation-file locations are patched. "
                     "Real model, allocator and both rule routes execute. Not a Fall rerun."}


receipt = run()
directory = Path(settings.DATABASES["default"]["NAME"]).parent
(directory / "comparison-command.json").write_text(
    json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipt, indent=2))

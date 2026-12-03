"""Read-only checks after completing the synthetic browser task; run via its wrapper shell."""

import json
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from core.models import Request, Term
from workflow import demo_tree, pr70
from workflow.models import Audit

directory = Path(settings.DATABASES["default"]["NAME"]).parent
expected = json.loads((directory / "expected.json").read_text(encoding="utf-8"))
term = Term.objects.get(pk=expected["term_pk"])
row = Request.objects.get(pk=expected["request_pk"])
run = demo_tree.saved_run(term)
records = demo_tree.review_records(term)
balances, _ = demo_tree.section_balances(term, demo_tree.results(term), records)
requested = expected["undergraduate_section_pk"]
graduate = expected["graduate_section_pk"]
alternative = term.sections.get(crn="99002").pk
key = str(row.pk)
checks = {
    "current_allocation_policy": run.get("allocation_policy") == pr70.ALLOCATION_POLICY,
    "tree_output_preserved": run["tree_predictions"][key] == "another section",
    "allocator_suggestion_preserved": run["allocations"][key]["section_id"] == alternative,
    "one_generation_record": Audit.objects.filter(term=term, action=demo_tree.ACTION).count() == 1,
    "one_review_record": (
        Audit.objects.filter(term=term, action=demo_tree.REVIEW_ACTION).count() == 1
    ),
    "requested_section_agreed": records[row.pk]["agreed"]
    and records[row.pk]["section_id"] == requested,
    "shared_undergraduate_available_six": balances[requested]["available"] == 6,
    "shared_graduate_available_six": balances[graduate]["available"] == 6,
    "alternative_available_two": balances[alternative]["available"] == 2,
    "undergraduate_baseline_unchanged": balances[requested]["starting_enrolled"] == 25,
    "graduate_baseline_unchanged": balances[graduate]["starting_enrolled"] == 8,
    "registration_unchanged": list(row.student.current_sections.values_list("crn", flat=True))
    == ["99003"] and row.granted_section_id is None,
}
receipt = {
    "synthetic": True,
    "checked_on": timezone.localdate().isoformat(),
    "model_name": run["model_name"],
    "artifact_sha256": run["artifact_sha256"],
    "allocator_revision": run["allocator_revision"],
    "capacity_policy": run["capacity_policy"],
    "allocation_policy": run.get("allocation_policy"),
    "checks": checks,
    "all_checks_passed": all(checks.values()),
    "scope": "Stored state after the documented browser task; not a live service or staff test",
}
(directory / "verification.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipt, indent=2))
if not receipt["all_checks_passed"]:
    raise SystemExit("Synthetic review verification failed")

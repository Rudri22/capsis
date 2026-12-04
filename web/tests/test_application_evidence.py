import json

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from workflow import demo_tree, pr70
from workflow.application_evidence import grouped_outcomes, paired_student_interval


def test_paired_variation_keeps_multi_request_students_together():
    first = [{"student": 1, "offered": True}, {"student": 1, "offered": True},
             {"student": 2, "offered": False}]
    second = [{"student": 1, "offered": False}, {"student": 1, "offered": False},
              {"student": 2, "offered": True}]
    result = paired_student_interval(first, second, draws=500)
    assert result == paired_student_interval(first, second, draws=500)
    assert result["offer_rate_difference_pp"] == pytest.approx(100 / 3)
    assert result["interval_95_percent_pp"] == [-100, 100]
    assert paired_student_interval(first, first)["interval_95_percent_pp"] == [0, 0]
    with pytest.raises(ValueError, match="same student order"):
        paired_student_interval(first, list(reversed(second)))


def test_small_groups_and_student_identifiers_are_not_shared():
    row = {"offered": True, "exact_crn": True, "standing_guard": False,
           "department_accepted": True}
    rows = [{**row, "student": f"private-{n}", "major": "ECE", "standing": "E4"}
            for n in range(10)]
    rows += [{**row, "student": f"private-small-{n}", "major": "SmallGroup", "standing": "E1"}
             for n in range(9)]
    report = grouped_outcomes(rows)
    assert report["by"]["major"]["groups"][0]["requests"] == 10
    assert report["by"]["major"]["suppressed_small_groups"] == 1
    assert "SmallGroup" not in json.dumps(report)
    assert "private-" not in json.dumps(report)
    group = report["by"]["major"]["groups"][0]
    assert group["department_accepted"] == 10
    assert group["rates_percent"]["department_accepted"] == 100
    assert group["rate_intervals_95_percent"]["unresolved_reviews"] == [0, 0]
    with pytest.raises(ValueError, match="at least ten"):
        grouped_outcomes(rows, minimum=1)


def test_subgroup_pairs_department_outcomes_and_resamples_students_together():
    row = {"major": "ECE", "standing": "E3", "exact_crn": False, "standing_guard": False}
    rows = [{**row, "student": "private-repeat", "offered": False,
             "department_accepted": True} for _ in range(9)]
    rows.append({**row, "student": "private-other", "offered": True,
                 "department_accepted": False})
    result = grouped_outcomes(rows, draws=500)
    group = result["by"]["major"]["groups"][0]
    assert group["requests"] == 10 and group["students"] == 2
    assert group["department_accepted_but_unresolved"] == 9
    assert group["offered_despite_department_rejection"] == 1
    assert group["rates_percent"]["unresolved_reviews"] == 90
    assert group["rates_percent"]["offered_despite_department_rejection"] == 10
    assert group["rate_intervals_95_percent"]["unresolved_reviews"] == [0, 100]
    assert result == grouped_outcomes(rows, draws=500)
    assert "private-" not in json.dumps(result)
    assert "not their cause" in result["interpretation"]
    with pytest.raises(ValueError, match="positive bootstrap"):
        grouped_outcomes(rows, draws=0)


@pytest.mark.django_db
def test_pipeline_audit_exports_aggregates_without_changing_department_state(
    a_request, monkeypatch, tmp_path,
):
    paired = tmp_path / "inputs.json"
    paired.write_text(json.dumps({"requests": {"reference": {}}}), encoding="utf-8")
    outcomes = tmp_path / "department.csv"
    outcomes.write_text(
        "request_id,outcome,placed_crn\n"
        f"reference,placed_requested,{a_request.requested_section.crn}\n", encoding="utf-8",
    )
    monkeypatch.setattr(demo_tree, "PREPARED_INPUTS", paired)
    monkeypatch.setattr(demo_tree, "_roster", lambda term: {"reference": a_request})
    monkeypatch.setattr(pr70, "build", lambda *args, **kwargs: {
        "recommendations": {str(a_request.pk): "requested section"},
        "tree_predictions": {str(a_request.pk): "requested section"},
        "allocations": {str(a_request.pk): {
            "section_id": a_request.requested_section_id, "review": "",
        }}, "paths": {str(a_request.pk): []},
    })
    output = tmp_path / "report"
    audit_before = a_request.term.audit_set.count()
    call_command("audit_pipeline_evidence", term=a_request.term.code,
                 department_decisions=outcomes, output=output)
    shared = (output / "application_evidence.json").read_text(encoding="utf-8")
    report = json.loads(shared)
    assert report["controls"]["complete_tree_allocator_pipeline"] is True
    assert report["controls"]["tree_classifications_preserved"] is True
    assert report["controls"]["department_state_unchanged"] is True
    assert report["summary"]["tree_allocator"]["offers_or_confirmations"] == 1
    assert report["summary"]["tree_allocator"]["preferred_section_offers"] == 1
    assert report["summary"]["tree_allocator"]["other_section_offers"] == 0
    assert report["fresh_timetable_audit"]["new_suggestions_checked"] == 1
    assert report["section_distributions"][a_request.course.code] == {
        "department": {a_request.requested_section.crn: 1},
        "tree_allocator": {a_request.requested_section.crn: 1},
    }
    assert a_request.student.pseudonym not in shared
    assert a_request.term.audit_set.count() == audit_before
    assert not a_request.student.current_sections.exists()
    with pytest.raises(CommandError, match="new output directory"):
        call_command("audit_pipeline_evidence", term=a_request.term.code,
                     department_decisions=outcomes, output=output)
    with pytest.raises(CommandError, match="not paired"):
        call_command("audit_pipeline_evidence", term=a_request.term.code,
                     department_decisions=outcomes, output=tmp_path / "unpaired",
                     prepared_inputs=paired)
    a_request.student.current_sections.add(a_request.requested_section)
    with pytest.raises(CommandError, match="conflicting proposed timetable"):
        call_command("audit_pipeline_evidence", term=a_request.term.code,
                     department_decisions=outcomes, output=tmp_path / "conflicting")

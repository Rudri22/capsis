"""Audit course-first decision intentions from aggregate, out-of-sample results.

This is separate from the website. Confusion matrices cannot establish placement
feasibility, section balance, or human preference. Never turn these counts into
an adjusted accuracy or a claim that the model actually gave students more seats.
"""

import argparse
import hashlib
import json
from pathlib import Path

DECISIONS = ("requested section", "another section", "new section", "rejected")


def assess_fold(fold, model="tree"):
    try:
        metrics = fold["models"][model]
        matrix = metrics["confusion"]
        counts = fold["test_decisions"]
    except (KeyError, TypeError) as exc:
        raise ValueError("Include model confusion matrices and test decision counts.") from exc
    if (
        not isinstance(matrix, list)
        or len(matrix) != 4
        or any(not isinstance(row, list) or len(row) != 4 for row in matrix)
    ):
        raise ValueError("Expected the four-decision confusion matrix in documented order.")
    if any(type(value) is not int or value < 0 for row in matrix for value in row):
        raise ValueError("Confusion counts must be nonnegative whole numbers.")
    if not isinstance(counts, dict) or set(counts) != set(DECISIONS):
        raise ValueError("Expected counts for requested / another / new section / rejected.")
    if any(sum(matrix[i]) != counts[label] for i, label in enumerate(DECISIONS)):
        raise ValueError("Confusion rows do not match the documented decision order/counts.")
    n = sum(map(sum, matrix))
    if not n or metrics.get("requests") != n:
        raise ValueError("Confusion total must match a positive evaluated request count.")
    agreed = sum(matrix[i][i] for i in range(4))
    historical_grants = sum(sum(row) for row in matrix[:3])
    model_grants = sum(sum(row[:3]) for row in matrix)
    both_grant = sum(sum(row[:3]) for row in matrix[:3])
    additional_proposed = sum(matrix[3][:3])
    proposed_denials = sum(row[3] for row in matrix[:3])
    within_grants = both_grant - sum(matrix[i][i] for i in range(3))
    switches = [
        {"historical": DECISIONS[i], "model": DECISIONS[j], "requests": matrix[i][j]}
        for i in range(4)
        for j in range(4)
        if i != j and matrix[i][j]
    ]
    return {
        "evaluated_requests": n,
        "historical_type_agreements": agreed,
        "historical_type_disagreements": n - agreed,
        "type_agreement_percent": 100 * agreed / n,
        "priority_1_course_intentions": {
            "status": "needs_feasibility_and_human_review",
            "historical_grant_labels": historical_grants,
            "model_grant_predictions": model_grants,
            "both_grant": both_grant,
            "both_reject": matrix[3][3],
            "model_grant_historical_reject": additional_proposed,
            "model_reject_historical_grant": proposed_denials,
            "net_proposed_grants": model_grants - historical_grants,
            "binary_grant_agreement_percent": 100 * (both_grant + matrix[3][3]) / n,
        },
        "priority_2_section_balance": {
            "status": "not_measurable_from_decision_types",
            "requires": [
                "exact assigned CRNs",
                "same pre-decision enrollments",
                "verified room/shared limits",
                "same course budgets",
                "complete feasible cohort allocations",
            ],
        },
        "priority_3_requested_section_intentions": {
            "status": "intentions_only_judgment_deferred",
            "common_granted_cohort": both_grant,
            "historical_requested_labels": sum(matrix[0][:3]),
            "model_requested_predictions": sum(matrix[i][0] for i in range(3)),
            "model_requested_historical_other": matrix[1][0] + matrix[2][0],
            "historical_requested_model_other": matrix[0][1] + matrix[0][2],
        },
        "review_queue_counts": {
            "course_grant_disagreements": additional_proposed + proposed_denials,
            "different_positive_action_types": within_grants,
            "switches": switches,
        },
        "overall_quality_verdict": "not_established",
    }


def assess_report(report, model="tree"):
    folds = report.get("folds") if isinstance(report, dict) else None
    if not isinstance(folds, dict) or not folds:
        raise ValueError("Choose an evaluation results.json with named out-of-sample folds.")
    return {
        "model": model,
        "confusion_order": list(DECISIONS),
        "scope": "labelled evaluated requests only; predictions are not confirmed placements",
        "folds_are_separate": True,
        "folds": {name: assess_fold(fold, model) for name, fold in folds.items()},
    }


def markdown(result):
    lines = [
        "# Course-first review of model results",
        "",
        "These are decision-type predictions, not verified seat allocations. No overall",
        "better/worse verdict is established from these aggregates.",
        "",
        "The folds overlap and must not be added together. Backward evaluation is a transfer",
        "diagnostic, not a forward deployment test. Unlabelled requests are outside this report.",
        "",
        "| Evaluation | Requests | Department grant labels | Model grant predictions |",
        "|---|---:|---:|---:|",
    ]
    for name, fold in result["folds"].items():
        c = fold["priority_1_course_intentions"]
        lines.append(
            f"| {name} | {fold['evaluated_requests']} | "
            f"{c['historical_grant_labels']} | {c['model_grant_predictions']} |"
        )
    for name, fold in result["folds"].items():
        c = fold["priority_1_course_intentions"]
        p = fold["priority_3_requested_section_intentions"]
        q = fold["review_queue_counts"]
        lines += [
            "",
            f"## {name}",
            "",
            f"Historical decision-type agreement: {fold['type_agreement_percent']:.1f}%; "
            f"{fold['historical_type_disagreements']} disagreements.",
            "",
            "### Priority 1: course-grant intentions",
            "",
            f"- Both grant the course: {c['both_grant']} requests.",
            f"- Model proposes a grant where the department rejected: "
            f"{c['model_grant_historical_reject']} (requires eligibility/capacity review).",
            f"- Model proposes rejection where the department granted: "
            f"{c['model_reject_historical_grant']} (requires priority/reason review).",
            f"- Net proposed grants: {c['net_proposed_grants']:+d}; "
            "this is not a verified improvement.",
            f"- Agreement on grant versus reject: {c['binary_grant_agreement_percent']:.1f}% "
            "(agreement with history, not independently judged quality).",
            "",
            "### Priority 2: section balance",
            "",
            "Not measurable. Exact CRNs, initial enrollment, shared room constraints, course",
            "allowances and a complete feasible allocation are required for both plans.",
            "",
            "### Priority 3: requested-section intentions",
            "",
            f"Within the same {p['common_granted_cohort']} requests granted by both: "
            f"department requested-section labels {p['historical_requested_labels']}; "
            f"model requested-section predictions {p['model_requested_predictions']}.",
            "These are action labels, not evidence that the requested CRNs actually fit.",
            "The priority-3 judgment remains deferred until priorities 1 and 2 are verified.",
            "",
            "### Human-review queue",
            "",
            f"Review {q['course_grant_disagreements']} course-grant disagreements first, then "
            f"{q['different_positive_action_types']} different positive action types.",
            "Aggregates do not identify these requests; the matching request-level predictions",
            "and request-time evidence are needed to create individual review cards.",
            "",
            "| Historical action | Model action | Requests |",
            "|---|---|---:|",
        ]
        lines += [f"| {s['historical']} | {s['model']} | {s['requests']} |" for s in q["switches"]]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--model", default="tree")
    args = parser.parse_args()
    raw = args.results.read_bytes()
    try:
        result = assess_report(json.loads(raw), args.model)
    except (ValueError, TypeError) as exc:
        parser.error(str(exc))
    result["input_sha256"] = hashlib.sha256(raw).hexdigest()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "priority_review.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (args.out / "priority_review.md").write_text(markdown(result), encoding="utf-8")
    print(args.out / "priority_review.md")


if __name__ == "__main__":
    main()

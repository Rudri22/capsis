"""Blind, stratified staff pilot for graduation need; no fitting or final labels."""

import random
import re

import pandas as pd

from .checklist_inputs import ARCHIVED_SOURCE_KINDS, EVIDENCE_COLUMNS, _instant
from .data import DEV_TERMS
from .graduation_need import (
    FEATURE,
    append_graduation_need,
    cutoff_template,
    graduation_need_template,
    independent_cutoffs,
)
from .trees import ORDER

GROUPS = ("required_reference", "elective_choice_reference", "unclassified_reference")
CONTEXT = (
    "case_id", "term_code", "course", "recorded_major", "recorded_class_level",
    "catalogue_reference_role", "catalogue_possible_areas_not_student_focus",
    "reference_edition", "prediction_cutoff", "cutoff_reference",
)
REVIEW_FIELDS = (
    "review_status", "reviewer_id", "reviewed_at", "historical_outcome_seen",
    "catalogue_applicability_confirmed", "planned_graduation_term_at_cutoff",
    "graduation_timeline_reference", "degree_plan_applies_to_requested_term",
    "remaining_requirement_at_cutoff", "remaining_requirement_status", "remaining_requirement_reference",
    "requested_course_satisfies_requirement",
    "degree_plan_reference",
    "feasible_alternative_available_in_time", "alternative_details", "alternative_reference",
    "graduation_without_course_reason", "graduation_without_course_explanation", "graduation_without_course_reference",
    "personal_focus_area_at_cutoff", "personal_focus_reference", "elective_matches_personal_focus",
    FEATURE, "source_kind", "source_reference", "source_as_of", "available_at", "verified_by",
    "evidence_gaps", "review_notes",
)
MISSING_SUPPORT = frozenset({"", "unknown", "pending", "unverified", "n/a", "na", "none", "null", "not known", "not available", "?"})


def make_pilot(table, programs, *, term=202610, per_stratum=2, seed=49036, cutoffs=None):
    """Sample before review: three catalogue groups x four historical actions.

    Targets only stratify this pilot. They never populate a staff label and never
    appear in staff packets, case IDs or row ordering. Catalogue role is context,
    not individual graduation need. Sampling is per request, not per student.
    """
    if not {"student", "term_code", "course", "major", "class_level", "label_flagged", "decision"} <= set(table):
        raise ValueError("Incomplete pilot request context")
    terms = pd.to_numeric(table.term_code, errors="coerce")
    if (not table.index.is_unique or table.index.isna().any() or not terms.isin(DEV_TERMS).all()
            or (table.index.astype(str).str.strip() == "").any()
            or table.student.isna().any() or table.student.astype(str).str.strip().eq("").any()
            or not table.decision.isin(ORDER).all()):
        raise ValueError("Pilot needs unique recorded development requests and outcomes")
    if term not in (202610, 202620):
        raise ValueError("Pilot uses only development terms covered by the available 2025-26 reference")
    if not isinstance(per_stratum, int) or per_stratum < 1:
        raise ValueError("Cases per stratum must be a positive integer")
    cohort = table.loc[terms.eq(term)].copy()
    if cohort.empty:
        raise ValueError("No development requests in the selected term")
    if not {"major", "course", "role", "area"} <= set(programs):
        raise ValueError("Incomplete programme reference")
    if not programs.role.isin(("required", "focus_area", "restricted_lab")).all():
        raise ValueError("Unrecognized catalogue reference role")
    bindings = independent_cutoffs(table, cutoffs)
    lookup = {(str(major), str(course)): group for (major, course), group
              in programs.groupby(["major", "course"], sort=True)}
    groups, roles, areas = [], [], []
    for row in cohort.itertuples():
        reference = lookup.get((str(row.major), str(row.course)))
        found = set(reference.role) if reference is not None else set()
        role = next((name for name in ("required", "focus_area", "restricted_lab") if name in found), "unclassified")
        groups.append("required_reference" if role == "required" else
                      "elective_choice_reference" if role != "unclassified" else "unclassified_reference")
        roles.append(role)
        areas.append("; ".join(sorted({str(a) for a in reference.area if pd.notna(a) and str(a).strip()}))
                     if reference is not None else "")
    cohort["course_group"] = groups
    cohort["catalogue_reference_role"] = roles
    cohort["catalogue_possible_areas_not_student_focus"] = areas
    rng = random.Random(seed)
    selected, strata = [], []
    for group in GROUPS:
        for outcome in ORDER:
            candidates = sorted(cohort.index[cohort.course_group.eq(group) & cohort.decision.eq(outcome)])
            count = min(per_stratum, len(candidates))
            selected.extend(rng.sample(candidates, count))
            strata.append({"course_group": group, "historical_outcome": outcome,
                           "population_requests": len(candidates), "target_cases": per_stratum,
                           "selected_cases": count, "shortfall": per_stratum - count,
                           "inclusion_probability": count / len(candidates) if candidates else 0.0})
    rng.shuffle(selected)  # opaque sequential case IDs do not encode outcome strata
    key = cohort.loc[selected].copy()
    key["request_id"] = key.index
    key["case_id"] = [f"P{number:03d}" for number in range(1, len(key) + 1)]
    key["recorded_major"] = key.major
    key["recorded_class_level"] = key.class_level
    key["reference_edition"] = "2025-26; individual cohort applicability unverified"
    key["prediction_cutoff"] = [bindings[rid][0].isoformat() if rid in bindings else "" for rid in key.index]
    key["cutoff_reference"] = [bindings[rid][1] if rid in bindings else "" for rid in key.index]
    verifiers = cutoffs.set_index("request_id").cutoff_verified_by if cutoffs is not None else {}
    key["cutoff_verified_by"] = [str(verifiers[rid]) if rid in bindings else "" for rid in key.index]
    # A strict allowlist excludes decisions, uncertainty flags, model inputs and
    # all free-text source annotations that might reveal the historical outcome.
    staff = key[list(CONTEXT)].copy()
    for name in REVIEW_FIELDS:
        staff[name] = "pending" if name == "review_status" else ""
    private = key[["case_id", "request_id", "student", "course_group", "decision", "label_flagged", "cutoff_verified_by"]
                  + [name for name in CONTEXT if name != "case_id"]].copy()
    archive = cutoff_template(key[["student", "term_code", "course"]])
    archive.insert(0, "case_id", key.case_id.to_numpy())
    if cutoffs is not None:
        original = cutoffs.set_index("request_id")
        for number, row in archive.iterrows():
            if row.request_id in bindings:
                for name in ("prediction_cutoff", "cutoff_reference", "cutoff_verified_by"):
                    archive.at[number, name] = str(original.at[row.request_id, name])
    staff = staff.reset_index(drop=True)
    return {"reviewer_A": staff.copy(),
            "reviewer_B": staff.sample(frac=1, random_state=seed + 1).reset_index(drop=True),
            "private_key": private.reset_index(drop=True), "strata": pd.DataFrame(strata),
            "cutoff_template": archive}


def substantive_support_issues(row):
    """Check declared facts, not agreement or authenticity of archive references.

    A six-digit planned graduation term uses the department's ordered term code,
    not a guessed calendar date. Known conclusions need explicit structured
    support. Keep contradictory/incomplete claims intact for evidence review.
    """
    label = str(row[FEATURE])
    if label not in ("0", "1"):
        return []
    issues = []
    planned = str(row["planned_graduation_term_at_cutoff"]).strip()
    if not re.fullmatch(r"\d{6}", planned):
        issues.append("missing_or_invalid_planned_graduation_term")
    elif int(planned) < int(row["term_code"]):
        issues.append("planned_graduation_precedes_requested_term")
    for name in ("graduation_timeline_reference", "remaining_requirement_at_cutoff",
                 "remaining_requirement_reference", "degree_plan_reference"):
        if str(row[name]).strip().casefold() in MISSING_SUPPORT:
            issues.append(f"missing_{name}")
    if row["degree_plan_applies_to_requested_term"] != "yes":
        issues.append("degree_plan_applicability_not_confirmed")
    if row["source_kind"] not in ARCHIVED_SOURCE_KINDS:
        issues.append("unsupported_archived_source_kind")
    status = row["remaining_requirement_status"]
    alternative = row["feasible_alternative_available_in_time"]
    if status not in ("outstanding", "satisfied", "not_applicable"):
        issues.append("remaining_requirement_status_not_established")
    if alternative not in ("yes", "no", "not_applicable"):
        issues.append("alternative_assessment_not_established")
    if label == "1":
        if status != "outstanding":
            issues.append("yes_requires_an_outstanding_requirement")
        if row["requested_course_satisfies_requirement"] != "yes":
            issues.append("requested_course_requirement_match_not_established")
        if alternative == "yes":
            issues.append("yes_contradicted_by_timely_alternative")
        elif alternative != "no":
            issues.append("yes_requires_explicit_absence_of_timely_alternative")
        for name in ("alternative_details", "alternative_reference"):
            if str(row[name]).strip().casefold() in MISSING_SUPPORT:
                issues.append(f"missing_{name}")
        if any(str(row[name]).strip() for name in (
                "graduation_without_course_reason", "graduation_without_course_explanation",
                "graduation_without_course_reference")):
            issues.append("yes_conflicts_with_graduation_without_course_basis")
    else:
        reason = row["graduation_without_course_reason"]
        for name in ("graduation_without_course_explanation", "graduation_without_course_reference"):
            if str(row[name]).strip().casefold() in MISSING_SUPPORT:
                issues.append(f"missing_{name}")
        if reason == "feasible_alternative":
            if status != "outstanding" or alternative != "yes":
                issues.append("no_alternative_basis_conflicts_with_requirement_or_alternative_status")
            if row["requested_course_satisfies_requirement"] != "yes":
                issues.append("requested_course_requirement_match_not_established")
            for name in ("alternative_details", "alternative_reference"):
                if str(row[name]).strip().casefold() in MISSING_SUPPORT:
                    issues.append(f"missing_{name}")
        elif reason in ("requirement_already_met", "not_needed_for_degree"):
            expected = "satisfied" if reason == "requirement_already_met" else "not_applicable"
            if status != expected or alternative != "not_applicable":
                issues.append("no_degree_basis_conflicts_with_requirement_or_alternative_status")
            if reason == "not_needed_for_degree" and row["requested_course_satisfies_requirement"] != "no":
                issues.append("no_degree_basis_needs_explicit_course_requirement_mismatch")
        else:
            issues.append("documented_graduation_without_course_basis_not_established")
    return issues


def _checked_review(key, review):
    if (not {"case_id", *CONTEXT, *REVIEW_FIELDS} <= set(review)
            or review.case_id.duplicated().any() or set(review.case_id) != set(key.index)):
        raise ValueError("Reviewer cases/schema differ from the sealed pilot")
    review = review.set_index("case_id").loc[key.index].fillna("").copy()
    for name in CONTEXT[1:]:
        if not review[name].astype(str).equals(key[name].astype(str)):
            raise ValueError("Read-only reviewer context changed or belongs to a different pilot")
    if not review.review_status.isin(("", "pending", "reviewed")).all():
        raise ValueError("Review status must be pending or reviewed")
    if not review[FEATURE].isin(("", "0", "1")).all():
        raise ValueError("Staff value must be 1, 0 or blank")
    complete = review.review_status.eq("reviewed")
    if (review[FEATURE].ne("") & ~complete).any():
        raise ValueError("A populated staff value needs completed review status")
    support_issues = pd.Series("", index=review.index, dtype=str)
    for row in review.loc[complete].itertuples():
        if not str(row.reviewer_id).strip() or not str(row.reviewed_at).strip():
            raise ValueError("Completed reviews need reviewer identity and timezone-aware review time")
        _instant(row.reviewed_at)
        if row.historical_outcome_seen not in ("yes", "no"):
            raise ValueError("Record whether the reviewer had seen the historical outcome")
        if not getattr(row, FEATURE) and not str(row.evidence_gaps).strip():
            raise ValueError("A reviewed unknown needs a recorded evidence gap")
    for case_id in review.index[complete]:
        support_issues.at[case_id] = "; ".join(substantive_support_issues(review.loc[case_id]))
    eligible = complete & support_issues.eq("")
    people = set(review.loc[complete, "reviewer_id"].astype(str).str.strip().str.casefold())
    if len(people) > 1:
        raise ValueError("Use one independent reviewer per review file")
    # Reuse real evidence validation against cutoffs sealed before these reviews.
    identity = key.set_index("request_id")[["student", "term_code", "course"]]
    evidence = graduation_need_template(identity).set_index("request_id")
    archives = cutoff_template(identity).set_index("request_id")
    for case_id, row in review.iterrows():
        rid = key.at[case_id, "request_id"]
        for name in ("prediction_cutoff", "cutoff_reference"):
            archives.at[rid, name] = str(key.at[case_id, name])
        archives.at[rid, "cutoff_verified_by"] = key.at[case_id, "cutoff_verified_by"]
        if not eligible.at[case_id] or not row[FEATURE]:
            continue
        evidence.at[rid, "value"] = row[FEATURE]
        for name in EVIDENCE_COLUMNS:
            if name in ("request_id", "student", "term_code", "course", "feature", "value"):
                continue
            evidence.at[rid, name] = (str(key.at[case_id, name]) if name in ("prediction_cutoff", "cutoff_reference")
                                      else row[name])
    validated, _ = append_graduation_need(identity, evidence.reset_index(), cutoffs=archives.reset_index())
    for case_id in review.index[eligible & review[FEATURE].ne("")]:
        if pd.isna(validated.at[key.at[case_id, "request_id"], FEATURE]):
            raise ValueError("Known staff labels require an independently frozen cutoff before review")
    return review, complete, people, eligible, support_issues


def compare_reviews(private_key, reviewer_a, reviewer_b):
    """Descriptive inter-rater checks only; never create consensus training labels."""
    if (private_key.case_id.duplicated().any() or private_key.request_id.duplicated().any()):
        raise ValueError("Sealed pilot identities must be unique")
    key = private_key.set_index("case_id").fillna("")
    a, done_a, people_a, eligible_a, issues_a = _checked_review(key, reviewer_a)
    b, done_b, people_b, eligible_b, issues_b = _checked_review(key, reviewer_b)
    if people_a & people_b:
        raise ValueError("The two review files need different independent reviewers")
    paired = done_a & done_b
    blind = paired & a.historical_outcome_seen.eq("no") & b.historical_outcome_seen.eq("no")
    eligible_pair = blind & eligible_a & eligible_b
    known = eligible_pair & a[FEATURE].ne("") & b[FEATURE].ne("")
    agreement = a[FEATURE].eq(b[FEATURE])

    def rate(mask):
        return float(agreement.loc[mask].mean()) if mask.any() else None

    summary = {"cases": len(key), "reviewer_A_completed": int(done_a.sum()),
               "reviewer_B_completed": int(done_b.sum()), "paired_completed": int(paired.sum()),
               "paired_blind": int(blind.sum()), "excluded_outcome_seen": int((paired & ~blind).sum()),
               "paired_substantively_eligible": int(eligible_pair.sum()),
               "excluded_substantive_support": int((blind & ~eligible_pair).sum()),
               "reviewer_A_incomplete_or_contradictory": int((done_a & ~eligible_a).sum()),
               "reviewer_B_incomplete_or_contradictory": int((done_b & ~eligible_b).sum()),
               "agreement_including_reviewed_unknown": rate(eligible_pair), "paired_known": int(known.sum()),
               "agreement_on_paired_known": rate(known), "training_labels_created": 0}
    coverage = []
    for name, review, complete, eligible in (("A", a, done_a, eligible_a), ("B", b, done_b, eligible_b)):
        for (term, outcome), group in key.groupby(["term_code", "decision"], sort=True):
            ids = group.index
            labels = review.loc[ids, FEATURE]
            done = complete.loc[ids]
            supported = eligible.loc[ids]
            coverage.append({"reviewer": name, "term_code": str(term), "historical_outcome": outcome,
                             "cases": len(ids), "completed": int(done.sum()), "pending": int((~done).sum()),
                             "claimed_yes": int((done & labels.eq("1")).sum()),
                             "claimed_no": int((done & labels.eq("0")).sum()),
                             "yes": int((supported & labels.eq("1")).sum()), "no": int((supported & labels.eq("0")).sum()),
                             "incomplete_or_contradictory": int((done & ~supported).sum()),
                             "unknown_after_review": int((done & labels.eq("")).sum())})
    queue = key[["request_id", "student", "term_code", "course", "decision"]].copy()
    queue["reviewer_A_value"] = a[FEATURE]
    queue["reviewer_B_value"] = b[FEATURE]
    queue["reviewer_A_support_issues"] = issues_a
    queue["reviewer_B_support_issues"] = issues_b
    queue["reviewer_A_substantively_eligible"] = eligible_a
    queue["reviewer_B_substantively_eligible"] = eligible_b
    queue["independently_reviewed_blind_pair"] = blind
    queue["requires_adjudication_or_more_evidence"] = ~known | ~agreement
    queue["adjudicated_value"] = ""  # agreement is not an automatic factual label
    return summary, pd.DataFrame(coverage), queue.reset_index()

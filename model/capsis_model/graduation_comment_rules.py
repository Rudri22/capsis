"""Explicit comment-based graduation-need claims; no inference from silence or standing."""

import re

POLICY = "request_linked_student_master_notes_v3"


def assess_source_comment(source_row, course):
    """Use the original student form for automatic claims; retain other sources for review."""
    if source_row["source_kind"] != "student_master_notes":
        return "", "source_authorship_unverified_manual_review"
    return assess_comment(source_row["source_text"], course)


def assess_comment(text, course):
    """Return a conservative claim value and reason, not historical availability.

    Request-linked declarations are sufficient under Karen's instruction. Rules
    intentionally leave wording outside these explicit patterns for human review.
    They do not authenticate authorship, dates, student identity or documents.
    """
    normalized = re.sub(r"[\u2018\u2019\ufffd]", "'", str(text)).casefold()
    normalized = re.sub(r"\s+", " ", normalized).strip()
    if not normalized:
        return "", "empty_comment"
    # Treat the explicitly described bare course number as a number, so
    # wording such as "and 332" cannot become a course code with prefix "AND".
    last_fall = re.search(
        r"\bit is my last fall and (\d{3}[a-z]?) is only (?:given|offered) in fall "
        r"so i (?:should|must|need to) take it\b", normalized,
    )
    mentioned = {
        f"{m[1].upper()} {m[2].upper()}"
        for m in re.finditer(r"\b([a-z]{3,4})\s*(\d{3}[a-z]?)\b", normalized)
        if not (last_fall and m.span(2) == last_fall.span(1))
    }
    wanted = re.sub(r"\s+", " ", course.strip()).upper()
    if mentioned and wanted not in mentioned:
        return "", "mentions_other_course_manual_review"
    if len(mentioned) > 1:
        return "", "multiple_courses_manual_review"
    if re.search(r"\b(?:if i (?:were|was)|suppos(?:e|ing)|for example|e\.g\.)\b", normalized):
        return "", "hypothetical_manual_review"
    # Degree level and graduate admission are different from finishing a degree.
    normalized = re.sub(
        r"\b(?:undergraduate|postgraduate|graduate) (?:students?|courses?|programs?|studies|admission|school|level)\b",
        "degree_level_context", normalized,
    )

    no_patterns = (
        r"\b(?:i (?:can|will)|student (?:can|will)) graduate (?:on time )?without (?:this|the) (?:course|class)\b",
        r"\b(?:this|the) (?:course|class) is (?:not needed|not required|unnecessary) (?:for|to) (?:my |the student's )?graduat",
        r"\bi (?:do not|don't) need (?:this|the) (?:course|class) (?:for|to) graduat",
    )
    yes_patterns = (
        r"\b(?:i |student )?(?:need|needs|must|have to|has to)\b.{0,160}\b(?:course|class|eece\s*\d{3}[a-z]?)\b.{0,100}\b(?:to|for|in order to)\b.{0,30}\bgraduat(?:e|ion|ing)\b",
        r"\b(?:i |student )?(?:need|needs|must|have to|has to)\b.{0,160}\b(?:course|class|eece\s*\d{3}[a-z]?)\b.{0,100}\b(?:be able to|avoid delaying)\b.{0,30}\bgraduat(?:e|ion|ing)\b",
        r"\b(?:might|may|will|would|could) graduate late\b.{0,80}\bif\b.{0,45}\b(?:don't|do not|cannot|can't|not)\b.{0,30}\b(?:take|get|register)\b",
        r"\b(?:can't|cannot|won't|will not|unable to) graduate\b.{0,80}\bwithout (?:this|the) (?:course|class)\b",
        r"\b(?:this is|it is|it's) my (?:last|final) semester\b.{0,100}\b(?:need|have to|must)\b.{0,80}\b(?:course|class|take)\b",
        r"\b(?:this|the) (?:course|class) is (?:needed|required|necessary) (?:for|to) (?:my |the student's )?graduat",
    )
    no = any(re.search(pattern, normalized) for pattern in no_patterns)
    # Remove explicit No phrases before checking for an independent Yes claim.
    positive_text = normalized
    for pattern in no_patterns:
        positive_text = re.sub(pattern, " ", positive_text)
    yes = any(re.search(pattern, positive_text) for pattern in yes_patterns)
    # A request-linked last-opportunity declaration can express graduation timing
    # without using the word "graduate". Check the stated course number explicitly.
    if last_fall and last_fall[1].upper() != wanted.split()[-1]:
        return "", "mentions_other_course_manual_review"
    yes = yes or bool(last_fall)
    if no and yes:
        return "", "contradictory_wording_manual_review"
    if no:
        return "0", "explicit_no_graduation_need_declaration"
    if yes:
        # Prevent negated positive constructions from being accepted as Yes.
        if re.search(r"\b(?:don't|do not|does not|doesn't|not) (?:really )?(?:need|needs|needed|have to|required|necessary)\b", normalized):
            return "", "negated_need_manual_review"
        return "1", "explicit_graduation_need_declaration"
    return "", "no_explicit_graduation_need_statement"


def combine_claims(values):
    """Disagreement or silence never becomes a known answer."""
    known = {value for value in values if value in {"0", "1"}}
    if len(known) > 1:
        return "", "conflicting_source_claims_manual_review"
    if known:
        return next(iter(known)), "explicit_comment_claim"
    return "", "no_supported_comment_claim"

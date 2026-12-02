"""Explicit eligibility facts; curriculum requirements are not major prohibitions."""

ALIASES = ({"CCE", "ECMP"}, {"ECE", "EECE"}, {"CSE"})


def major_matches(student_major, allowed_majors):
    """None means unknown student major, an empty list means no major restriction."""
    allowed = {str(v).upper().strip() for v in allowed_majors}
    if not allowed:
        return True
    if not student_major:
        return None
    value = str(student_major).upper().strip()
    return value in allowed or any(value in group and allowed & group for group in ALIASES)


def major_restriction_reason(student_major, allowed_majors, *, approved_exception=False):
    if approved_exception:
        return ""
    result = major_matches(student_major, allowed_majors)
    if result is None:
        return "Verify the student's major before placing them in this restricted section."
    if not result:
        return "Section is restricted to majors: " + ", ".join(allowed_majors) + "."
    return ""

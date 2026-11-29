"""Record the department priority facts without giving the tree a semester input."""


def priority_context(*, semester_type, class_level, technical_elective, clash):
    if semester_type not in ("spring", "fall", None):
        raise ValueError("Semester must be spring, fall, or unknown")
    if class_level not in ("E1", "E2", "E3", "E4", "graduate", None):
        raise ValueError("Unrecognized class level")
    for flag in (technical_elective, clash):
        if flag is not None and type(flag) is not bool:
            raise ValueError("Evidence must be true, false, or unknown")
    # In Fall, the Spring-specific priority is false regardless of class level;
    # this does not infer or change the student's unknown class.
    spring_e4 = (False if semester_type == 'fall' else
                 None if semester_type is None or class_level is None else
                 class_level == 'E4')
    fall_e4 = None if semester_type == 'fall' and class_level is None else (semester_type == 'fall' and class_level == 'E4')
    return {"spring_e4": spring_e4, "spring_e4_priority": None if spring_e4 is None else int(spring_e4),
            "fall_e4": fall_e4,
            "technical_elective": technical_elective,
            "clash": clash}


def priority_score(context, request_count):
    """Encode approved priorities after PR #53's access objective.

    The multiplier prevents all clash tie-breaks together from outweighing one
    additional Spring E4 placement. Elective status does not break an E4 tie.
    """
    if type(request_count) is not int or request_count < 1:
        raise ValueError("A positive request count is required")
    if context["spring_e4"] is None or context["clash"] is None:
        return None
    return (int(context["spring_e4"]) * (request_count + 1) ** 2 +
            int(context.get('fall_e4') is True) * (request_count + 1) + int(not context["clash"]))


"""An editable department questionnaire, separate from historical form definitions."""

CHOICES = {
    "major": [(v, v) for v in ("CCE", "ECE", "CSE", "Other")],
    "year_level": [
        ("SO", "Sophomore (SO)"),
        ("JR", "Junior (JR)"),
        ("SR", "Senior (SR)"),
        ("S4", "Fourth-Year Senior (S4)"),
        ("GR", "Graduate (GR)"),
        ("PH", "PhD (PH)"),
        ("Other", "Other"),
    ],
    "request_purpose": [
        ("capacity", "The section is full"),
        ("section_change", "I need to change sections"),
        ("conflict", "I have a timetable conflict"),
        ("other", "Another registration issue"),
    ],
    "repeat_status": [
        ("first_time", "No, this is my first time taking it"),
        ("failed", "Yes, I previously failed it"),
        ("withdrew", "Yes, I previously withdrew from it"),
        ("improve", "Yes, I am repeating it to improve my grade"),
    ],
    "required_this_term": [("yes", "Yes"), ("no", "No"), ("unsure", "Not sure")],
    # Relative to the requested semester, so answers compare across terms.
    "graduation_term": [
        ("this_term", "At the end of this semester"),
        ("next_term", "At the end of the next semester"),
        ("later", "Later"),
        ("unsure", "Not sure"),
    ],
    "schedule_status": [
        ("listed", "I will list my currently registered courses below"),
        ("empty", "I am not registered in any sections yet"),
    ],
    "confirmation": [("yes", "I have checked my answers and understand a seat is not guaranteed")],
}

NEW_QUESTIONS = {
    "student_id": ("Student ID", "Enter your 9-digit university student ID.", True),
    "major": ("Major", "Choose your current major.", True),
    "year_level": (
        "Class standing",
        "Choose your class standing in the semester you are requesting.",
        True,
    ),
    "request_purpose": ("What do you need?", "Choose the purpose of this request.", True),
    "current_section": (
        "Section you currently hold for this course",
        "Required when requesting a section change. Leave blank if you do not hold a section.",
        False,
    ),
    "alternative_sections": (
        "Other sections you would accept",
        "Optional. Choose alternatives for the same course. Blank means no stated alternatives.",
        False,
    ),
    "schedule_status": (
        "Current registration",
        "This is your schedule at request time, before a decision on this request.",
        True,
    ),
    "current_schedule": (
        "Your currently registered sections",
        "Add your registered sections from any department. "
        "List courses missing from the catalog in the next question. "
        "Do not select a requested section unless you already hold it.",
        False,
    ),
    "other_courses": (
        "Other registered courses and meeting times",
        "For courses missing from the catalog, list course, days and start/end times. "
        "Leave blank if none.",
        False,
    ),
    "repeat_status": ("Are you repeating this course?", "No previous grade is needed.", True),
    "required_this_term": ("Is this course required for you this semester?", "", True),
    "graduation_term": (
        "When do you expect to graduate?",
        "Counted from the semester you are requesting.",
        True,
    ),
    "confirmation": ("Review and confirm", "Check your answers before submitting.", True),
}

GROUPS = [
    ("Student details", ["student_id", "major", "year_level"]),
    (
        "Course request",
        [
            "course",
            "request_purpose",
            "error_type",
            "current_section",
            "requested_section",
            "alternative_sections",
        ],
    ),
    ("Current schedule", ["schedule_status", "current_schedule", "other_courses"]),
    (
        "Supporting details",
        ["repeat_status", "required_this_term", "graduation_term", "has_petition", "reason"],
    ),
    ("Review", ["confirmation"]),
]


def question_choices(schema):
    choices = dict(CHOICES)
    if not schema.get("class_standing_codes"):
        choices["year_level"] = [(v, v) for v in ("E1", "E2", "E3", "E4", "Graduate", "Other")]
    return choices


def default_schema():
    return {
        "department_schedules": True,
        "class_standing_codes": True,
        "fields": {
            # Petition and preferred section match the training data: past forms asked for a
            # petition (most pre-requisite requests had one) and always named a section.
            "has_petition": {
                "label": "Have you submitted a petition for this course?",
                "help_text": "Needed for a pre-requisite / test score error.",
                "enabled": True,
                "required": False,
            },
            "requested_section": {
                "label": "Preferred section",
                "help_text": "Choose the section you tried to register in.",
                "enabled": True,
                "required": True,
            },
            "reason": {"enabled": False, "required": False},
            "error_type": {
                "label": "Registration error, if shown",
                "help_text": "Choose the message shown by registration, or No registration error.",
                "required": True,
                "enabled": True,
            },
            **{
                key: {
                    "label": label,
                    "help_text": help_text,
                    "required": required,
                    "enabled": key
                    not in {
                        "alternative_sections",
                        "schedule_status",
                        "current_schedule",
                        "other_courses",
                    },
                }
                for key, (label, help_text, required) in NEW_QUESTIONS.items()
            },
        },
        "questions": [],
    }

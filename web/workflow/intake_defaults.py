"""An editable department questionnaire, separate from historical form definitions."""

CHOICES = {
    "major": [(v, v) for v in ("ECE", "CCE", "CSE", "Other")],
    "year_level": [
        ("SO", "Sophomore (SO)"),
        ("JR", "Junior (JR)"),
        ("SR", "Senior (SR)"),
        ("S4", "Fourth-Year Senior (S4)"),
        ("GR", "Graduate (GR)"),
        ("PH", "PhD (PHD)"),
        ("Other", "Other"),
    ],
    "request_purpose": [
        ("capacity", "The section is full"),
        ("section_change", "I need to change sections"),
        ("other", "Another registration issue"),
    ],
    "any_section": [
        ("yes", "Yes, I can take any section"),
        ("no", "No, use my preferred sections"),
    ],
    "repeat_status": [
        ("first_time", "No, this is my first time taking it"),
        ("failed", "Yes, I previously failed it"),
        ("withdrew", "Yes, I previously withdrew from it"),
        ("improve", "Yes, I am repeating it to improve my grade"),
    ],
    "required_this_term": [("yes", "Yes"), ("no", "No"), ("unsure", "Not sure")],
    "schedule_status": [
        ("listed", "I will list my currently registered courses below"),
        ("empty", "I am not registered in any sections yet"),
    ],
    "confirmation": [("yes", "I have checked my answers and understand a seat is not guaranteed")],
}

# Optional department questions remain available in the editor and in saved forms.
MODEL_INTAKE_OPTIONAL_QUESTIONS = {
    "mobile_number",
    "repeat_status",
    "required_this_term",
    "graduation_term",
}

NEW_QUESTIONS = {
    "student_id": ("ID No.", "Enter your 9-digit university student ID.", True),
    "mobile_number": ("Mobile No.", "Include your country code, for example +961 3 123 456.", True),
    "major": ("Major", "Choose your current major.", True),
    "year_level": ("Class", "Choose the class standing shown in AUBsis.", True),
    "request_purpose": ("What do you need?", "Choose the purpose of this request.", True),
    "current_section": (
        "Section you currently hold for this course",
        "Required when requesting a section change. Leave blank if you do not hold a section.",
        False,
    ),
    "any_section": (
        "Can you take any section of this course?",
        "Choose Yes only if you are willing to take any section the department can offer.",
        False,
    ),
    "preferred_sections": (
        "Preferred CRNs",
        "Select all sections you would accept for this course.",
        False,
    ),
    "petition_number": ("Petition number", "Required if you submitted a petition.", False),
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
        "Expected graduation semester",
        "For example, Spring 2026–2027. Enter Not sure if you do not know yet.",
        True,
    ),
    "confirmation": ("Review and confirm", "Check your answers before submitting.", True),
}

GROUPS = [
    ("Student details", ["student_id", "mobile_number", "major", "year_level"]),
    (
        "Course request",
        [
            "course",
            "request_purpose",
            "error_type",
            "current_section",
            "any_section",
            "requested_section",
            "preferred_sections",
            "alternative_sections",
            "has_petition",
            "petition_number",
        ],
    ),
    ("Current schedule", ["schedule_status", "current_schedule", "other_courses"]),
    (
        "Supporting details",
        ["repeat_status", "required_this_term", "graduation_term"],
    ),
    ("Review", ["reason", "confirmation"]),
]


def question_choices(schema):
    choices = dict(CHOICES)
    if not schema.get("class_standing_codes"):
        choices["year_level"] = [(v, v) for v in ("E1", "E2", "E3", "E4", "Graduate", "Other")]
    if schema.get("department_questionnaire"):
        choices["major"] = [(v, v) for v in ("ECE", "ECMP", "ECMP/CSEN")]
        choices["year_level"] = [(v, label) for v, label in choices["year_level"] if v != "Other"]
    return choices


def default_schema():
    return {
        "department_schedules": True,
        "class_standing_codes": True,
        "department_questionnaire": True,
        "student_id_range": [201400000, 202899999],
        "fields": {
            "has_petition": {"enabled": True, "required": False},
            "reason": {
                "enabled": True,
                "required": False,
                "label": "Note (optional)",
                "help_text": "Up to 500 characters.",
            },
            "error_type": {
                "label": "Type of restriction error",
                "help_text": "Choose the message shown by registration, or No registration error.",
                "required": True,
                "enabled": True,
            },
            "course": {"label": "Course no.", "help_text": "Search for the course you need."},
            "requested_section": {
                "label": "CRN / section",
                "enabled": False,
                "help_text": "Choose the CRN of the section you prefer.",
            },
            **{
                key: {
                    "label": label,
                    "help_text": help_text,
                    "required": required,
                    "enabled": key
                    not in MODEL_INTAKE_OPTIONAL_QUESTIONS
                    | {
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

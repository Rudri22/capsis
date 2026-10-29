"""The two CAP-SIS roles and what each may do.

Permissions are checked on the server for every page and action (never only by hiding buttons).
"""

STAFF = "Staff"
ADMIN = "Admin"

# Permission codenames (app_label.codename) per role.
STAFF_PERMISSIONS = [
    "core.view_request",
    "core.view_suggestion",
    "core.view_section",
    "core.decide_request",
    "core.export_data",
]

ADMIN_PERMISSIONS = STAFF_PERMISSIONS + [
    "core.upload_data",
    "core.generate_suggestions",
    "core.view_decision",  # audit log
    "core.view_importhistory",
    "core.view_exportlog",
    "core.add_term",
    "core.change_term",
    "core.add_course",
    "core.change_course",
    "core.add_section",
    "core.change_section",
]

ROLE_PERMISSIONS = {STAFF: STAFF_PERMISSIONS, ADMIN: ADMIN_PERMISSIONS}

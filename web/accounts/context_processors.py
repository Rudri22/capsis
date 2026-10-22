from .roles import ADMIN, STAFF


def roles(request):
    """Expose the user's role to templates (for showing menu items; the server still checks)."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {"user_role": None}
    names = set(user.groups.values_list("name", flat=True))
    role = ADMIN if (ADMIN in names or user.is_superuser) else STAFF if STAFF in names else None
    return {"user_role": role}

from django.contrib.auth.models import Group, Permission

from .roles import ROLE_PERMISSIONS


def ensure_roles(verbosity: int = 0) -> None:
    """Create the Staff and Admin groups and (re)assign their permissions. Safe to run repeatedly."""
    for role, perms in ROLE_PERMISSIONS.items():
        group, _ = Group.objects.get_or_create(name=role)
        resolved = []
        for perm in perms:
            app_label, codename = perm.split(".")
            try:
                resolved.append(
                    Permission.objects.get(content_type__app_label=app_label, codename=codename)
                )
            except Permission.DoesNotExist:
                if verbosity:
                    print(f"  ! permission {perm} not found yet (run migrate first)")
        group.permissions.set(resolved)
        if verbosity:
            print(f"  {role}: {len(resolved)} permissions")

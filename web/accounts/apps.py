from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _create_roles(sender, **kwargs):
    # Run once core's permissions exist (Django creates them in core's own post_migrate step,
    # which is connected earlier, so it runs before this handler).
    if sender.name not in ("core", "workflow"):
        return
    from .setup import ensure_roles

    ensure_roles()


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"

    def ready(self):
        # Staff and Admin groups exist automatically after every `migrate`.
        post_migrate.connect(_create_roles, dispatch_uid="capsis_create_roles")

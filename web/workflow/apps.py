from django.apps import AppConfig


class WorkflowConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "workflow"

    def ready(self):
        import os
        import sys

        from django.conf import settings

        if (
            settings.DEBUG
            and settings.CELERY_TASK_ALWAYS_EAGER
            and "runserver" in sys.argv
            and ("--noreload" in sys.argv or os.environ.get("RUN_MAIN") == "true")
        ):
            from .local_intake_runner import start

            start()

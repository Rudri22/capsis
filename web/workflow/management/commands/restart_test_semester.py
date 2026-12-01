"""Restart an empty local test semester without deleting its identity/pairing."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from core.models import Term
from workflow.test_reset import inspect_reset, restart_empty_setup


class Command(BaseCommand):
    help = "Preview or restart an empty local semester, preserving its ID and RESIS connection."

    def add_arguments(self, parser):
        parser.add_argument("--code", required=True)
        parser.add_argument("--confirm-name", required=True)
        parser.add_argument("--actor", required=True)
        parser.add_argument("--apply", action="store_true")
        parser.add_argument(
            "--reset-form",
            action="store_true",
            help="Restore standard questions and require form preparation again.",
        )
        parser.add_argument(
            "--archive-intake",
            action="store_true",
            help="Clear backed-up local copies; retain Google originals and cursor.",
        )
        parser.add_argument(
            "--recreate",
            action="store_true",
            help="Clear test history and reserve the identity for Create semester.",
        )

    def handle(self, *args, **options):
        try:
            term = Term.objects.get(code=options["code"])
            actor = get_user_model().objects.get(username=options["actor"])
            inspect_reset(
                term, actor, options["confirm_name"], archive_intake=options["archive_intake"]
            )
            if not options["apply"]:
                self.stdout.write(f"Preview: restart {term.name} (ID {term.pk}); nothing changed.")
                return
            if connection.vendor != "sqlite":
                raise CommandError("Automatic test backups require a local SQLite database.")
            database = Path(connection.settings_dict["NAME"]).resolve()
            if not database.is_file():
                raise CommandError("A persistent local database is required for a verified backup.")
            folder = Path(settings.BASE_DIR).parent / ".local" / "backups"
            folder.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
            backup = folder / f"before-test-restart-{term.code}-{stamp}.sqlite3"
            try:
                with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as source:
                    with sqlite3.connect(backup) as target:
                        source.backup(target)
                        if target.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                            raise CommandError("Backup verification failed; reset cancelled.")
            except (sqlite3.Error, OSError) as exc:
                raise CommandError(
                    "Backup could not be verified; no test data was cleared."
                ) from exc
            term = restart_empty_setup(
                term.pk,
                actor,
                options["confirm_name"],
                reset_form=options["reset_form"],
                archive_intake=options["archive_intake"],
                recreate=options["recreate"],
            )
            self.stdout.write(
                self.style.SUCCESS(
                    f"Restarted {term.name}; kept ID {term.pk} and RESIS pairing. Backup: {backup}"
                )
            )
        except (Term.DoesNotExist, get_user_model().DoesNotExist) as exc:
            raise CommandError("The exact semester code and administrator must exist.") from exc
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc

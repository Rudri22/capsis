"""Restore original note text to matching archived requests, without changing decisions."""

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Term
from workflow import demo_tree
from workflow.setup_models import StudentSubmission


class Command(BaseCommand):
    help = "Restore verified original notes keyed by stable replay reference; no overwrite."

    def add_arguments(self, parser):
        parser.add_argument("--term", required=True)
        parser.add_argument("--notes-file", required=True, type=Path)

    @transaction.atomic
    def handle(self, *args, **options):
        try:
            term = Term.objects.get(code=options["term"])
            notes = json.loads(options["notes_file"].read_bytes())
            if not isinstance(notes, dict) or any(
                not isinstance(key, str) or not isinstance(note, str) for key, note in notes.items()
            ):
                raise CommandError("Expected original notes keyed by stable request reference.")
            roster = demo_tree._roster(term)
            if not roster:
                raise CommandError("No verified archived request cohort is linked to this term.")
            if any(not key.startswith(term.code + "-") for key in notes):
                raise CommandError("The source note references belong to another semester.")
            updated = retained = 0
            for reference, row in roster.items():
                note = notes.get(reference, "").strip()
                if not note:
                    continue
                submission = StudentSubmission.objects.select_for_update().get(request=row)
                if submission.student_notes:
                    retained += 1
                    continue
                submission.reason = note
                submission.save(update_fields=["reason"])
                updated += 1
            self.stdout.write(json.dumps({"restored": updated, "existing_notes_preserved": retained,
                                          "source_references_not_in_cohort": len(set(notes) -
                                                                                 set(roster))}))
        except (Term.DoesNotExist, OSError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

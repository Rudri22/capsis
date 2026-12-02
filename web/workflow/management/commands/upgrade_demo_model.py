from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from core.models import Term
from workflow import demo_tree, services


class Command(BaseCommand):
    help = "Upgrade the prepared Fall demo model while retaining department review history."

    def add_arguments(self, parser):
        parser.add_argument("--term", required=True)
        parser.add_argument("--actor", required=True)

    def handle(self, *args, **options):
        try:
            term = Term.objects.get(code=options["term"])
            actor = get_user_model().objects.get(username=options["actor"], is_active=True)
            before = demo_tree.review_records(term)
            demo_tree.generate(term, actor, upgrade=True)
            if demo_tree.review_records(term) != before:
                raise CommandError("Department review preservation failed")
        except (Term.DoesNotExist, get_user_model().DoesNotExist, services.WorkflowError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(
            f"{term.name}: {demo_tree.MODEL_NAME}, {demo_tree.ALLOCATOR_REVISION}; "
            f"{len(before)} department reviews retained."
        ))

from django.core.management.base import BaseCommand

from accounts.setup import ensure_roles


class Command(BaseCommand):
    help = "Create or refresh the Staff and Admin groups and their permissions."

    def handle(self, *args, **options):
        ensure_roles(verbosity=1)
        self.stdout.write(self.style.SUCCESS("Roles are up to date."))

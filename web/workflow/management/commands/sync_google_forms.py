"""Run once or keep a local sync worker active without public callbacks."""

import time

from django.core.management.base import BaseCommand, CommandError

from workflow.tasks import copy_connected_forms


class Command(BaseCommand):
    help = "Copy Google Forms responses; use --watch for automatic local synchronization."

    def add_arguments(self, parser):
        parser.add_argument("--term", type=int)
        parser.add_argument("--watch", action="store_true")
        parser.add_argument("--interval", type=int, default=60)

    def handle(self, *args, **options):
        if not 15 <= options["interval"] <= 3600:
            raise CommandError("Interval must be between 15 and 3600 seconds.")
        try:
            while True:
                result = copy_connected_forms(options["term"])
                self.stdout.write(
                    f"Copied {result['copied']}; loaded {result['loaded']}; "
                    f"connections needing attention {result['failed']}."
                )
                if not options["watch"]:
                    return
                time.sleep(options["interval"])
        except KeyboardInterrupt:
            self.stdout.write("Google response sync stopped.")

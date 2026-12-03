"""Development-only clock; production uses the existing Celery Beat task."""

import logging
import threading

from django.db import close_old_connections

_started = False


def start():
    global _started
    if _started:
        return
    _started = True

    def run():
        from .tasks import copy_connected_forms

        clock = threading.Event()
        while not clock.wait(15):
            close_old_connections()
            try:
                copy_connected_forms(scheduled_only=True)
            except Exception:
                logging.getLogger(__name__).warning(
                    "Automatic intake update will retry after a temporary failure."
                )
            finally:
                close_old_connections()

    threading.Thread(target=run, name="capsis-intake-clock", daemon=True).start()

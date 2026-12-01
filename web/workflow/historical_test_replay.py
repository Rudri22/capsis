"""Read-only display data for a local replay of a saved model evaluation."""

from .models import Audit
from .services import replay_review_available

ACTION = "historical_tree_test_loaded"
PREDICTIONS = {
    "requested section": "Requested section",
    "another section": "Another section",
    "new section": "New section",
    "rejected": "Human review",
}


def evaluation(term, user):
    if not user.has_perm("core.generate_suggestions") or not replay_review_available(term):
        return {}
    saved = Audit.objects.filter(term=term, action=ACTION).first()
    return saved.data if saved else {}

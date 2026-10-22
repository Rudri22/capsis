"""Background jobs run by the Celery worker container."""

from celery import shared_task
from django.db import transaction

from core.models import Request, Suggestion

from .scoring import get_scorer


@shared_task(bind=True)
def generate_suggestions(self, term_id: int) -> dict:
    """Score every candidate section of every pending request in a term and store ranked suggestions.

    Task B (Sprint 2) wires this to a "Generate suggestions" button with live progress
    (self.update_state(state="PROGRESS", meta={"done": i, "total": n})).
    """
    scorer = get_scorer()
    pending = Request.objects.filter(term_id=term_id, status=Request.Status.PENDING)
    total = pending.count()
    for i, req in enumerate(pending.select_related("course", "term"), start=1):
        scored = scorer.score(req, list(req.candidate_sections()))
        scored.sort(key=lambda o: o.score, reverse=True)
        with transaction.atomic():
            req.suggestions.filter(model_version=scorer.version).delete()
            Suggestion.objects.bulk_create(
                Suggestion(
                    request=req,
                    section=o.section,
                    score=o.score,
                    rank=rank,
                    model_version=scorer.version,
                    reasons=o.reasons,
                )
                for rank, o in enumerate(scored, start=1)
            )
            req.status = Request.Status.SUGGESTED
            req.save(update_fields=["status"])
        if not self.request.is_eager:  # progress needs the result backend (Redis)
            self.update_state(state="PROGRESS", meta={"done": i, "total": total})
    return {"done": total, "total": total, "model_version": scorer.version}

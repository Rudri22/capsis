"""Background jobs run by the Celery worker container."""

from celery import shared_task
from django.db import transaction

from core.models import Request, Suggestion

from .feasibility import check_options
from .scoring import get_scorer


@shared_task(bind=True)
def generate_suggestions(self, term_id: int) -> dict:
    """Score every candidate section of every pending request in a term; store ranked suggestions.

    Each request is locked and rechecked so overlapping jobs do not overwrite decisions
    or create duplicate suggestions. Hard feasibility rules run first (SCRUM-13); requests with
    no candidates, or none that pass the rules, remain pending for manual handling.
    """
    scorer = get_scorer()
    ids = list(
        Request.objects.filter(term_id=term_id, status=Request.Status.PENDING)
        .order_by("pk")
        .values_list("pk", flat=True)
    )
    total = len(ids)
    generated = skipped = blocked = 0
    for i, request_id in enumerate(ids, start=1):
        with transaction.atomic():
            req = Request.objects.select_for_update().select_related("student").get(pk=request_id)
            if req.status == Request.Status.PENDING:
                candidates = list(req.candidate_sections())
                feasible, _rejected = check_options(req, candidates)
                scored = scorer.score(req, feasible) if feasible else []
                scored.sort(key=lambda option: (-option.score, option.section.pk))
                if scored:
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
                    generated += 1
                elif candidates:
                    blocked += 1
                else:
                    skipped += 1
        if not self.request.is_eager:  # progress needs the result backend (Redis)
            self.update_state(state="PROGRESS", meta={"done": i, "total": total})
    return {
        "done": total,
        "total": total,
        "generated": generated,
        "skipped": skipped,
        "blocked": blocked,
        "model_version": scorer.version,
    }

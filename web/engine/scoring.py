"""The ONE fixed interface between the website and any model (SCRUM-9 decision).

The website and optimizer only ever call `get_scorer().score(request, candidates)`.
Swapping the placeholder for CatBoost (or anything else) later changes only this package.
"""

from dataclasses import dataclass, field
from typing import Protocol

from django.conf import settings

from core.models import Request, Section


@dataclass
class ScoredOption:
    section: Section
    score: float  # probability-like, in [0, 1]
    reasons: list[str] = field(default_factory=list)  # short explanations shown to staff


class Scorer(Protocol):
    version: str

    def score(self, request: Request, candidates: list[Section]) -> list[ScoredOption]:
        """Return one ScoredOption per candidate (any order; the caller ranks them)."""
        ...


def get_scorer() -> Scorer:
    """Pick the scorer named in settings.SCORER."""
    name = settings.SCORER
    if name == "stub":
        from .stub import RuleBasedScorer  # SCRUM-19: explainable rules until model training.

        return RuleBasedScorer()
    raise ValueError(f"Unknown scorer: {name}")

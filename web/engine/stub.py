"""Placeholder scorer used until the trained model exists.

Task B (Sprint 2): implement simple, explainable rules here, e.g.
  - the section the student asked for scores higher
  - a time clash with the student's current sections scores much lower
  - more room slack (room capacity - section capacity) scores higher
Return a score in [0, 1] and 1-3 short `reasons` per option.
"""

from core.models import Request, Section

from .scoring import ScoredOption


class RuleBasedScorer:
    version = "stub-0"

    def score(self, request: Request, candidates: list[Section]) -> list[ScoredOption]:
        # TODO(Task B): replace the neutral score with the rules above.
        return [ScoredOption(section=s, score=0.5, reasons=["placeholder"]) for s in candidates]

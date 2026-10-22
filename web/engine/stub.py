"""Explainable rules for SCRUM-19, until a trained model replaces the scorer.

Candidates arrive already filtered by engine.feasibility, so clashing sections never get here.
"""

from core.models import Request, Section

from .feasibility import other_current_sections
from .scoring import ScoredOption


class RuleBasedScorer:
    version = "rules-2"

    def score(self, request: Request, candidates: list[Section]) -> list[ScoredOption]:
        current = other_current_sections(request)
        options = []
        for section in candidates:
            requested = section.pk == request.requested_section_id
            score = 0.5 + (0.3 if requested else 0)
            reasons = ["Requested section" if requested else "Alternative section"]
            unknown_time = any(
                s.start_minute is None or s.end_minute is None for s in [section, *current]
            )
            if unknown_time:
                reasons.append("Schedule incomplete; conflicts need manual checking")
            else:
                reasons.append("No time conflict with current sections")
            slack = section.room_slack
            if slack is None:
                reasons.append("Room capacity unavailable")
            else:
                score += max(-50, min(50, slack)) / 500
                reasons.append(f"Room capacity margin: {slack:+d} seats")
            options.append(
                ScoredOption(section=section, score=round(score, 4), reasons=reasons)
            )
        return options

"""Explainable rules for SCRUM-19, until a trained model replaces the scorer."""

from core.models import Request, Section

from .scoring import ScoredOption


class RuleBasedScorer:
    version = "rules-1"

    def score(self, request: Request, candidates: list[Section]) -> list[ScoredOption]:
        enrolled = list(request.student.current_sections.filter(term_id=request.term_id))
        options = []
        for section in candidates:
            requested = section.pk == request.requested_section_id
            score = 0.5 + (0.3 if requested else 0)
            reasons = ["Requested section" if requested else "Alternative section"]
            overlap = sum(section.overlaps(current) for current in enrolled)
            unknown_time = any(
                s.start_minute is None or s.end_minute is None for s in [section, *enrolled]
            )
            if overlap:
                reasons.append(f"Time conflict: {overlap} minutes per week")
            elif unknown_time:
                reasons.append("Schedule incomplete; conflicts need manual checking")
            else:
                reasons.append("No time conflict with current sections")
            slack = section.room_slack
            if slack is None:
                reasons.append("Room capacity unavailable")
            else:
                score += max(-50, min(50, slack)) / 500
                reasons.append(f"Room capacity margin: {slack:+d} seats")
            # Any known clash outweighs both the requested-section and room bonuses.
            if overlap:
                score *= 0.1
            options.append(
                ScoredOption(section=section, score=round(score, 4), reasons=reasons)
            )
        return options

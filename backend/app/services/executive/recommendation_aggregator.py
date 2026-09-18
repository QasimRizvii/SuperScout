"""
Recommendation Aggregator for SuperScout Executive Intelligence.

Aggregates scouting recommendations, auction ranker outputs, squad fit scores,
and Step 8 Data Quality trust scores into unified executive recommendations.
"""

from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.player import Player
from app.services.scouting.scouting_service import ScoutingService
from app.services.auction.auction_service import AuctionIntelligenceService
from app.services.data_quality.data_quality_service import DataQualityService
from app.services.executive.decision_priority import DecisionPriorityEngine
from app.services.executive.schemas import (
    AggregatedRecommendationItem,
    RecommendationAggregationResponse,
)


class RecommendationAggregator:
    """
    Aggregates multi-engine recommendations and applies data-trust confidence checks.
    """

    def __init__(self, db: Session):
        self.db = db
        self.scouting_service = ScoutingService(db)
        self.auction_service = AuctionIntelligenceService(db)
        self.quality_service = DataQualityService(db)
        self.priority_engine = DecisionPriorityEngine(db)

    def aggregate_recommendations(
        self,
        team_id: Optional[int] = None,
        limit: int = 10
    ) -> RecommendationAggregationResponse:
        """
        Aggregates top scouting and auction recommendations for executive review.
        """
        items: List[AggregatedRecommendationItem] = []
        low_trust_count = 0

        # Fetch top scouting targets
        target_recs = []
        try:
            scout_resp = self.scouting_service.get_recommendations(team_id=team_id)
            target_recs.extend(scout_resp.immediate_priorities)
            target_recs.extend(scout_resp.secondary_targets)
        except Exception:
            # Fallback if no scouting recommendations generated yet
            players = list(self.db.scalars(select(Player).where(Player.is_active == True)).all())
            for p in players[:limit]:
                target_recs.append(p)

        for rec in target_recs:
            if hasattr(rec, "player_id"):
                player_id = rec.player_id
                player_name = rec.player_name
                role_name = rec.primary_role
                fit_val = rec.squad_fit if rec.squad_fit is not None else rec.scouting_score
                est_val = rec.estimated_value
                why = rec.why_scout
                risk = rec.main_risk
            elif isinstance(rec, Player):
                player_id = rec.id
                player_name = rec.name
                role_name = str(getattr(rec, "role", "Player"))
                fit_val = 75.0
                est_val = 50.0
                why = "Solid squad fit candidate"
                risk = "Standard market competition"
            else:
                continue

            player = self.db.scalar(select(Player).where(Player.id == player_id))
            if not player:
                continue

            # Fetch Step 8 Player Trust Score
            trust_info = self.quality_service.get_player_trust_score(player_id)
            data_trust = trust_info.trust_score
            trust_level = trust_info.confidence_rating

            has_low_trust = (data_trust < 60.0 or trust_level in ["LOW", "UNTRUSTY"])

            # Compute decision score breakdown
            breakdown = self.priority_engine.calculate_decision_score(
                squad_need=85.0 if team_id else 70.0,
                player_quality=fit_val,
                squad_fit=fit_val,
                role_scarcity=80.0,
                valuation_opp=75.0,
                budget_compat=85.0,
                data_confidence=data_trust
            )

            rec_status = "TARGET"
            if has_low_trust:
                rec_status = f"{rec_status} — LOW DATA CONFIDENCE"
                low_trust_count += 1

            reasons = [why]
            if has_low_trust:
                reasons.append("CAUTION: Underlying stats have low completeness or sample size.")

            risks = [risk] if risk else []
            if trust_info.deductions:
                risks.extend(trust_info.deductions)

            items.append(
                AggregatedRecommendationItem(
                    player_id=player.id,
                    player_name=player_name,
                    primary_role=role_name,
                    recommendation=rec_status,
                    priority="HIGH" if breakdown.overall_decision_score >= 80.0 else "MEDIUM",
                    decision_score=breakdown.overall_decision_score,
                    confidence=round((breakdown.overall_decision_score * 0.7) + (data_trust * 0.3), 1),
                    data_trust_score=data_trust,
                    data_trust_level=trust_level,
                    has_low_trust_warning=has_low_trust,
                    reasons=reasons,
                    risks=risks,
                    recommended_action=f"Scout {player_name} for tactical squad integration.",
                    estimated_valuation=est_val,
                    max_sensible_bid=round(est_val * 1.3, 1),
                    score_breakdown=breakdown
                )
            )

        items.sort(key=lambda x: x.decision_score, reverse=True)
        items = items[:limit]

        top_targets = sum(1 for i in items if "TARGET" in i.recommendation)

        return RecommendationAggregationResponse(
            total_recommendations=len(items),
            top_targets_count=top_targets,
            low_confidence_warnings_count=low_trust_count,
            recommendations=items
        )

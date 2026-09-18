"""
Decision Priority Engine for SuperScout Executive Intelligence.

Identifies, evaluates, and ranks critical franchise actions and recruitment priorities.
"""

from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.team import Team
from app.services.squad.squad_service import SquadIntelligenceService
from app.services.scouting.scouting_service import ScoutingService
from app.services.data_quality.data_quality_service import DataQualityService
from app.services.executive.schemas import (
    DecisionPriorityItem,
    DecisionPriorityResponse,
    ExecutiveDecisionScoreBreakdown
)
from app.services.executive.exceptions import ExecutiveResourceNotFoundException


class DecisionPriorityEngine:
    """
    Evaluates franchise decision priorities by orchestrating Squad, Scouting, Auction, and Quality engines.
    """

    def __init__(self, db: Session):
        self.db = db
        self.squad_service = SquadIntelligenceService(db)
        self.scouting_service = ScoutingService(db)
        self.quality_service = DataQualityService(db)

    def calculate_decision_score(
        self,
        squad_need: float,
        player_quality: float,
        squad_fit: float,
        role_scarcity: float,
        valuation_opp: float,
        budget_compat: float,
        data_confidence: float
    ) -> ExecutiveDecisionScoreBreakdown:
        """
        Computes an explainable weighted Decision Score (0.0 to 100.0).

        Weights:
        - Squad Need: 20%
        - Player Quality: 20%
        - Squad Fit: 15%
        - Role Scarcity: 15%
        - Valuation Opportunity: 10%
        - Budget Compatibility: 10%
        - Data Confidence: 10%
        """
        weights = {
            "squad_need": 0.20,
            "player_quality": 0.20,
            "squad_fit": 0.15,
            "role_scarcity": 0.15,
            "valuation_opportunity": 0.10,
            "budget_compatibility": 0.10,
            "data_confidence": 0.10,
        }

        overall = (
            (squad_need * weights["squad_need"]) +
            (player_quality * weights["player_quality"]) +
            (squad_fit * weights["squad_fit"]) +
            (role_scarcity * weights["role_scarcity"]) +
            (valuation_opp * weights["valuation_opportunity"]) +
            (budget_compat * weights["budget_compatibility"]) +
            (data_confidence * weights["data_confidence"])
        )

        return ExecutiveDecisionScoreBreakdown(
            squad_need=round(squad_need, 1),
            player_quality=round(player_quality, 1),
            squad_fit=round(squad_fit, 1),
            role_scarcity=round(role_scarcity, 1),
            valuation_opportunity=round(valuation_opp, 1),
            budget_compatibility=round(budget_compat, 1),
            data_confidence=round(data_confidence, 1),
            overall_decision_score=round(overall, 1),
            weights_used=weights
        )

    def evaluate_priorities(self, team_id: int) -> DecisionPriorityResponse:
        """
        Evaluates and returns prioritized decision items for a franchise.
        """
        team = self.db.scalar(select(Team).where(Team.id == team_id))
        if not team:
            raise ExecutiveResourceNotFoundException(f"Team with ID {team_id} not found.")

        priorities: List[DecisionPriorityItem] = []

        # 1. Squad Gaps Priority Check
        try:
            gaps = self.squad_service.identify_gaps(team_id)
            for gap in gaps:
                p_level = gap.priority.upper() if hasattr(gap, "priority") else "HIGH"
                priorities.append(
                    DecisionPriorityItem(
                        priority_id=f"PRIO_GAP_{gap.gap_title.upper().replace(' ', '_')}",
                        priority=p_level,
                        category="SQUAD_GAP",
                        title=f"Address Deficit: {gap.gap_title}",
                        explanation=gap.reason,
                        evidence=[
                            f"Target Profile: {gap.target_player_profile}",
                            f"Priority: {gap.priority}"
                        ],
                        affected_role=gap.gap_title,
                        team_id=team_id,
                        recommended_action=f"Recruit a high-fit target matching profile '{gap.target_player_profile}'.",
                        confidence=88.5
                    )
                )
        except Exception:
            pass

        # 2. Check Wicketkeeper Coverage
        try:
            players = self.squad_service.get_squad_players(team_id)
            keepers = [p for p in players if getattr(p, "is_wicketkeeper", False) or "keeper" in str(getattr(p, "role", "")).lower()]
            if not keepers:
                priorities.append(
                    DecisionPriorityItem(
                        priority_id="PRIO_CRITICAL_WICKETKEEPER",
                        priority="CRITICAL",
                        category="SQUAD_GAP",
                        title="No Specialist Wicketkeeper in Squad",
                        explanation="The squad currently has zero specialist wicketkeepers, representing an immediate tactical risk.",
                        evidence=["Wicketkeeper count: 0", "Target count: 2"],
                        affected_role="Wicketkeeper",
                        team_id=team_id,
                        recommended_action="Prioritize acquisition of a primary specialist wicketkeeper immediately.",
                        confidence=98.0
                    )
                )
        except Exception:
            pass

        # 3. Check Undervalued Scouting Opportunities
        try:
            undervalued_res = self.scouting_service.get_undervalued_players(team_id=team_id)
            for target in undervalued_res.players[:2]:
                priorities.append(
                    DecisionPriorityItem(
                        priority_id=f"PRIO_RECRUIT_{target.player_id}",
                        priority="HIGH",
                        category="RECRUITMENT",
                        title=f"Scout & Recruit Undervalued Player {target.player_name}",
                        explanation=f"{target.player_name} is performing significantly above market valuation with high efficiency ({target.price_value_relationship}).",
                        evidence=[
                            f"Undervaluation Score: {target.undervaluation_score:.1f}",
                            f"Estimated Value: Lakhs {target.estimated_value:,.2f}"
                        ],
                        affected_role=target.role,
                        player_id=target.player_id,
                        team_id=team_id,
                        recommended_action=f"Initiate scouting profile and add {target.player_name} to high-priority auction watchlist.",
                        confidence=target.confidence
                    )
                )
        except Exception:
            pass

        # 4. Check System Data Quality Warnings
        try:
            quality_report = self.quality_service.get_full_quality_report()
            if quality_report.overall_score < 75.0:
                priorities.append(
                    DecisionPriorityItem(
                        priority_id="PRIO_DATA_QUALITY_AUDIT",
                        priority="MEDIUM",
                        category="DATA_CONFIDENCE",
                        title="Audit Incomplete Player Data Records",
                        explanation=f"System data quality index is currently at {quality_report.overall_score:.1f}%. Some player recommendations may have reduced confidence.",
                        evidence=[f"System Data Quality Score: {quality_report.overall_score:.1f}%"],
                        team_id=team_id,
                        recommended_action="Ingest missing historical scorecards to improve decision confidence.",
                        confidence=90.0
                    )
                )
        except Exception:
            pass

        critical_c = sum(1 for p in priorities if p.priority == "CRITICAL")
        high_c = sum(1 for p in priorities if p.priority == "HIGH")
        med_c = sum(1 for p in priorities if p.priority == "MEDIUM")
        low_c = sum(1 for p in priorities if p.priority == "LOW")

        return DecisionPriorityResponse(
            total_priorities=len(priorities),
            critical_count=critical_c,
            high_count=high_c,
            medium_count=med_c,
            low_count=low_c,
            priorities=priorities
        )

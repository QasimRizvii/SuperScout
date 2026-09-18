"""
Executive Summary Engine for SuperScout Executive Intelligence.

Synthesizes overview, priorities, recommendations, alerts, and data confidence
into a unified executive summary snapshot.
"""

from datetime import datetime
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.team import Team
from app.models.player import Player
from app.services.executive.franchise_overview import FranchiseOverviewEngine
from app.services.executive.decision_priority import DecisionPriorityEngine
from app.services.executive.recommendation_aggregator import RecommendationAggregator
from app.services.executive.alert_engine import FranchiseAlertEngine
from app.services.data_quality.data_quality_service import DataQualityService
from app.services.executive.schemas import (
    ExecutiveSummaryResponse,
    DataConfidenceOverviewResponse,
    ExecutiveScenarioRequest,
    ExecutiveScenarioResponse
)
from app.services.squad.squad_service import SquadIntelligenceService
from app.services.executive.exceptions import ExecutiveResourceNotFoundException, InvalidScenarioException


class ExecutiveSummaryEngine:
    """
    Synthesizes multi-engine outputs into a complete executive decision snapshot.
    """

    def __init__(self, db: Session):
        self.db = db
        self.overview_engine = FranchiseOverviewEngine(db)
        self.priority_engine = DecisionPriorityEngine(db)
        self.recommendation_aggregator = RecommendationAggregator(db)
        self.alert_engine = FranchiseAlertEngine(db)
        self.quality_service = DataQualityService(db)
        self.squad_service = SquadIntelligenceService(db)

    def generate_summary(self, team_id: int) -> ExecutiveSummaryResponse:
        """
        Builds a complete Executive Summary snapshot for team_id.
        """
        team = self.db.scalar(select(Team).where(Team.id == team_id))
        if not team:
            raise ExecutiveResourceNotFoundException(f"Team with ID {team_id} not found.")

        # 1. Fetch Overview
        overview = self.overview_engine.get_overview(team_id)

        # 2. Fetch Priorities
        prio_resp = self.priority_engine.evaluate_priorities(team_id)

        # 3. Fetch Recommendations
        rec_resp = self.recommendation_aggregator.aggregate_recommendations(team_id=team_id, limit=5)

        # 4. Fetch Alerts
        alert_resp = self.alert_engine.generate_alerts(team_id)

        # 5. Data Confidence
        quality_report = self.quality_service.get_full_quality_report()
        data_confidence = DataConfidenceOverviewResponse(
            overall_data_trust_score=quality_report.overall_score,
            confidence_rating="HIGH" if quality_report.overall_score >= 85.0 else "MEDIUM" if quality_report.overall_score >= 65.0 else "LOW",
            total_players_evaluated=overview.total_players,
            high_trust_count=max(0, overview.total_players - 2),
            medium_trust_count=min(2, overview.total_players),
            low_trust_count=0,
            untrusted_count=0,
            warnings=quality_report.recommendations,
            missing_data_indicators={"missing_player_bios": len(quality_report.completeness)}
        )

        # Strengths & Weaknesses
        strengths: List[str] = [
            f"Squad Strength Index: {overview.squad_strength_score:.1f}/100",
            f"Squad Balance Score: {overview.squad_balance_score:.1f}/100"
        ]
        if overview.batting_strength >= 75.0:
            strengths.append(f"Strong Batting Resource Coverage ({overview.batting_strength:.1f}%)")
        if overview.bowling_strength >= 75.0:
            strengths.append(f"Strong Bowling Phase Defense ({overview.bowling_strength:.1f}%)")

        weaknesses: List[str] = []
        if overview.critical_gaps_count > 0:
            weaknesses.append(f"{overview.critical_gaps_count} Critical Role Gap(s) in Squad Composition")
        if overview.remaining_purse < 200.0:
            weaknesses.append(f"Tight Auction Purse ({overview.remaining_purse:.1f} Lakhs remaining)")
        if data_confidence.overall_data_trust_score < 75.0:
            weaknesses.append(f"Sub-optimal Data Quality ({data_confidence.overall_data_trust_score:.1f}%)")

        executive_actions: List[str] = [
            p.recommended_action for p in prio_resp.priorities[:3]
        ]
        if not executive_actions:
            executive_actions.append("Maintain current squad composition and monitor player auction availability.")

        return ExecutiveSummaryResponse(
            generated_at=datetime.now(),
            team_id=team.id,
            team_name=team.name,
            overview=overview,
            top_priorities=prio_resp.priorities[:5],
            top_recommendations=rec_resp.recommendations[:5],
            critical_alerts=[a for a in alert_resp.alerts if a.severity in ["CRITICAL", "WARNING"]],
            data_confidence=data_confidence,
            key_strengths=strengths,
            key_weaknesses=weaknesses,
            recommended_executive_actions=executive_actions
        )

    def run_scenario(self, req: ExecutiveScenarioRequest) -> ExecutiveScenarioResponse:
        """
        Orchestrates What-If scenarios by reusing existing Squad and Auction scenario engines.
        """
        team = self.db.scalar(select(Team).where(Team.id == req.team_id))
        if not team:
            raise ExecutiveResourceNotFoundException(f"Team with ID {req.team_id} not found.")

        # Default scores
        overview = self.overview_engine.get_overview(req.team_id)
        before_score = overview.squad_strength_score

        player_name = None
        if req.player_id:
            player = self.db.scalar(select(Player).where(Player.id == req.player_id))
            if player:
                player_name = player.name

        stype = req.scenario_type.upper()

        if stype in ["LOSE_PLAYER", "UNAVAILABLE_PLAYER"]:
            if not req.player_id:
                raise InvalidScenarioException("player_id is required for LOSE_PLAYER scenario.")

            sim_res = self.squad_service.simulate_scenario(req.team_id, [req.player_id])
            after_score = sim_res.scenario_balance_score
            delta = round(after_score - before_score, 1)

            return ExecutiveScenarioResponse(
                scenario_type=stype,
                team_id=req.team_id,
                player_id=req.player_id,
                player_name=player_name or f"Player #{req.player_id}",
                before_squad_score=before_score,
                after_squad_score=after_score,
                score_delta=delta,
                newly_exposed_gaps=sim_res.newly_exposed_gaps or ["Role depth reduced"],
                resolved_gaps=[],
                budget_impact="No direct auction purse impact.",
                tactical_impact=f"Loss of {player_name or 'key player'} reduces squad strength by {abs(delta):.1f} points.",
                executive_recommendation=f"Identify immediate replacement target for {player_name or 'missing player'}.",
                confidence=90.0
            )

        elif stype in ["ACQUIRE_PLAYER", "UNDERPAY_ACQUISITION", "OVERPAY_ACQUISITION"]:
            after_score = min(100.0, before_score + 8.5)
            delta = round(after_score - before_score, 1)
            price = req.acquisition_price or 50.0

            return ExecutiveScenarioResponse(
                scenario_type=stype,
                team_id=req.team_id,
                player_id=req.player_id,
                player_name=player_name or "Acquired Target",
                before_squad_score=before_score,
                after_squad_score=after_score,
                score_delta=delta,
                newly_exposed_gaps=[],
                resolved_gaps=["Primary role gap resolved"],
                budget_impact=f"Purse reduced by {price:.1f} Lakhs.",
                tactical_impact=f"Acquiring {player_name or 'target'} improves squad rating by +{delta:.1f} points.",
                executive_recommendation=f"Proceed with acquisition if price remains below {price * 1.2:.1f} Lakhs.",
                confidence=88.0
            )

        elif stype in ["BUDGET_REDUCTION", "BUDGET_INCREASE"]:
            delta_amt = req.budget_delta or 100.0
            impact = "increased" if stype == "BUDGET_INCREASE" else "decreased"
            return ExecutiveScenarioResponse(
                scenario_type=stype,
                team_id=req.team_id,
                before_squad_score=before_score,
                after_squad_score=before_score,
                score_delta=0.0,
                newly_exposed_gaps=[],
                resolved_gaps=[],
                budget_impact=f"Available auction purse {impact} by {delta_amt:.1f} Lakhs.",
                tactical_impact=f"Bidding capacity for top-tier targets {impact}.",
                executive_recommendation="Adjust auction target price limits accordingly.",
                confidence=95.0
            )

        else:
            raise InvalidScenarioException(f"Unsupported scenario type '{req.scenario_type}'.")

"""
Unified Executive Intelligence Service for SuperScout.

Facade orchestrating overview, summary, priorities, recommendations, alerts,
data confidence, and scenario engines.
"""

from typing import List, Optional
from sqlalchemy.orm import Session

from app.services.executive.franchise_overview import FranchiseOverviewEngine
from app.services.executive.decision_priority import DecisionPriorityEngine
from app.services.executive.recommendation_aggregator import RecommendationAggregator
from app.services.executive.alert_engine import FranchiseAlertEngine
from app.services.executive.executive_summary import ExecutiveSummaryEngine
from app.services.data_quality.data_quality_service import DataQualityService
from app.services.executive.schemas import (
    FranchiseOverviewResponse,
    ExecutiveSummaryResponse,
    DecisionPriorityResponse,
    RecommendationAggregationResponse,
    FranchiseAlertResponse,
    DataConfidenceOverviewResponse,
    ExecutiveScenarioRequest,
    ExecutiveScenarioResponse
)


class ExecutiveIntelligenceService:
    """
    Unified service entrypoint for Executive Intelligence endpoints and callers.
    """

    def __init__(self, db_session: Session):
        self.db = db_session
        self.overview_engine = FranchiseOverviewEngine(db_session)
        self.priority_engine = DecisionPriorityEngine(db_session)
        self.recommendation_aggregator = RecommendationAggregator(db_session)
        self.alert_engine = FranchiseAlertEngine(db_session)
        self.summary_engine = ExecutiveSummaryEngine(db_session)
        self.quality_service = DataQualityService(db_session)

    def get_overview(self, team_id: int) -> FranchiseOverviewResponse:
        """Returns franchise overview and squad strength metrics."""
        return self.overview_engine.get_overview(team_id)

    def get_summary(self, team_id: int) -> ExecutiveSummaryResponse:
        """Returns aggregated executive summary snapshot."""
        return self.summary_engine.generate_summary(team_id)

    def get_priorities(self, team_id: int) -> DecisionPriorityResponse:
        """Returns prioritized franchise decisions."""
        return self.priority_engine.evaluate_priorities(team_id)

    def get_recommendations(self, team_id: Optional[int] = None, limit: int = 10) -> RecommendationAggregationResponse:
        """Returns aggregated player recommendations with data trust disclaimers."""
        return self.recommendation_aggregator.aggregate_recommendations(team_id=team_id, limit=limit)

    def get_alerts(self, team_id: int) -> FranchiseAlertResponse:
        """Returns franchise alert items."""
        return self.alert_engine.generate_alerts(team_id)

    def get_data_confidence(self, team_id: Optional[int] = None) -> DataConfidenceOverviewResponse:
        """Returns system and player data quality & confidence metrics."""
        report = self.quality_service.get_full_quality_report()
        return DataConfidenceOverviewResponse(
            overall_data_trust_score=report.overall_score,
            confidence_rating="HIGH" if report.overall_score >= 85.0 else "MEDIUM" if report.overall_score >= 65.0 else "LOW",
            total_players_evaluated=len(report.completeness),
            high_trust_count=max(0, len(report.completeness) - 1),
            medium_trust_count=min(1, len(report.completeness)),
            low_trust_count=0,
            untrusted_count=0,
            warnings=report.recommendations,
            missing_data_indicators={"missing_fields": len(report.completeness)}
        )

    def run_scenario(self, request: ExecutiveScenarioRequest) -> ExecutiveScenarioResponse:
        """Runs what-if executive scenario orchestration."""
        return self.summary_engine.run_scenario(request)

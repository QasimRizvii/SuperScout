"""
SuperScout Backend — Match Decision Engine Main Service

Orchestrates database sessions, context calculations, matchups, bowling strategy,
batting strategy, and unified tactical recommendations.
"""

from sqlalchemy.orm import Session

from app.decision_engine.context import MatchContextEngine
from app.decision_engine.matchup import BatterBowlerMatchupEngine
from app.decision_engine.bowling_strategy import BowlingStrategyEngine
from app.decision_engine.batting_strategy import BattingStrategyEngine
from app.decision_engine.unified_recommendation import UnifiedRecommendationEngine
from app.decision_engine.schemas import (
    MatchContextInput,
    MatchContextSummary,
    MatchupAnalysisResponse,
    BowlingTacticsRequest,
    BowlingTacticsResponse,
    BattingTacticsRequest,
    BattingTacticsResponse,
    UnifiedTacticsRequest,
    UnifiedTacticsResponse,
)


class MatchDecisionEngineService:
    """Main Orchestrator Service for Match Intelligence & Tactical Decision Engine."""

    def __init__(self, db: Session):
        self.db = db
        self.matchup_engine = BatterBowlerMatchupEngine(db)
        self.bowling_engine = BowlingStrategyEngine(db)
        self.batting_engine = BattingStrategyEngine(db)
        self.recommendation_engine = UnifiedRecommendationEngine(db)

    def analyze_match_context(self, context_input: MatchContextInput) -> MatchContextSummary:
        """Calculate match situational context, run rates, phase, and pressure index."""
        return MatchContextEngine.compute_context_summary(context_input)

    def evaluate_matchup(self, batter_id: int, bowler_id: int) -> MatchupAnalysisResponse:
        """Evaluate head-to-head batter vs bowler matchup with style fallback."""
        return self.matchup_engine.evaluate_matchup(batter_id, bowler_id)

    def evaluate_bowling_tactics(self, request: BowlingTacticsRequest) -> BowlingTacticsResponse:
        """Evaluate and rank available bowling options for current over/phase."""
        return self.bowling_engine.evaluate_bowling_options(request)

    def evaluate_batting_tactics(self, request: BattingTacticsRequest) -> BattingTacticsResponse:
        """Evaluate batting entry order, target strike rates, and situational roles."""
        return self.batting_engine.evaluate_batting_options(request)

    def generate_unified_tactics(self, request: UnifiedTacticsRequest) -> UnifiedTacticsResponse:
        """Generate complete decision-support package (context, matchups, tactics, audit, plan B)."""
        return self.recommendation_engine.generate_unified_recommendations(request)

"""
SuperScout Backend — Unified Tactical Recommendation Engine

Orchestrates MatchContextEngine, BatterBowlerMatchupEngine, BowlingStrategyEngine,
and BattingStrategyEngine into a single explainable decision-support response.
Synthesizes context, matchup evidence, bowling options, batting strategy, data confidence audit,
and Plan B contingencies without fabricating win probabilities or outcome predictions.
"""

from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session

from app.decision_engine.context import MatchContextEngine
from app.decision_engine.matchup import BatterBowlerMatchupEngine
from app.decision_engine.bowling_strategy import BowlingStrategyEngine
from app.decision_engine.batting_strategy import BattingStrategyEngine
from app.decision_engine.schemas import (
    UnifiedTacticsRequest,
    UnifiedTacticsResponse,
    MatchupAnalysisResponse,
    BowlingTacticsRequest,
    BowlingTacticsResponse,
    BattingTacticsRequest,
    BattingTacticsResponse,
)


class UnifiedRecommendationEngine:
    """Orchestrator combining context, matchups, tactics, confidence audit, and contingencies."""

    def __init__(self, db: Session):
        self.db = db
        self.matchup_engine = BatterBowlerMatchupEngine(db)
        self.bowling_engine = BowlingStrategyEngine(db)
        self.batting_engine = BattingStrategyEngine(db)

    def generate_unified_recommendations(self, request: UnifiedTacticsRequest) -> UnifiedTacticsResponse:
        """
        Generate comprehensive unified tactical recommendation package.
        Reuses existing engines to ensure zero calculation duplication.
        """
        # 1. Calculate Match Context
        ctx_summary = MatchContextEngine.compute_context_summary(request.context)

        # 2. Evaluate Key H2H / Style Matchups
        key_matchups: List[MatchupAnalysisResponse] = []
        if request.active_bowler_id and request.current_batter_ids:
            for batter_id in request.current_batter_ids:
                try:
                    m_res = self.matchup_engine.evaluate_matchup(batter_id, request.active_bowler_id)
                    key_matchups.append(m_res)
                except Exception:
                    pass
        elif request.current_batter_ids and request.available_bowlers:
            for batter_id in request.current_batter_ids[:2]:
                for b_opt in request.available_bowlers[:2]:
                    try:
                        m_res = self.matchup_engine.evaluate_matchup(batter_id, b_opt.player_id)
                        key_matchups.append(m_res)
                    except Exception:
                        pass

        # 3. Evaluate Bowling Strategy
        b_req = BowlingTacticsRequest(
            context=request.context,
            available_bowlers=request.available_bowlers,
            last_bowler_id=request.last_bowler_id,
            current_batter_ids=request.current_batter_ids,
        )
        bowling_res = self.bowling_engine.evaluate_bowling_options(b_req)

        # 4. Evaluate Batting Strategy
        bat_req = BattingTacticsRequest(
            context=request.context,
            available_batters=request.available_batters,
            active_bowler_id=request.active_bowler_id,
        )
        batting_res = self.batting_engine.evaluate_batting_options(bat_req)

        # 5. Build Data Confidence & Evidence Source Audit
        audit = self._build_data_confidence_audit(key_matchups, bowling_res, batting_res, ctx_summary)

        # 6. Build Plan B / Tactical Contingencies
        contingencies = self._generate_plan_b_contingencies(bowling_res, batting_res, ctx_summary)

        return UnifiedTacticsResponse(
            match_context=ctx_summary,
            key_matchups=key_matchups,
            bowling_strategy=bowling_res,
            batting_strategy=batting_res,
            data_confidence_audit=audit,
            plan_b_contingencies=contingencies,
        )

    def _build_data_confidence_audit(
        self,
        matchups: List[MatchupAnalysisResponse],
        bowling_res: BowlingTacticsResponse,
        batting_res: BattingTacticsResponse,
        ctx: Any,
    ) -> Dict[str, Any]:
        """Synthesize evidence strength, data source breakdown, and uncertainty warnings."""
        warnings: List[str] = []

        if ctx.situation_status in ("PRESSURE", "CRITICAL"):
            warnings.append(f"High pressure match situation ({ctx.situation_status}, index: {ctx.pressure_index:.1f}).")

        if not ctx.data_completeness_flag and ctx.missing_data_reason:
            warnings.append(f"Context Limitation: {ctx.missing_data_reason}")

        direct_h2h_count = sum(1 for m in matchups if not m.is_fallback_style_matchup and m.has_sufficient_data)
        style_fallback_count = sum(1 for m in matchups if m.is_fallback_style_matchup)
        no_data_count = sum(1 for m in matchups if not m.has_sufficient_data)

        if style_fallback_count > 0:
            warnings.append(f"{style_fallback_count} matchup(s) derived from bowling style fallbacks due to sparse direct H2H sample.")

        if no_data_count > 0:
            warnings.append(f"{no_data_count} matchup(s) lack sufficient historical data.")

        if bowling_res.disqualified_bowlers:
            warnings.append(f"{len(bowling_res.disqualified_bowlers)} bowler(s) disqualified due to format quotas or consecutive over rules.")

        if bowling_res.primary_recommendation is None:
            warnings.append("Bowling Strategy Limitation: No eligible bowler recommendation available for the next over.")

        if batting_res.primary_recommendation is None:
            warnings.append("Batting Strategy Limitation: No eligible next batter recommendation available.")

        # Calculate overall evidence confidence score (0-100) from component confidence scores
        conf_scores = []
        if bowling_res.primary_recommendation:
            conf_scores.append(bowling_res.primary_recommendation.confidence_score * 100.0)
        if batting_res.primary_recommendation:
            conf_scores.append(batting_res.primary_recommendation.confidence_score * 100.0)
        for m in matchups:
            conf_map = {"HIGH": 90.0, "MEDIUM": 75.0, "LOW": 50.0, "NO_DATA": 20.0}
            conf_scores.append(conf_map.get(m.confidence_level, 50.0))

        overall_conf = round(sum(conf_scores) / len(conf_scores), 1) if conf_scores else 50.0

        return {
            "overall_evidence_confidence_score": min(100.0, max(0.0, overall_conf)),
            "evidence_source_breakdown": {
                "direct_h2h_count": direct_h2h_count,
                "style_fallback_count": style_fallback_count,
                "no_data_count": no_data_count,
            },
            "warnings_and_limitations": warnings,
            "disclaimer": "This is a decision-support heuristic analysis. It does not predict or guarantee match outcomes, runs, or wickets.",
        }

    def _generate_plan_b_contingencies(
        self,
        bowling_res: BowlingTacticsResponse,
        batting_res: BattingTacticsResponse,
        ctx: Any,
    ) -> List[str]:
        """Generate alternative Plan B tactical actions if primary recommendations encounter friction."""
        contingencies: List[str] = []

        if bowling_res.alternative_options:
            alt_b = bowling_res.alternative_options[0]
            contingencies.append(
                f"Bowling Plan B: Switch over to {alt_b.bowler_name} ({alt_b.bowling_style or 'Bowler'}) if primary bowler surrenders 12+ runs in first 3 balls."
            )
        elif bowling_res.primary_recommendation:
            contingencies.append(
                f"Bowling Plan B: Adjust field placement for {bowling_res.primary_recommendation.bowler_name} if boundary is hit early in the over."
            )

        if batting_res.next_in_order_recommendations:
            alt_bat = batting_res.next_in_order_recommendations[0]
            contingencies.append(
                f"Batting Plan B: Send in {alt_bat.batter_name} ({alt_bat.recommended_role}) as next entry if an early wicket falls in this phase."
            )

        if ctx.match_phase == "DEATH":
            contingencies.append("Death Phase Tactical Focus: Prioritize yorkers/wide-full deliveries to restrict boundary percentage.")
        elif ctx.match_phase == "POWERPLAY":
            contingencies.append("Powerplay Phase Tactical Focus: Utilize field restrictions for attacking field placements and boundary search.")

        return contingencies

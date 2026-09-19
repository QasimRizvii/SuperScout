"""
SuperScout Backend — Bowling Strategy Engine

Evaluates bowling options for upcoming overs/phases. Enforces format-specific
bowling quotas (24 balls in T20, 60 balls in ODI) and non-consecutive over rules.
Derives explainable heuristic suitability scores, phase economy projections,
confidence metrics, and risk assessments.
"""

from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.player import Player
from app.models.bowling import BowlingPerformance
from app.models.enums import MatchType
from app.decision_engine.context import MatchContextEngine
from app.decision_engine.matchup import BatterBowlerMatchupEngine
from app.decision_engine.exceptions import (
    InvalidMatchContextError,
    UnsupportedMatchFormatError,
    InsufficientBowlersError,
)
from app.decision_engine.schemas import (
    BowlingTacticsRequest,
    BowlingTacticsResponse,
    BowlingOptionRecommendation,
    DisqualifiedBowlerInfo,
)


class BowlingStrategyEngine:
    """Evaluates bowling options adhering to format quotas and consecutive over constraints."""

    def __init__(self, db: Session):
        self.db = db
        self.matchup_engine = BatterBowlerMatchupEngine(db)

    def evaluate_bowling_options(self, request: BowlingTacticsRequest) -> BowlingTacticsResponse:
        """
        Evaluate and rank available bowling options based on context and constraints.
        Raises InvalidMatchContextError or UnsupportedMatchFormatError if input context is invalid.
        """
        ctx_summary = MatchContextEngine.compute_context_summary(request.context)
        max_quota_overs = MatchContextEngine.get_bowler_max_overs(request.context.match_type)
        max_quota_balls = MatchContextEngine.overs_to_balls(max_quota_overs)

        eligible_recommendations: List[BowlingOptionRecommendation] = []
        disqualified_list: List[DisqualifiedBowlerInfo] = []

        if not request.available_bowlers:
            return BowlingTacticsResponse(
                primary_recommendation=None,
                alternative_options=[],
                disqualified_bowlers=[],
            )

        for b_input in request.available_bowlers:
            bowler = self.db.scalar(select(Player).where(Player.id == b_input.player_id))
            if not bowler:
                disqualified_list.append(
                    DisqualifiedBowlerInfo(
                        bowler_id=b_input.player_id,
                        bowler_name=None,
                        reason=f"Player ID {b_input.player_id} not found in database",
                    )
                )
                continue

            # 1. Check availability flag
            if not b_input.is_available:
                disqualified_list.append(
                    DisqualifiedBowlerInfo(
                        bowler_id=b_input.player_id,
                        bowler_name=bowler.name,
                        reason="Player marked unavailable or injured",
                    )
                )
                continue

            # 2. Check maximum quota constraint using exact ball conversion
            balls_bowled_so_far = MatchContextEngine.overs_to_balls(b_input.overs_bowled_so_far)

            if balls_bowled_so_far >= max_quota_balls:
                disqualified_list.append(
                    DisqualifiedBowlerInfo(
                        bowler_id=b_input.player_id,
                        bowler_name=bowler.name,
                        reason=f"Reached maximum quota limit of {max_quota_balls} legal balls ({max_quota_overs} overs) for {request.context.match_type.value} format",
                    )
                )
                continue

            # 3. Check consecutive over constraint
            if request.last_bowler_id and b_input.player_id == request.last_bowler_id:
                disqualified_list.append(
                    DisqualifiedBowlerInfo(
                        bowler_id=b_input.player_id,
                        bowler_name=bowler.name,
                        reason="Cannot bowl consecutive overs under standard cricket rules",
                    )
                )
                continue

            # Calculate remaining quota
            remaining_balls = max_quota_balls - balls_bowled_so_far
            remaining_quota_overs = MatchContextEngine.balls_to_overs(remaining_balls)

            # Evaluate performance & matchups
            rec = self._evaluate_single_bowler(
                bowler=bowler,
                overs_so_far=b_input.overs_bowled_so_far,
                remaining_quota=remaining_quota_overs,
                phase=ctx_summary.match_phase,
                current_batter_ids=request.current_batter_ids,
            )
            eligible_recommendations.append(rec)

        # Sort eligible recommendations by heuristic_suitability_score descending
        eligible_recommendations.sort(key=lambda x: x.heuristic_suitability_score, reverse=True)

        primary = eligible_recommendations[0] if eligible_recommendations else None
        alternatives = eligible_recommendations[1:] if len(eligible_recommendations) > 1 else []

        return BowlingTacticsResponse(
            primary_recommendation=primary,
            alternative_options=alternatives,
            disqualified_bowlers=disqualified_list,
        )

    def _evaluate_single_bowler(
        self,
        bowler: Player,
        overs_so_far: float,
        remaining_quota: float,
        phase: str,
        current_batter_ids: List[int],
    ) -> BowlingOptionRecommendation:
        """Evaluate suitability, heuristic score (0-100), expected economy min/max, confidence, and risk for a single bowler."""
        # 1. Evaluate H2H Matchups against current active batters
        matchup_scores = []
        confidences = []
        matchup_notes = []

        for batter_id in current_batter_ids:
            try:
                m_res = self.matchup_engine.evaluate_matchup(batter_id, bowler.id)

                if m_res.has_sufficient_data:
                    # Score matchup based on strike rate & dot ball %
                    if m_res.strike_rate is not None and m_res.strike_rate > 0:
                        b_score = min(100.0, max(10.0, 150.0 - m_res.strike_rate))
                    else:
                        b_score = 65.0

                    matchup_scores.append(b_score)

                    conf_map = {"HIGH": 0.9, "MEDIUM": 0.7, "LOW": 0.4, "NO_DATA": 0.2}
                    confidences.append(conf_map.get(m_res.confidence_level, 0.5))

                    tag = "Direct H2H" if not m_res.is_fallback_style_matchup else "Style Matchup"
                    sr_str = f"{m_res.strike_rate:.1f}" if m_res.strike_rate is not None else "N/A"
                    matchup_notes.append(f"{tag} vs {m_res.batter_name} (SR {sr_str}, {m_res.confidence_level})")
            except Exception:
                pass

        avg_matchup_score = sum(matchup_scores) / len(matchup_scores) if matchup_scores else 60.0
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0.5

        # 2. Phase Historical Performance
        stmt = select(BowlingPerformance).where(BowlingPerformance.player_id == bowler.id)
        perfs = list(self.db.scalars(stmt).all())

        total_runs = sum(p.runs_conceded for p in perfs)
        total_balls = sum(p.balls_bowled for p in perfs)
        career_econ = BowlingPerformance.calculate_economy(total_runs, total_balls) if total_balls > 0 else 7.5

        # Phase economy adjustment based on role and bowler style
        bowling_style_lower = (bowler.bowling_style or bowler.role.value if hasattr(bowler.role, "value") else str(bowler.role)).lower()
        if phase == "POWERPLAY":
            econ_adj = -0.5 if "fast" in bowling_style_lower or "medium" in bowling_style_lower else 0.5
        elif phase == "DEATH":
            econ_adj = 1.8 if "spin" in bowling_style_lower else 1.2
        else:
            econ_adj = 0.0

        exp_econ_mid = max(4.0, round(career_econ + econ_adj, 2))
        exp_econ_min = max(3.0, round(exp_econ_mid - 1.5, 2))
        exp_econ_max = round(exp_econ_mid + 2.0, 2)

        # 3. Derive Heuristic Suitability Score (0..100)
        econ_suitability = min(100.0, max(10.0, (12.0 - exp_econ_mid) * 10.0))
        heuristic_score = round(0.5 * avg_matchup_score + 0.5 * econ_suitability, 1)

        # 4. Formulate Rationale and Risk Assessment
        rationale_parts = []
        style_desc = bowler.bowling_style or (bowler.role.value if hasattr(bowler.role, "value") else str(bowler.role))
        rationale_parts.append(f"{bowler.name} ({style_desc})")
        rationale_parts.append(f"Career Economy: {career_econ:.2f}")

        if matchup_notes:
            rationale_parts.append(" " + "; ".join(matchup_notes))
        else:
            rationale_parts.append(" No specific matchup history against active batters.")

        rationale = " | ".join(rationale_parts)

        if phase == "DEATH" and "spin" in bowling_style_lower:
            risk = f"High risk using spin bowler in DEATH phase (projected econ: {exp_econ_min}-{exp_econ_max})."
        elif avg_confidence < 0.5:
            risk = "Sparse matchup evidence; recommendation relies primarily on general phase stats."
        else:
            risk = "Standard tactical risk within acceptable heuristic parameters."

        return BowlingOptionRecommendation(
            bowler_id=bowler.id,
            bowler_name=bowler.name,
            bowling_style=bowler.bowling_style,
            overs_bowled_so_far=overs_so_far,
            remaining_quota_overs=remaining_quota,
            recommended_overs=1.0,
            heuristic_suitability_score=min(100.0, max(0.0, heuristic_score)),
            expected_economy_min=exp_econ_min,
            expected_economy_max=exp_econ_max,
            confidence_score=round(avg_confidence, 2),
            key_rationale=rationale,
            risk_assessment=risk,
            is_consecutive_over_compliant=True,
        )

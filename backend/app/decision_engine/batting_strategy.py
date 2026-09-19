"""
SuperScout Backend — Batting Strategy Engine

Evaluates batting order entry, role assignment (Anchor, Accelerator, Finisher),
target strike rate ranges, bowler attack/respect targets, and situational risk.
"""

from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.player import Player
from app.models.batting import BattingPerformance
from app.decision_engine.context import MatchContextEngine
from app.decision_engine.matchup import BatterBowlerMatchupEngine
from app.decision_engine.exceptions import (
    InvalidMatchContextError,
    UnsupportedMatchFormatError,
)
from app.decision_engine.schemas import (
    BattingTacticsRequest,
    BattingTacticsResponse,
    BattingOptionRecommendation,
)


class BattingStrategyEngine:
    """Evaluates batting entry tactics, target strike rates, and situational roles."""

    def __init__(self, db: Session):
        self.db = db
        self.matchup_engine = BatterBowlerMatchupEngine(db)

    def evaluate_batting_options(self, request: BattingTacticsRequest) -> BattingTacticsResponse:
        """
        Evaluate optimal next batter entry and strategy for match situation.
        Raises InvalidMatchContextError or UnsupportedMatchFormatError if input context is invalid.
        """
        ctx_summary = MatchContextEngine.compute_context_summary(request.context)

        if not request.available_batters:
            return BattingTacticsResponse(
                primary_recommendation=None,
                next_in_order_recommendations=[],
            )

        # 1. Determine situational role requirement & target strike rate
        role_req, sr_min, sr_max = self._determine_tactical_role(ctx_summary)

        eligible_recommendations: List[BattingOptionRecommendation] = []

        for b_input in request.available_batters:
            if b_input.is_out:
                continue

            batter = self.db.scalar(select(Player).where(Player.id == b_input.player_id))
            if not batter:
                continue

            rec = self._evaluate_single_batter(
                batter=batter,
                role_req=role_req,
                sr_min=sr_min,
                sr_max=sr_max,
                active_bowler_id=request.active_bowler_id,
                position=b_input.batting_position,
            )
            eligible_recommendations.append(rec)

        # Sort recommendations by confidence score descending, then target strike rate fit
        eligible_recommendations.sort(key=lambda x: (x.confidence_score, x.target_strike_rate_min), reverse=True)

        primary = eligible_recommendations[0] if eligible_recommendations else None
        alternatives = eligible_recommendations[1:] if len(eligible_recommendations) > 1 else []

        return BattingTacticsResponse(
            primary_recommendation=primary,
            next_in_order_recommendations=alternatives,
        )

    def _determine_tactical_role(self, ctx) -> tuple[str, float, float]:
        """Determine required role and target strike rate range based on phase, RRR, and wickets lost."""
        rrr = ctx.required_run_rate if ctx.required_run_rate is not None else ctx.current_run_rate

        if ctx.match_phase == "DEATH" or rrr >= 10.5:
            return "Finisher", 150.0, 210.0
        elif ctx.wickets_lost >= 4 and ctx.match_phase in ("POWERPLAY", "MIDDLE"):
            return "Anchor", 110.0, 135.0
        else:
            return "Accelerator", 130.0, 165.0

    def _evaluate_single_batter(
        self,
        batter: Player,
        role_req: str,
        sr_min: float,
        sr_max: float,
        active_bowler_id: Optional[int],
        position: Optional[int],
    ) -> BattingOptionRecommendation:
        """Evaluate a single batter's historical stats, matchup against active bowler, and risk."""
        stmt = select(BattingPerformance).where(BattingPerformance.player_id == batter.id)
        perfs = list(self.db.scalars(stmt).all())

        tot_runs = sum(p.runs for p in perfs)
        tot_balls = sum(p.balls_faced for p in perfs)
        career_sr = BattingPerformance.calculate_strike_rate(tot_runs, tot_balls) if tot_balls > 0 else 120.0

        attack_targets = []
        respect_targets = []
        matchup_note = ""
        conf = 0.65

        if active_bowler_id:
            try:
                m_res = self.matchup_engine.evaluate_matchup(batter.id, active_bowler_id)
                tag = "Direct H2H" if not m_res.is_fallback_style_matchup else "Style Matchup"
                sr_str = f"{m_res.strike_rate:.1f}" if m_res.strike_rate is not None else "N/A"
                matchup_note = f" | {tag} vs {m_res.bowler_name}: SR {sr_str} ({m_res.confidence_level})"

                if m_res.strike_rate is not None and m_res.strike_rate >= 140.0:
                    attack_targets.append(m_res.bowler_name)
                elif m_res.dismissals >= 2 or (m_res.strike_rate is not None and m_res.strike_rate < 100.0 and m_res.balls >= 12):
                    respect_targets.append(m_res.bowler_name)

                if m_res.confidence_level == "HIGH":
                    conf = 0.90
                elif m_res.confidence_level == "MEDIUM":
                    conf = 0.75
                elif m_res.confidence_level == "LOW":
                    conf = 0.50
                else:
                    conf = 0.30
            except Exception:
                pass

        pos_str = f" (Pos #{position})" if position else ""
        style_desc = batter.batting_style or "Batter"
        rationale = f"{batter.name}{pos_str} ({style_desc}) — Career SR: {career_sr:.1f}. Recommended role: {role_req}.{matchup_note}"

        if role_req == "Finisher" and career_sr < 125.0:
            risk = f"Risk: Career SR ({career_sr:.1f}) is below target Finisher rate ({sr_min})."
        elif role_req == "Anchor" and career_sr > 150.0:
            risk = "Risk: High aggression style carries risk during collapse recovery phase."
        elif conf < 0.5:
            risk = "Sparse matchup evidence; recommendation based primarily on general career stats."
        else:
            risk = "Standard tactical risk; strong situational fit."

        return BattingOptionRecommendation(
            batter_id=batter.id,
            batter_name=batter.name,
            batting_style=batter.batting_style,
            recommended_role=role_req,
            target_strike_rate_min=sr_min,
            target_strike_rate_max=sr_max,
            bowler_targets_to_attack=attack_targets,
            bowler_targets_to_respect=respect_targets,
            confidence_score=round(conf, 2),
            key_rationale=rationale,
            risk_assessment=risk,
        )

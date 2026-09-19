"""
SuperScout Backend — Batter vs Bowler Matchup Engine

Evaluates head-to-head performance statistics between a batter and bowler.
Implements data confidence thresholds and automatic bowling-style fallback
when direct H2H sample size is below 12 balls.
"""

from typing import Optional
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.player import Player
from app.models.matchup import PlayerMatchup
from app.decision_engine.schemas import MatchupAnalysisResponse
from app.decision_engine.exceptions import MatchupNotFoundError


class BatterBowlerMatchupEngine:
    """Evaluates batter vs bowler matchups with data confidence and style fallback."""

    MIN_DIRECT_H2H_BALLS = 12

    def __init__(self, db: Session):
        self.db = db

    def evaluate_matchup(self, batter_id: int, bowler_id: int) -> MatchupAnalysisResponse:
        """
        Evaluate matchup between batter_id and bowler_id.
        Raises MatchupNotFoundError if batter or bowler player ID is not found.
        """
        batter = self.db.scalar(select(Player).where(Player.id == batter_id))
        bowler = self.db.scalar(select(Player).where(Player.id == bowler_id))

        if not batter or not bowler:
            raise MatchupNotFoundError(batter_id, bowler_id)

        # Query direct H2H record
        direct_matchup = self.db.scalar(
            select(PlayerMatchup).where(
                PlayerMatchup.batter_id == batter_id,
                PlayerMatchup.bowler_id == bowler_id,
            )
        )

        if direct_matchup and direct_matchup.balls >= self.MIN_DIRECT_H2H_BALLS:
            return self._build_direct_response(batter, bowler, direct_matchup)

        # Direct sample size is < 12 balls or no direct record -> Execute Style Fallback
        return self._build_style_fallback_response(batter, bowler, direct_matchup)

    def _build_direct_response(
        self, batter: Player, bowler: Player, matchup: PlayerMatchup
    ) -> MatchupAnalysisResponse:
        """Construct response for direct H2H sample size >= 12 balls."""
        balls = matchup.balls
        runs = matchup.runs
        dismissals = matchup.dismissals

        sr = PlayerMatchup.calculate_strike_rate(runs, balls) if balls > 0 else 0.0
        avg = PlayerMatchup.calculate_average(runs, dismissals)
        dot_pct = round((matchup.dot_balls / balls) * 100.0, 2) if balls > 0 else 0.0

        boundary_runs = (matchup.fours * 4) + (matchup.sixes * 6)
        bound_pct = round((boundary_runs / runs) * 100.0, 2) if runs > 0 else 0.0

        if balls >= 30:
            confidence = "HIGH"
        else:
            confidence = "MEDIUM"

        desc = f"Direct H2H: {balls} balls faced, {runs} runs, {dismissals} dismissals."

        return MatchupAnalysisResponse(
            batter_id=batter.id,
            batter_name=batter.name,
            bowler_id=bowler.id,
            bowler_name=bowler.name,
            matches=matchup.matches,
            balls=balls,
            runs=runs,
            dismissals=dismissals,
            strike_rate=sr,
            average=avg,
            dot_ball_pct=dot_pct,
            boundary_pct=bound_pct,
            confidence_level=confidence,
            sample_size_description=desc,
            is_fallback_style_matchup=False,
            style_matchup_note=None,
            has_sufficient_data=True,
            data_availability_reason=None,
        )

    def _build_style_fallback_response(
        self, batter: Player, bowler: Player, direct_matchup: Optional[PlayerMatchup]
    ) -> MatchupAnalysisResponse:
        """Construct response by aggregating batter stats against bowlers of similar bowling style."""
        bowling_style = bowler.bowling_style or (bowler.role.value if hasattr(bowler.role, "value") else str(bowler.role))
        direct_balls = direct_matchup.balls if direct_matchup else 0

        # Query all PlayerMatchup records for batter vs bowlers with same bowling_style or role
        stmt = (
            select(PlayerMatchup)
            .join(Player, PlayerMatchup.bowler_id == Player.id)
            .where(
                PlayerMatchup.batter_id == batter.id,
                (Player.bowling_style == bowler.bowling_style) if bowler.bowling_style else (Player.role == bowler.role),
            )
        )
        style_matchups = list(self.db.scalars(stmt).all())

        if not style_matchups or sum(m.balls for m in style_matchups) == 0:
            # Direct sample < 12 balls and no style fallback data available
            confidence = "LOW" if direct_balls > 0 else "NO_DATA"
            has_data = direct_balls > 0

            return MatchupAnalysisResponse(
                batter_id=batter.id,
                batter_name=batter.name,
                bowler_id=bowler.id,
                bowler_name=bowler.name,
                matches=direct_matchup.matches if direct_matchup else 0,
                balls=direct_balls,
                runs=direct_matchup.runs if direct_matchup else 0,
                dismissals=direct_matchup.dismissals if direct_matchup else 0,
                strike_rate=PlayerMatchup.calculate_strike_rate(direct_matchup.runs, direct_balls) if direct_matchup and direct_balls > 0 else 0.0,
                average=PlayerMatchup.calculate_average(direct_matchup.runs, direct_matchup.dismissals) if direct_matchup else None,
                dot_ball_pct=round((direct_matchup.dot_balls / direct_balls) * 100.0, 2) if direct_matchup and direct_balls > 0 else 0.0,
                boundary_pct=round(((direct_matchup.fours * 4 + direct_matchup.sixes * 6) / direct_matchup.runs) * 100.0, 2) if direct_matchup and direct_matchup.runs > 0 else 0.0,
                confidence_level=confidence,
                sample_size_description=f"Direct H2H: {direct_balls} balls (insufficient sample). No style fallback data available.",
                is_fallback_style_matchup=False,
                style_matchup_note="Direct H2H sample below threshold (< 12 balls) and no historical data found for bowler's style.",
                has_sufficient_data=has_data,
                data_availability_reason="Insufficient direct H2H data and no style fallback data found.",
            )

        tot_matches = sum(m.matches for m in style_matchups)
        tot_balls = sum(m.balls for m in style_matchups)
        tot_runs = sum(m.runs for m in style_matchups)
        tot_dismissals = sum(m.dismissals for m in style_matchups)
        tot_fours = sum(m.fours for m in style_matchups)
        tot_sixes = sum(m.sixes for m in style_matchups)
        tot_dots = sum(m.dot_balls for m in style_matchups)

        sr = PlayerMatchup.calculate_strike_rate(tot_runs, tot_balls) if tot_balls > 0 else 0.0
        avg = PlayerMatchup.calculate_average(tot_runs, tot_dismissals)
        dot_pct = round((tot_dots / tot_balls) * 100.0, 2) if tot_balls > 0 else 0.0
        boundary_runs = (tot_fours * 4) + (tot_sixes * 6)
        bound_pct = round((boundary_runs / tot_runs) * 100.0, 2) if tot_runs > 0 else 0.0

        if tot_balls >= 30:
            confidence = "MEDIUM"
        elif tot_balls >= 1:
            confidence = "LOW"
        else:
            confidence = "NO_DATA"

        note = (
            f"Direct H2H sample size ({direct_balls} balls) is below threshold (12 balls). "
            f"Derived from batter performance vs '{bowling_style}' style history across {tot_balls} balls."
        )
        desc = f"Style Matchup ({bowling_style}): {tot_balls} balls, {tot_runs} runs, {tot_dismissals} dismissals."

        return MatchupAnalysisResponse(
            batter_id=batter.id,
            batter_name=batter.name,
            bowler_id=bowler.id,
            bowler_name=bowler.name,
            matches=tot_matches,
            balls=tot_balls,
            runs=tot_runs,
            dismissals=tot_dismissals,
            strike_rate=sr,
            average=avg,
            dot_ball_pct=dot_pct,
            boundary_pct=bound_pct,
            confidence_level=confidence,
            sample_size_description=desc,
            is_fallback_style_matchup=True,
            style_matchup_note=note,
            has_sufficient_data=True,
            data_availability_reason=None,
        )

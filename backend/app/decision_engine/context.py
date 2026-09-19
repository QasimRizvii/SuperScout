"""
SuperScout Backend — Match Context Engine

Calculates live match situational state, required/current run rates, overs/balls remaining,
phase classification, pressure index, and Duckworth-Lewis-like resource pressure.
"""

from typing import Optional, Tuple
from app.models.enums import MatchType
from app.decision_engine.schemas import MatchContextInput, MatchContextSummary
from app.decision_engine.exceptions import (
    InvalidMatchContextError,
    UnsupportedMatchFormatError,
)


class MatchContextEngine:
    """Calculates cricket match context, run rates, phases, and pressure indices."""

    SUPPORTED_FORMATS = {MatchType.T20, MatchType.ODI, MatchType.T10, MatchType.TEST}

    @staticmethod
    def overs_to_balls(overs: float) -> int:
        """
        Convert cricket overs float notation to integer balls.
        e.g., 14.2 -> 14*6 + 2 = 86 balls.
        Raises InvalidMatchContextError if fractional part is > 5 or overs < 0.
        """
        if overs < 0.0:
            raise InvalidMatchContextError(f"Overs cannot be negative: {overs}")

        full_overs = int(overs)
        part_balls = int(round((overs - full_overs) * 10))

        if part_balls > 5:
            raise InvalidMatchContextError(
                f"Invalid cricket overs notation: {overs}. Fractional digit represents balls delivered (0 to 5)."
            )

        return (full_overs * 6) + part_balls

    @staticmethod
    def balls_to_overs(balls: int) -> float:
        """Convert integer balls to cricket overs float notation (e.g. 86 balls -> 14.2)."""
        if balls < 0:
            return 0.0
        full_overs = balls // 6
        part_balls = balls % 6
        return float(f"{full_overs}.{part_balls}")

    @staticmethod
    def get_format_max_balls(match_type: MatchType) -> int:
        """
        Get maximum legal balls per innings for format.
        Raises UnsupportedMatchFormatError for unsupported or 'Other' formats.
        """
        if match_type == MatchType.T20:
            return 120
        elif match_type == MatchType.ODI:
            return 300
        elif match_type == MatchType.T10:
            return 60
        elif match_type == MatchType.TEST:
            return 540  # 90 overs per day default block
        else:
            fmt_str = match_type.value if hasattr(match_type, 'value') else str(match_type)
            raise UnsupportedMatchFormatError(fmt_str)

    @staticmethod
    def get_bowler_max_overs(match_type: MatchType) -> float:
        """Get maximum legal overs allowed per bowler for format."""
        if match_type == MatchType.T20:
            return 4.0
        elif match_type == MatchType.ODI:
            return 10.0
        elif match_type == MatchType.T10:
            return 2.0
        elif match_type == MatchType.TEST:
            return 90.0
        else:
            fmt_str = match_type.value if hasattr(match_type, 'value') else str(match_type)
            raise UnsupportedMatchFormatError(fmt_str)

    @classmethod
    def determine_phase(cls, match_type: MatchType, overs_bowled: float) -> str:
        """Classify current match phase into POWERPLAY, MIDDLE, or DEATH."""
        balls = cls.overs_to_balls(overs_bowled)

        if match_type == MatchType.T20:
            if balls <= 36:      # 0..6 overs
                return "POWERPLAY"
            elif balls <= 90:    # 6.1..15 overs
                return "MIDDLE"
            else:
                return "DEATH"
        elif match_type == MatchType.ODI:
            if balls <= 60:      # 0..10 overs
                return "POWERPLAY"
            elif balls <= 240:   # 10.1..40 overs
                return "MIDDLE"
            else:
                return "DEATH"
        elif match_type == MatchType.T10:
            if balls <= 18:      # 0..3 overs
                return "POWERPLAY"
            elif balls <= 42:    # 3.1..7 overs
                return "MIDDLE"
            else:
                return "DEATH"
        elif match_type == MatchType.TEST:
            if balls <= 60:
                return "POWERPLAY"
            elif balls <= 450:
                return "MIDDLE"
            else:
                return "DEATH"
        else:
            fmt_str = match_type.value if hasattr(match_type, 'value') else str(match_type)
            raise UnsupportedMatchFormatError(fmt_str)

    @classmethod
    def compute_context_summary(cls, input_ctx: MatchContextInput) -> MatchContextSummary:
        """Computes comprehensive match context summary from input parameters."""
        # 1. Format validation
        max_balls = cls.get_format_max_balls(input_ctx.match_type)

        # 2. Overs notation & bounds validation
        total_balls = cls.overs_to_balls(input_ctx.overs_bowled)

        if total_balls > max_balls:
            raise InvalidMatchContextError(
                f"Overs bowled ({input_ctx.overs_bowled}) exceeds format maximum ({cls.balls_to_overs(max_balls)} overs)."
            )

        wickets_in_hand = 10 - input_ctx.wickets_lost
        if wickets_in_hand < 0 or input_ctx.wickets_lost > 10:
            raise InvalidMatchContextError(f"Wickets lost ({input_ctx.wickets_lost}) must be between 0 and 10.")

        if input_ctx.current_score < 0:
            raise InvalidMatchContextError(f"Current score ({input_ctx.current_score}) cannot be negative.")

        balls_remaining = max_balls - total_balls

        # 3. Current Run Rate (CRR)
        current_rr = 0.0
        if total_balls > 0:
            current_rr = round((input_ctx.current_score / total_balls) * 6.0, 2)

        # 4. Required Run Rate (RRR)
        required_rr: Optional[float] = None
        data_flag = True
        missing_reason = None

        if input_ctx.innings_number in (2, 4) or input_ctx.target_runs is not None:
            if input_ctx.target_runs is None:
                missing_reason = "2nd innings chase context provided without target runs."
                data_flag = False
            else:
                runs_needed = input_ctx.target_runs - input_ctx.current_score
                if runs_needed <= 0:
                    required_rr = 0.0
                elif balls_remaining > 0:
                    required_rr = round((runs_needed / balls_remaining) * 6.0, 2)
                else:
                    required_rr = 99.9  # Target not reached and no balls remaining

        phase = cls.determine_phase(input_ctx.match_type, input_ctx.overs_bowled)

        # 5. Pressure Index (0..100) & Situation Status
        pressure, status = cls._calculate_pressure(
            innings=input_ctx.innings_number,
            wickets_in_hand=wickets_in_hand,
            balls_remaining=balls_remaining,
            max_balls=max_balls,
            crr=current_rr,
            rrr=required_rr,
            target_runs=input_ctx.target_runs,
            current_score=input_ctx.current_score,
        )

        return MatchContextSummary(
            match_type=input_ctx.match_type,
            innings_number=input_ctx.innings_number,
            current_score=input_ctx.current_score,
            wickets_lost=input_ctx.wickets_lost,
            overs_bowled=input_ctx.overs_bowled,
            total_balls_bowled=total_balls,
            balls_remaining=balls_remaining,
            current_run_rate=current_rr,
            required_run_rate=required_rr,
            wickets_in_hand=wickets_in_hand,
            match_phase=phase,
            pressure_index=pressure,
            situation_status=status,
            data_completeness_flag=data_flag,
            missing_data_reason=missing_reason,
        )

    @staticmethod
    def _calculate_pressure(
        innings: int,
        wickets_in_hand: int,
        balls_remaining: int,
        max_balls: int,
        crr: float,
        rrr: Optional[float],
        target_runs: Optional[int],
        current_score: int,
    ) -> Tuple[float, str]:
        """Derives pressure index (0..100) and situation status as a heuristic metric."""
        base_pressure = 30.0

        # Wickets lost factor
        wicket_penalty = (10 - wickets_in_hand) * 7.0

        if innings in (2, 4) and rrr is not None:
            # Chasing scenario
            rate_delta = rrr - crr
            if rate_delta > 0:
                rate_penalty = rate_delta * 8.0
            else:
                rate_penalty = rate_delta * 3.0  # Discount when ahead of required rate

            balls_used_ratio = (max_balls - balls_remaining) / max_balls if max_balls > 0 else 1.0
            pressure = min(100.0, max(0.0, base_pressure + wicket_penalty + rate_penalty + (balls_used_ratio * 15.0)))
        else:
            # 1st Innings scenario
            pressure = min(100.0, max(0.0, base_pressure + wicket_penalty))

        # Determine situation status string
        if pressure < 40.0:
            status = "COMMANDING"
        elif pressure < 65.0:
            status = "BALANCED"
        elif pressure < 85.0:
            status = "PRESSURE"
        else:
            status = "CRITICAL"

        return round(pressure, 1), status

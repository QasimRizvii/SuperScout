"""
SuperScout Backend — AI Bowling Strategy Generator

Synthesizes over-by-over bowling plans combining batsman scoring/dismissal evidence,
bowler strengths, pitch ratings, wind direction, and active field placement.
"""
from typing import List, Optional

from app.models.stadium import StadiumProfile
from app.schemas.stadium import (
    BatsmanIntelResponse,
    BowlerIntelResponse,
    BowlingStrategyResponse,
    FielderMarkerSchema,
    FieldRecommendationRequest,
    OverPlanItem,
    WindAnalysisResponse,
)


class BowlingStrategyEngine:
    @staticmethod
    def generate(
        stadium: StadiumProfile,
        req: FieldRecommendationRequest,
        *,
        fielders: List[FielderMarkerSchema],
        wind: WindAnalysisResponse,
        batsman_intel: Optional[BatsmanIntelResponse] = None,
        bowler_intel: Optional[BowlerIntelResponse] = None,
    ) -> BowlingStrategyResponse:
        style_l = req.bowler_style.lower()
        is_spin = "spin" in style_l or "orthodox" in style_l
        has_deep_mid = any(f.position == "Deep Mid-Wicket" for f in fielders)
        has_deep_cover = any(f.position == "Deep Cover" for f in fielders)
        has_slip = any("Slip" in f.position for f in fielders)

        n_name = stadium.north_end_name or "North End"
        s_name = stadium.south_end_name or "South End"
        rec_end = n_name if req.bowling_end == "north" else s_name
        if wind.headwind_kmh is not None and wind.tailwind_kmh is not None and wind.headwind_kmh > wind.tailwind_kmh + 6.0:
            rec_end = f"{s_name if req.bowling_end == 'north' else n_name} (tailwind advantage vs current {wind.headwind_kmh} km/h headwind)"

        high_spin = (stadium.default_spin_rating or 6.0) >= 7.2
        high_bounce = (stadium.default_bounce_rating or 6.5) >= 7.8

        if is_spin:
            primary_line = "Fourth Stump / Middle-and-Off" if has_deep_mid else "Wide Outside Off (Stump-to-Stump Mix)"
            primary_length = "Good Length (4–5.5m) tempting drive" if high_spin else "Flat Back-of-Length into Pitch"
            primary_delivery = "Stock Spin + Arm Ball / Slider"
            variations = ["Quicker Dart at Stumps", "Tossed-up Carrom / Googly Outside Off", "Wide Yorker-Length Drag"]
        else:
            if req.format.lower() in ("t20", "domestic") and req.over_number >= 16:
                primary_line = "Wide Outside Off / Stump Base"
                primary_length = "Full Blockhole Yorker & Back-of-Length Cutter"
                primary_delivery = "Wide Yorker / Off-Cutter"
            elif has_slip and (req.over_number <= 6 or req.format.lower() == "test"):
                primary_line = "Fourth–Fifth Stump Corridor"
                primary_length = "Full-to-Good Swing Length (5–6.5m)"
                primary_delivery = "Outswinger / Seam Away"
            else:
                primary_line = "Top of Off & Back-of-Length" if has_deep_cover else "Hip / Body Cramper with Deep Square"
                primary_length = "Hard Length (6–7.5m)" if high_bounce else "Slower Off-Cutter Good Length"
                primary_delivery = "Hit-the-Deck Seam / Change of Pace"
            variations = ["Off-Cutter Slower Ball", "Sharp Bouncer (Body Line)", "Stump-Targeted Yorker"]

        # Context-aware bowler change recommendation
        change_advice: Optional[str] = None
        if batsman_intel:
            if is_spin and batsman_intel.vs_spin and batsman_intel.vs_spin.balls >= 30 and batsman_intel.vs_spin.strike_rate > 155.0:
                change_advice = (
                    f"Caution: Batter strikes at {batsman_intel.vs_spin.strike_rate} vs spin "
                    f"({batsman_intel.vs_spin.balls} balls). Consider rotating back to hard-length pace."
                )
            elif (not is_spin) and batsman_intel.vs_pace and batsman_intel.vs_pace.balls >= 30 and batsman_intel.vs_pace.strike_rate > 155.0:
                change_advice = (
                    f"Caution: Batter strikes at {batsman_intel.vs_pace.strike_rate} vs pace "
                    f"({batsman_intel.vs_pace.balls} balls). Consider introducing spin or cross-seam pace-off."
                )

        over_plan: List[OverPlanItem] = []
        target_leg = "Deep Mid-Wicket / Deep Square" if has_deep_mid else "Protected Straight Boundary"
        target_off = "Cover / Deep Point Ring" if has_deep_cover else "Slip / Third Man Cordon"

        ball_templates = [
            (primary_line, primary_length, primary_delivery, target_off, "Establish rhythm to match initial ring & boundary protection."),
            (primary_line, primary_length, variations[0], target_leg, "Introduce subtle pace/flight change while keeping batter reaching."),
            ("Stump Line (Middle & Off)", "Full / Yorking Length" if not is_spin else "Flatter Arm Ball", variations[2], "Straight Stumps", "Exploit front-foot press with bowled/LBW threat."),
            ("Body / Shoulder Line" if not is_spin else "Outside Off (Wide Line)", "Short-of-Length", variations[1], "Square Leg / Third Man", "Test horizontal pull/cut commitment against protected square field."),
            (primary_line, primary_length, primary_delivery, target_off, "Reset batsman's eye back to primary corridor."),
            ("Wide Stump / Fourth Stump", "Yorker / Slower Full" if not is_spin else "Looping Wide", variations[0], target_leg, "Close the over minimizing boundary arc on protected side."),
        ]

        sample_b = batsman_intel.sample_balls if batsman_intel else 0
        conf = "High" if sample_b >= 120 else ("Medium" if sample_b >= 30 else "Context-Only")
        for b_num, (ln, lg, dlv, tz, rsn) in enumerate(ball_templates, start=1):
            over_plan.append(
                OverPlanItem(
                    ball_number=b_num,
                    line=ln,
                    length=lg,
                    delivery_type=dlv,
                    target_zone=tz,
                    reasoning=rsn,
                    confidence=conf,
                )
            )

        summary = (
            f"{primary_delivery} plan along {primary_line} ({primary_length}) paired with "
            f"{req.strategy_mode} field at {stadium.short_name}. "
            + (f"Bowler sample: {bowler_intel.balls_bowled} balls, econ {bowler_intel.economy}. " if bowler_intel and bowler_intel.balls_bowled else "")
            + wind.preferred_end_hint
        )

        return BowlingStrategyResponse(
            recommended_end=rec_end,
            primary_line=primary_line,
            primary_length=primary_length,
            primary_delivery=primary_delivery,
            variations=variations,
            change_of_bowler_advice=change_advice,
            over_plan=over_plan,
            overall_confidence=conf,
            reasoning_summary=summary,
        )


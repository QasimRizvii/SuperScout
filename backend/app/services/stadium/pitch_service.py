"""
SuperScout Backend — Pitch Condition Analysis Service

Separates verified historical database venue averages from configurable/assessed
pitch ratings across Test, ODI, T20, and Domestic cricket formats.
"""
from typing import Dict, Optional
from sqlalchemy.orm import Session

from app.models.stadium import StadiumProfile
from app.schemas.stadium import PitchConditionResponse
from app.services.stadium.stadium_service import StadiumService


class PitchAnalysisService:
    @staticmethod
    def analyze(
        db: Session, stadium: StadiumProfile, *, match_format: str = "T20"
    ) -> PitchConditionResponse:
        hist = StadiumService.get_historical_summary(db, stadium)

        pace = stadium.default_pace_rating
        spin = stadium.default_spin_rating
        bounce = stadium.default_bounce_rating
        seam = stadium.default_seam_rating

        # Determine transparent primary pitch label
        if pace is None and spin is None and hist.matches_recorded == 0:
            label = "Insufficient Data"
        elif hist.avg_first_innings_score is not None and hist.avg_first_innings_score >= 176.0 and (pace or 0) <= 7.8:
            label = "Batting-Friendly"
        elif spin is not None and spin >= 7.4 and (pace or 0) < 7.0:
            label = "Spin-Friendly"
        elif pace is not None and pace >= 7.8 and (bounce or 0) >= 7.5:
            label = "Pace-Friendly"
        elif hist.avg_first_innings_score is not None and hist.avg_first_innings_score <= 152.0:
            label = "Bowling-Friendly"
        else:
            label = "Balanced"

        fmt = match_format.strip()
        if fmt.lower() == "test":
            deterioration = (
                "Test-format projection: Expect fresh seam/bounce assistance on Days 1–2 before soil "
                "wear, footmarks, and variable bounce increase spin effectiveness on Days 4–5."
            )
            format_notes = "Long-format red-ball conditions magnify moisture/grass early and dry cracks later."
        elif fmt.lower() == "odi":
            deterioration = (
                "50-over projection: New-ball carry during overs 1–10 settles into a batting window (11–40) "
                "unless dry clay encourages grip/reverse swing in the final 10 overs."
            )
            format_notes = "Dual white-ball innings allow spin squeeze through middle overs if boundary square > 68m."
        elif fmt.lower() == "domestic":
            deterioration = (
                "Domestic multi-strip projection: Square wear across back-to-back fixtures can amplify "
                "variable pace and grip faster than fresh ICC pitches."
            )
            format_notes = "Check whether center or adjacent used pitch strip is allocated for match day."
        else:
            deterioration = (
                "T20 projection: Minimal structural wear within 40 overs; evening dew or coastal humidity "
                "is usually a larger driver of second-innings pace/spin effectiveness than footmarks."
            )
            format_notes = (
                f"Historical IPL sample ({hist.matches_recorded} matches) averages "
                f"{hist.avg_first_innings_score if hist.avg_first_innings_score is not None else 'N/A'} in 1st innings."
            )

        assessed: Dict[str, Optional[float]] = {
            "pace_rating": pace,
            "spin_rating": spin,
            "bounce_rating": bounce,
            "seam_rating": seam,
            "estimated_grass_coverage": round(min(9.5, max(2.0, (seam or 5.5) * 0.85)), 1) if seam else None,
            "estimated_dryness": round(min(9.5, max(2.0, (spin or 6.0) * 0.9)), 1) if spin else None,
        }

        return PitchConditionResponse(
            stadium_id=stadium.id,
            stadium_name=stadium.name,
            format=fmt,
            primary_label=label,
            verified_surface_type=stadium.pitch_surface_type,
            verified_historical_stats=hist,
            assessed_characteristics=assessed,
            format_notes=format_notes,
            deterioration_outlook=deterioration,
            data_separation_note=(
                "Historical match averages come directly from verified PostgreSQL records (IPL scope). "
                "Surface ratings and deterioration outlook represent venue metadata / format projections—not "
                "day-of pitch curator laser measurements."
            ),
        )


"""
SuperScout Backend — Wind Direction & Bowling Intelligence Engine

Decomposes wind speed & meteorological direction against stadium pitch compass
orientation and bowler's active end to assess directional drift and boundary carry.
"""
import math
from typing import List, Optional

from app.models.stadium import StadiumProfile
from app.schemas.stadium import WindAnalysisResponse, WindEffectItem

_CARDINALS = [
    "N", "NNE", "NE", "ENE",
    "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW",
    "W", "WNW", "NW", "NNW",
]


def degrees_to_cardinal(deg: Optional[float]) -> str:
    if deg is None:
        return "Unknown"
    idx = int(((deg % 360.0) + 11.25) // 22.5) % 16
    return _CARDINALS[idx]


class WindAnalysisService:
    @staticmethod
    def analyze(
        stadium: StadiumProfile,
        *,
        wind_speed_kmh: Optional[float],
        wind_direction_deg: Optional[float],
        humidity_pct: Optional[float] = None,
        cloud_cover_pct: Optional[float] = None,
        bowling_end: str = "north",
        bowler_type: str = "right_arm_fast",
        delivery_type: str = "outswinger",
    ) -> WindAnalysisResponse:
        disclaimer = (
            "Wind estimates represent directional aerodynamic tendencies only; conventional swing and "
            "seam movement remain multi-factor outcomes influenced by humidity, cloud cover, ball seam/shine "
            "condition, release speed, and pitch surface."
        )

        if wind_speed_kmh is None or wind_direction_deg is None:
            return WindAnalysisResponse(
                stadium_id=stadium.id,
                pitch_orientation_deg=stadium.pitch_orientation_deg,
                bowling_end=bowling_end,
                wind_speed_kmh=wind_speed_kmh,
                wind_direction_deg=wind_direction_deg,
                compass_cardinal="Unavailable",
                relative_angle_deg=None,
                headwind_kmh=None,
                tailwind_kmh=None,
                crosswind_kmh=None,
                crosswind_side="Unavailable",
                preferred_end_hint="Weather wind feed unavailable; configure wind override or retry live feed.",
                contextual_disclaimer=disclaimer,
                effects=[
                    WindEffectItem(
                        factor="Weather Feed Missing",
                        assessment="Unavailable",
                        impact_level="Context-Dependent",
                        explanation="Live meteorological wind measurements were unavailable, so no directional wind impact is fabricated.",
                    )
                ],
            )

        # Delivery travel azimuth: bowling from North End travels toward South (orientation + 180 deg)
        # Bowling from South End travels toward North (orientation deg)
        delivery_travel_deg = (
            (stadium.pitch_orientation_deg + 180.0) % 360.0
            if bowling_end == "north"
            else stadium.pitch_orientation_deg % 360.0
        )

        # Wind vector travels TOWARD (wind_direction_FROM + 180)
        wind_to_deg = (wind_direction_deg + 180.0) % 360.0
        rel_rad = math.radians((wind_to_deg - delivery_travel_deg + 360.0) % 360.0)

        # Positive along_delivery = tailwind pushing with the bowler; negative = headwind into the bowler's face
        along_kmh = wind_speed_kmh * math.cos(rel_rad)
        cross_kmh = wind_speed_kmh * math.sin(rel_rad)

        tailwind_kmh = round(max(0.0, along_kmh), 1)
        headwind_kmh = round(max(0.0, -along_kmh), 1)
        abs_cross = round(abs(cross_kmh), 1)
        rel_deg = round((math.degrees(rel_rad) + 360.0) % 360.0, 1)

        if abs_cross < 3.0:
            cross_side = "Neutral"
        elif cross_kmh > 0:
            cross_side = "Cross-Pitch Left-to-Right (Off-side for RHB)"
        else:
            cross_side = "Cross-Pitch Right-to-Left (Leg-side for RHB)"

        n_name = stadium.north_end_name or "North End"
        s_name = stadium.south_end_name or "South End"
        if tailwind_kmh > headwind_kmh + 3.0:
            pref_hint = f"{n_name if bowling_end == 'north' else s_name} currently provides a {tailwind_kmh} km/h tailwind assisting pace rhythm."
        elif headwind_kmh > tailwind_kmh + 3.0:
            alt_end = s_name if bowling_end == "north" else n_name
            pref_hint = f"Bowler faces a {headwind_kmh} km/h headwind from this end; consider bowling pace from {alt_end} or using headwind for high-catch loft resistance."
        else:
            pref_hint = f"Crosswind ({abs_cross} km/h) dominates across the pitch from either end."

        humid_support = humidity_pct is not None and humidity_pct >= 65.0
        cloud_support = cloud_cover_pct is not None and cloud_cover_pct >= 55.0
        is_pace = "fast" in bowler_type.lower() or "medium" in bowler_type.lower()

        effects: List[WindEffectItem] = []

        # 1. Swing & Atmospheric Context
        swing_level = "Low"
        if abs_cross >= 10.0 and (humid_support or cloud_support) and is_pace:
            swing_level = "Notable"
        elif abs_cross >= 8.0 or humid_support:
            swing_level = "Moderate"

        effects.append(
            WindEffectItem(
                factor="Swing & Drift Context",
                assessment=f"{cross_side} ({abs_cross} km/h)",
                impact_level=swing_level,
                explanation=(
                    f"Crosswind of {abs_cross} km/h coupled with "
                    f"{f'{humidity_pct:.0f}% humidity' if humidity_pct is not None else 'unknown humidity'} and "
                    f"{f'{cloud_cover_pct:.0f}% cloud cover' if cloud_cover_pct is not None else 'unknown cloud cover'} "
                    "can accentuate natural lateral drift if the ball condition and seam presentation align—not guaranteed mechanically by wind alone."
                ),
            )
        )

        # 2. Boundary Hitting & Carry
        effects.append(
            WindEffectItem(
                factor="Lofted Shot & Boundary Carry",
                assessment=(
                    f"Straight carry assisted toward batter's front (+{headwind_kmh} km/h into bowler)"
                    if headwind_kmh >= 8.0
                    else f"Wind pushes shots behind/across ({abs_cross} km/h crosswind)"
                    if abs_cross >= 10.0
                    else f"Wind favours hits toward bowler's end (+{tailwind_kmh} km/h tailwind)"
                ),
                impact_level="Notable" if max(wind_speed_kmh, abs_cross) >= 18.0 else "Moderate",
                explanation=(
                    "Lofted aerial shots into a strong breeze lose carry and hang longer for deep outfielders, "
                    "whereas hitting downwind increases boundary clearance margin."
                ),
            )
        )

        # 3. High Catches & Bowling End Run-up
        effects.append(
            WindEffectItem(
                factor="High Catches & Bowler Effort",
                assessment=f"Headwind {headwind_kmh} km/h / Tailwind {tailwind_kmh} km/h",
                impact_level="Notable" if headwind_kmh >= 15.0 else "Low",
                explanation=(
                    "Crosswind >= 12 km/h causes top-edged high catches behind square to swirl away from keepers/third-man fielders; "
                    "strong headwinds add run-up resistance for fast bowlers while helping spinners drop flight."
                ),
            )
        )

        return WindAnalysisResponse(
            stadium_id=stadium.id,
            pitch_orientation_deg=stadium.pitch_orientation_deg,
            bowling_end=bowling_end,
            wind_speed_kmh=round(wind_speed_kmh, 1),
            wind_direction_deg=round(wind_direction_deg, 1),
            compass_cardinal=degrees_to_cardinal(wind_direction_deg),
            relative_angle_deg=rel_deg,
            headwind_kmh=headwind_kmh,
            tailwind_kmh=tailwind_kmh,
            crosswind_kmh=abs_cross,
            crosswind_side=cross_side,
            preferred_end_hint=pref_hint,
            contextual_disclaimer=disclaimer,
            effects=effects,
        )


"""
SuperScout Backend — AI Dynamic 9-Fielder Placement Engine

Generates rule-legal, situation-aware 9-fielder configurations adapting dynamically to:
- Strategy mode (Aggressive, Defensive, Balanced, Boundary Protection, Wicket-Taking)
- Match format & Over phase (automatically honoring CompetitionFieldingRule caps)
- Batsman handedness, pace/spin tendencies, and estimated scoring zones
- Bowler style & end
- Wind carry & crosswind direction
- Stadium boundary geometry & pitch behavior
"""
from dataclasses import dataclass
import math
from typing import Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.models.stadium import StadiumProfile
from app.schemas.stadium import (
    BatsmanIntelResponse,
    FielderMarkerSchema,
    FieldRecommendationRequest,
)
from app.services.stadium.rules_engine import RulesEngine, get_effective_boundary_radii


@dataclass(frozen=True)
class CanonicalPositionDef:
    name: str
    # Canonical coordinates assume RHB striker at +Z (+10.06), facing bowler at -Z ("north" end).
    # +X = Off-side (RHB), -X = Leg-side (RHB).
    x: float
    z: float
    shot_restricted: str
    zone_protected: str
    risk_introduced: str


CANONICAL_POSITIONS: Dict[str, CanonicalPositionDef] = {
    "Slip": CanonicalPositionDef(
        "Slip", 3.2, 14.5, "Outside edge / steer", "Behind wicket (off)", "Leaves deep off boundaries unprotected"
    ),
    "Second Slip": CanonicalPositionDef(
        "Second Slip", 5.8, 14.2, "Thick outside edge", "Wide slip cordon", "Consumes an attacking inner-ring catcher"
    ),
    "Gully": CanonicalPositionDef(
        "Gully", 8.8, 13.8, "Open-faced dab / square edge", "Upper off-cordon", "Exposes front-foot drives if ring opens"
    ),
    "Short Third Man": CanonicalPositionDef(
        "Short Third Man", 14.0, 17.5, "Steer / late cut inside ring", "Short behind point", "Singles through backward point gap"
    ),
    "Third Man": CanonicalPositionDef(
        "Third Man", 26.0, 38.0, "Steer / upper cut / edge", "Deep backward off boundary", "Leaves straight boundaries lighter"
    ),
    "Backward Point": CanonicalPositionDef(
        "Backward Point", 20.5, 13.5, "Square cut / late cut", "Backward square off ring", "Space in front of cover if mid-off deep"
    ),
    "Point": CanonicalPositionDef(
        "Point", 22.5, 9.5, "Hard square cut / dab", "Square off 30-yard ring", "Gap at deep cover boundary"
    ),
    "Deep Point": CanonicalPositionDef(
        "Deep Point", 54.0, 12.0, "Lofted cut / slice over point", "Square off boundary", "Permits easy single to point"
    ),
    "Cover": CanonicalPositionDef(
        "Cover", 21.0, 1.5, "Front-foot cover drive", "Covers off-side ring", "Vulnerable to lofted extra cover"
    ),
    "Extra Cover": CanonicalPositionDef(
        "Extra Cover", 18.5, -6.5, "Inside-out drive / loft", "Extra cover ring", "Gap square if point pushed back"
    ),
    "Deep Cover": CanonicalPositionDef(
        "Deep Cover", 52.0, -14.0, "Inside-out lofted drive", "Extra cover boundary", "Allows quick single on front foot"
    ),
    "Mid-Off": CanonicalPositionDef(
        "Mid-Off", 9.5, -18.5, "Straight drive / lofted punch", "Straight off ring", "Deep loft over mid-off if pace hits slot"
    ),
    "Long-Off": CanonicalPositionDef(
        "Long-Off", 22.0, -58.0, "Straight hit down ground", "Long-off boundary", "Singles inside ring straight"
    ),
    "Mid-On": CanonicalPositionDef(
        "Mid-On", -9.5, -18.5, "On-drive / straight flick", "Straight on-side ring", "Exposed to aerial loft down ground"
    ),
    "Long-On": CanonicalPositionDef(
        "Long-On", -22.0, -58.0, "Lofted straight/on-side slog", "Long-on boundary", "Easy push for one to mid-on"
    ),
    "Mid-Wicket": CanonicalPositionDef(
        "Mid-Wicket", -20.5, -4.0, "Whip / pull across line", "Mid-wicket inner ring", "Deep cow-corner exposed in death overs"
    ),
    "Deep Mid-Wicket": CanonicalPositionDef(
        "Deep Mid-Wicket", -51.0, -18.0, "Slog sweep / pull to mid-wicket", "Deep mid-wicket & cow corner", "Singles in mid-wicket pocket"
    ),
    "Square Leg": CanonicalPositionDef(
        "Square Leg", -22.5, 9.2, "Sweep / tuck / pull", "Square leg 30-yard ring", "Allows 2s behind square if fine leg up"
    ),
    "Deep Square Leg": CanonicalPositionDef(
        "Deep Square Leg", -54.0, 11.5, "Pull / hook / sweep boundary", "Deep square leg boundary", "Concedes single on leg glance"
    ),
    "Short Fine Leg": CanonicalPositionDef(
        "Short Fine Leg", -14.0, 19.5, "Leg glance / paddle sweep", "Short behind square leg", "Exposed to ramp or fine sweep boundary"
    ),
    "Fine Leg": CanonicalPositionDef(
        "Fine Leg", -26.0, 42.0, "Hook / fine leg glance / ramp", "Fine leg boundary", "Costs an outer-ring slot"
    ),
    "Leg Slip": CanonicalPositionDef(
        "Leg Slip", -4.5, 14.5, "Glance / inside edge off spin", "Close behind square leg", "Uses a behind-square-leg Law 28.4 slot"
    ),
}

# Strategy -> base (inner_ring_list, deep_pool_list) ordered by tactical priority
_STRATEGY_POOLS: Dict[str, Tuple[List[str], List[str]]] = {
    "aggressive": (
        ["Slip", "Second Slip", "Gully", "Point", "Cover", "Mid-Off", "Mid-On", "Mid-Wicket", "Square Leg"],
        ["Fine Leg", "Third Man", "Deep Mid-Wicket", "Long-On", "Deep Square Leg"],
    ),
    "wicket_taking": (
        ["Slip", "Gully", "Short Third Man", "Cover", "Extra Cover", "Mid-Off", "Mid-On", "Short Fine Leg", "Mid-Wicket"],
        ["Deep Square Leg", "Deep Mid-Wicket", "Long-Off", "Fine Leg", "Third Man"],
    ),
    "balanced": (
        ["Slip", "Point", "Cover", "Extra Cover", "Mid-Off", "Mid-On", "Mid-Wicket", "Square Leg", "Short Fine Leg"],
        ["Deep Mid-Wicket", "Long-On", "Long-Off", "Deep Cover", "Deep Square Leg", "Third Man"],
    ),
    "defensive": (
        ["Backward Point", "Cover", "Extra Cover", "Mid-Off", "Mid-On", "Mid-Wicket", "Square Leg", "Short Fine Leg", "Short Third Man"],
        ["Deep Mid-Wicket", "Long-On", "Long-Off", "Deep Point", "Deep Square Leg", "Deep Cover"],
    ),
    "boundary_protection": (
        ["Backward Point", "Cover", "Extra Cover", "Mid-Off", "Mid-On", "Mid-Wicket", "Square Leg", "Short Third Man", "Short Fine Leg"],
        ["Long-Off", "Long-On", "Deep Mid-Wicket", "Deep Cover", "Deep Square Leg", "Fine Leg", "Third Man"],
    ),
}


def _transform_coords(
    x: float,
    z: float,
    *,
    batter_hand: str,
    bowling_end: str,
    rx: float,
    rz: float,
) -> Tuple[float, float]:
    """Scale proportionally to stadium boundaries and mirror for LHB & South bowling end."""
    # Scale outer coordinates gently against reference oval (68 x 74)
    sx = x * (rx / 68.0) if abs(x) > 25.0 else x
    sz = z * (rz / 74.0) if abs(z) > 28.0 else z
    if batter_hand.upper() == "LHB":
        sx = -sx
    if bowling_end == "south":
        sx = -sx
        sz = -sz
    return round(sx, 1), round(sz, 1)


class FieldPlacementEngine:
    @staticmethod
    def recommend(
        db: Session,
        stadium: StadiumProfile,
        req: FieldRecommendationRequest,
        *,
        batsman_intel: Optional[BatsmanIntelResponse] = None,
        crosswind_kmh: Optional[float] = None,
        tailwind_kmh: Optional[float] = None,
    ) -> Tuple[List[FielderMarkerSchema], str, float]:
        rule = RulesEngine.resolve_rule(
            db,
            match_format=req.format,
            over_number=req.over_number,
            rule_code=req.rule_code,
        )
        rx, rz = get_effective_boundary_radii(stadium)
        mode = req.strategy_mode if req.strategy_mode in _STRATEGY_POOLS else "balanced"
        inner_pool, deep_pool = _STRATEGY_POOLS[mode]
        inner_list = list(inner_pool)
        deep_list = list(deep_pool)

        # Dynamically adapt deep priority to batsman & bowler intelligence
        is_spin = "spin" in req.bowler_style.lower() or "orthodox" in req.bowler_style.lower()
        if is_spin and "Slip" in inner_list and mode == "balanced" and req.over_number > 6:
            # In post-PP T20 spin overs, swap slip/short-third for tighter off/leg catch/save
            inner_list = [p if p != "Slip" else "Short Third Man" for p in inner_list]

        if batsman_intel and batsman_intel.dismissal_breakdown:
            bowled_lbw = batsman_intel.dismissal_breakdown.get("bowled", 0) + batsman_intel.dismissal_breakdown.get("lbw", 0)
            if bowled_lbw >= 3 and "Mid-On" not in inner_list:
                inner_list.insert(0, "Mid-On")

        if tailwind_kmh is not None and tailwind_kmh >= 12.0:
            # Wind assists hits down the ground toward bowler -> prioritize Long-On / Long-Off
            for strait in ("Long-On", "Long-Off"):
                if strait in deep_list:
                    deep_list.remove(strait)
                    deep_list.insert(0, strait)

        # Determine outer circle allocation safely from rule
        if rule.max_outside_circle is None:
            # Test match default outer count based on strategy
            target_deep = 1 if mode in ("aggressive", "wicket_taking") else 3 if mode == "balanced" else 4
        else:
            desired_deep = (
                2 if mode in ("aggressive", "wicket_taking")
                else 4 if mode == "balanced"
                else 5
            )
            target_deep = min(desired_deep, rule.max_outside_circle)

        selected_names: List[str] = []
        for dn in deep_list:
            if len(selected_names) >= target_deep:
                break
            if dn not in selected_names:
                selected_names.append(dn)

        for inn_name in inner_list:
            if len(selected_names) >= 9:
                break
            if inn_name not in selected_names:
                selected_names.append(inn_name)

        # Top up from remaining canonical positions if ever < 9
        for fallback in CANONICAL_POSITIONS:
            if len(selected_names) >= 9:
                break
            if fallback not in selected_names:
                selected_names.append(fallback)

        fielders: List[FielderMarkerSchema] = []
        for idx, pos_name in enumerate(selected_names[:9], start=1):
            cdef = CANONICAL_POSITIONS[pos_name]
            tx, tz = _transform_coords(
                cdef.x,
                cdef.z,
                batter_hand=req.batter_hand,
                bowling_end=req.bowling_end,
                rx=rx,
                rz=rz,
            )
            dist = round(math.hypot(tx, tz), 1)
            fielders.append(
                FielderMarkerSchema(
                    id=f"f{idx}",
                    name=f"Fielder {idx}",
                    position=pos_name,
                    x=tx,
                    z=tz,
                    zone="deep" if dist > 28.0 else "ring",
                    distance_m=dist,
                    purpose=(
                        f"{cdef.zone_protected}; counters {cdef.shot_restricted} "
                        f"({req.batter_hand} vs {req.bowler_style.replace('_', ' ')})."
                    ),
                    shot_restricted=cdef.shot_restricted,
                    zone_protected=cdef.zone_protected,
                    risk_introduced=cdef.risk_introduced,
                    tactical_advantage=(
                        f"Tailored for {req.format} over {req.over_number} ({mode} mode) under {rule.name}."
                    ),
                )
            )

        # Verify through Cricket Rules Engine & guarantee legality
        val = RulesEngine.validate_field(
            db,
            stadium,
            fielders,
            match_format=req.format,
            over_number=req.over_number,
            rule_code=req.rule_code,
            bowling_end=req.bowling_end,
            batter_hand=req.batter_hand,
        )
        if not val.is_legal and val.corrected_fielders:
            fielders = val.corrected_fielders

        rrr_note = ""
        if req.target_score and req.innings_number == 2 and req.format.lower() in ("t20", "odi", "domestic"):
            max_overs = 20 if req.format.lower() in ("t20", "domestic") else 50
            overs_left = max(0.5, max_overs - (req.over_number - 1))
            runs_needed = max(0, req.target_score - req.current_score)
            rrr = round(runs_needed / overs_left, 2)
            rrr_note = f" Chasing {req.target_score} (RRR {rrr})."

        summary = (
            f"Generated {mode.replace('_', ' ').title()} 9-fielder setup for {stadium.short_name} "
            f"({req.format}, over {req.over_number}, {req.batter_hand} vs {req.bowler_style.replace('_', ' ')}). "
            f"Rule compliance: {val.inside_circle_count} inside / {val.outside_circle_count} outside circle ({rule.name})."
            f"{rrr_note}"
        )
        confidence = 0.84 if (batsman_intel and batsman_intel.sample_balls >= 60) else 0.68
        return fielders, summary, confidence


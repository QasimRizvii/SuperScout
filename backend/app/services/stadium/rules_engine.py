"""
SuperScout Backend — Configurable Cricket Fielding Restriction Validation Engine

Coordinate convention (meters, Top-down 3D XZ ground plane):
- Pitch center = (0, 0), main pitch axis runs along Z between -10.06m and +10.06m.
- When `bowling_end == "north"`:
    - Bowler runs in from -Z and delivers toward +Z.
    - Striker stands at +Z (+8.84m popping crease).
    - Behind striker (keeper / slips / third man / fine leg) is Z > +8.84m.
    - For RHB facing -Z: Off-side is +X (left on screen looking from bowler, right from batter's stance -> wait: from batter facing North (-Z), RHB's off-side is East (+X) and leg-side is West (-X)!).
    - Let's keep this geometry crystal-clear and consistent across 3D, 2D, and validation:
      When striker faces toward bowler:
        - `off_sign = +1` for RHB, `-1` for LHB (relative to batter's facing direction!).
        - Let `forward_dot` be along the vector FROM striker crease TOWARD bowler end:
          - If `bowling_end == "north"` (striker at +10.06, facing -Z): forward is `-Z`, behind crease is `z > +8.84`. Batter's right (Off for RHB) is `+X`!
          - If `bowling_end == "south"` (striker at -10.06, facing +Z): forward is `+Z`, behind crease is `z < -8.84`. Batter's right (Off for RHB) is `-X`!
- Inner Fielding Circle ("30-yard oval"): two semicircles of radius `circle_radius_yards * 0.9144` (27.432m)
  centered at each middle stump `(0, -10.06)` and `(0, +10.06)` joined by parallel straight lines!
"""
import math
from typing import List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.stadium import CompetitionFieldingRule, StadiumProfile
from app.schemas.stadium import (
    CompetitionRuleResponse,
    FielderMarkerSchema,
    FieldValidationResponse,
    FieldValidationViolation,
)
from app.services.stadium.stadium_service import StadiumService

HALF_PITCH_STUMP_Z = 10.06
POPPING_CREASE_FROM_CENTER_Z = 8.84


def distance_to_inner_circle_axis(x: float, z: float) -> float:
    """Exact minimum Euclidean distance (meters) from fielder (x, z) to the 22-yard pitch spine."""
    clamped_z = max(-HALF_PITCH_STUMP_Z, min(HALF_PITCH_STUMP_Z, z))
    return math.hypot(x, z - clamped_z)


def is_behind_square_leg(
    x: float, z: float, *, bowling_end: str = "north", batter_hand: str = "RHB"
) -> bool:
    """
    Determine if fielder stands behind the striker's popping crease on the leg side (MCC Law 28.4).
    """
    is_rhb = batter_hand.upper() != "LHB"
    if bowling_end == "north":
        # Striker stands at +Z facing -Z. Behind crease = z > +8.84m.
        # For RHB facing -Z, leg side is -X; for LHB facing -Z, leg side is +X.
        behind_crease = z > POPPING_CREASE_FROM_CENTER_Z + 0.01
        on_leg_side = x < 0.0 if is_rhb else x > 0.0
        return behind_crease and on_leg_side
    else:
        # Striker stands at -Z facing +Z. Behind crease = z < -8.84m.
        # For RHB facing +Z, leg side is +X; for LHB facing +Z, leg side is -X.
        behind_crease = z < -POPPING_CREASE_FROM_CENTER_Z - 0.01
        on_leg_side = x > 0.0 if is_rhb else x < 0.0
        return behind_crease and on_leg_side


def get_effective_boundary_radii(stadium: StadiumProfile) -> Tuple[float, float]:
    """Return (rx_square, rz_straight) radii in meters (uses configured dims or 70m reference oval)."""
    sq_vals = [v for v in (stadium.boundary_square_off_m, stadium.boundary_square_leg_m) if v is not None]
    rx = sum(sq_vals) / len(sq_vals) if sq_vals else 68.0
    rz = stadium.boundary_straight_m if stadium.boundary_straight_m is not None else 74.0
    return rx, rz


class RulesEngine:
    @staticmethod
    def resolve_rule(
        db: Session, *, match_format: str = "T20", over_number: int = 7, rule_code: Optional[str] = None
    ) -> CompetitionRuleResponse:
        StadiumService.ensure_seeded(db)
        if rule_code:
            explicit = db.scalar(
                select(CompetitionFieldingRule).where(CompetitionFieldingRule.code == rule_code)
            )
            if explicit:
                return CompetitionRuleResponse.model_validate(explicit)

        fmt_l = match_format.strip().lower()
        if fmt_l == "test":
            code = "ICC_TEST_STANDARD"
        elif fmt_l == "odi":
            if over_number <= 10:
                code = "ICC_ODI_PP1"
            elif over_number <= 40:
                code = "ICC_ODI_PP2"
            else:
                code = "ICC_ODI_PP3"
        elif fmt_l == "domestic":
            code = "IPL_T20_PP" if over_number <= 6 else "DOMESTIC_T20_NON_PP"
        else:
            code = "IPL_T20_PP" if over_number <= 6 else "IPL_T20_NON_PP"

        rule = db.scalar(select(CompetitionFieldingRule).where(CompetitionFieldingRule.code == code))
        if rule is None:
            rule = db.scalars(select(CompetitionFieldingRule)).first()
        return CompetitionRuleResponse.model_validate(rule)

    @staticmethod
    def validate_field(
        db: Session,
        stadium: StadiumProfile,
        fielders: List[FielderMarkerSchema],
        *,
        match_format: str = "T20",
        over_number: int = 7,
        rule_code: Optional[str] = None,
        bowling_end: str = "north",
        batter_hand: str = "RHB",
    ) -> FieldValidationResponse:
        rule = RulesEngine.resolve_rule(
            db, match_format=match_format, over_number=over_number, rule_code=rule_code
        )
        circle_m = rule.circle_radius_yards * 0.9144
        rx, rz = get_effective_boundary_radii(stadium)

        # Clone & annotate each fielder cleanly without mutating caller list
        annotated: List[FielderMarkerSchema] = []
        outside_ids: List[str] = []
        inside_ids: List[str] = []
        behind_leg_ids: List[str] = []
        out_of_bounds_ids: List[str] = []

        for f in fielders:
            dist = distance_to_inner_circle_axis(f.x, f.z)
            is_outside = dist > circle_m + 0.05
            zone = "deep" if is_outside else ("close" if dist <= 13.0 else "ring")

            if is_outside:
                outside_ids.append(f.id)
            else:
                inside_ids.append(f.id)

            if is_behind_square_leg(f.x, f.z, bowling_end=bowling_end, batter_hand=batter_hand):
                behind_leg_ids.append(f.id)

            ellipse_norm = ((f.x / max(40.0, rx)) ** 2) + ((f.z / max(40.0, rz)) ** 2)
            if ellipse_norm > 1.03:
                out_of_bounds_ids.append(f.id)

            annotated.append(
                FielderMarkerSchema(
                    **{
                        **f.model_dump(),
                        "zone": zone,
                        "distance_m": round(math.hypot(f.x, f.z), 1),
                        "is_valid": True,
                        "violation_reason": None,
                    }
                )
            )

        violations: List[FieldValidationViolation] = []
        bad_reasons: dict[str, List[str]] = {f.id: [] for f in annotated}

        # 1. Exact 9-fielder check
        if len(annotated) != 9:
            violations.append(
                FieldValidationViolation(
                    code="INVALID_FIELDER_COUNT",
                    severity="critical",
                    scope="Laws of Cricket (9 fielders + bowler & keeper)",
                    message=f"Field has {len(annotated)} fielders; exactly 9 non-keeper/non-bowler fielders are required.",
                    affected_fielder_ids=[f.id for f in annotated],
                    suggested_fix="Add or remove markers until exactly 9 fielders are placed.",
                )
            )

        # 2. Maximum outside 30-yard circle
        if rule.max_outside_circle is not None and len(outside_ids) > rule.max_outside_circle:
            excess_ids = outside_ids[rule.max_outside_circle :]
            msg = (
                f"{len(outside_ids)} fielders are outside the {rule.circle_radius_yards:.0f}-yard circle "
                f"(maximum {rule.max_outside_circle} permitted under {rule.name})."
            )
            violations.append(
                FieldValidationViolation(
                    code="MAX_OUTSIDE_CIRCLE_EXCEEDED",
                    severity="critical",
                    scope=rule.rule_scope,
                    message=msg,
                    affected_fielder_ids=excess_ids,
                    suggested_fix=f"Bring {len(outside_ids) - rule.max_outside_circle} deep fielder(s) inside the 30-yard circle.",
                )
            )
            for fid in excess_ids:
                bad_reasons[fid].append("Exceeds outer circle fielder cap")

        # 3. Minimum inside circle
        if rule.min_inside_circle is not None and len(inside_ids) < rule.min_inside_circle:
            violations.append(
                FieldValidationViolation(
                    code="MIN_INSIDE_CIRCLE_UNMET",
                    severity="critical",
                    scope=rule.rule_scope,
                    message=(
                        f"Only {len(inside_ids)} fielders inside the 30-yard circle; "
                        f"at least {rule.min_inside_circle} required under {rule.name}."
                    ),
                    affected_fielder_ids=outside_ids,
                    suggested_fix="Move outer fielders inside the 30-yard circle.",
                )
            )

        # 4. MCC Law 28.4 — max 2 behind square leg
        if len(behind_leg_ids) > rule.max_behind_square_leg:
            excess_leg = behind_leg_ids[rule.max_behind_square_leg :]
            violations.append(
                FieldValidationViolation(
                    code="MCC_LAW_28_4_BEHIND_SQUARE_LEG",
                    severity="critical",
                    scope="Laws of Cricket (MCC Law 28.4)",
                    message=(
                        f"{len(behind_leg_ids)} fielders positioned behind square leg; "
                        f"maximum {rule.max_behind_square_leg} allowed under MCC Law 28.4."
                    ),
                    affected_fielder_ids=excess_leg,
                    suggested_fix="Move excess leg-side fielder(s) in front of the striker's popping crease (e.g. forward square leg / mid-wicket).",
                )
            )
            for fid in excess_leg:
                bad_reasons[fid].append("MCC Law 28.4: >2 behind square leg")

        # 5. Ground boundary containment
        if out_of_bounds_ids:
            violations.append(
                FieldValidationViolation(
                    code="OUTSIDE_BOUNDARY_ROPE",
                    severity="critical",
                    scope="Boundary Rope Geometry",
                    message=f"{len(out_of_bounds_ids)} fielder(s) placed outside the stadium boundary perimeter.",
                    affected_fielder_ids=out_of_bounds_ids,
                    suggested_fix="Move flagged fielders inside the boundary rope.",
                )
            )
            for fid in out_of_bounds_ids:
                bad_reasons[fid].append("Outside stadium boundary perimeter")

        for f in annotated:
            reasons = bad_reasons.get(f.id) or []
            if reasons:
                f.is_valid = False
                f.violation_reason = "; ".join(reasons)

        # Compute deterministic legal auto-correction snapshot whenever invalid
        corrected: Optional[List[FielderMarkerSchema]] = None
        if violations:
            corrected = RulesEngine._build_legal_correction(
                annotated,
                rule=rule,
                circle_m=circle_m,
                rx=rx,
                rz=rz,
                bowling_end=bowling_end,
                batter_hand=batter_hand,
            )

        return FieldValidationResponse(
            is_legal=(len(violations) == 0),
            rule_applied=rule,
            total_fielders=len(annotated),
            inside_circle_count=len(inside_ids),
            outside_circle_count=len(outside_ids),
            behind_square_leg_count=len(behind_leg_ids),
            violations=violations,
            corrected_fielders=corrected,
        )

    @staticmethod
    def _build_legal_correction(
        fielders: List[FielderMarkerSchema],
        *,
        rule: CompetitionRuleResponse,
        circle_m: float,
        rx: float,
        rz: float,
        bowling_end: str,
        batter_hand: str,
    ) -> List[FielderMarkerSchema]:
        fixed = [FielderMarkerSchema(**f.model_dump()) for f in fielders]
        # 1. Clamp any out-of-bounds marker inside 96% boundary ellipse
        for f in fixed:
            e = ((f.x / max(40.0, rx)) ** 2) + ((f.z / max(40.0, rz)) ** 2)
            if e > 0.96:
                scale = math.sqrt(0.92 / e)
                f.x = round(f.x * scale, 1)
                f.z = round(f.z * scale, 1)

        # 2. Bring excess behind-square-leg fielders just in front of popping crease
        behind = [
            f
            for f in fixed
            if is_behind_square_leg(f.x, f.z, bowling_end=bowling_end, batter_hand=batter_hand)
        ]
        if len(behind) > rule.max_behind_square_leg:
            for f in behind[rule.max_behind_square_leg :]:
                f.z = 5.0 if bowling_end == "north" else -5.0
                f.position = f"{f.position} (Adjusted Forward)"

        # 3. Pull excess deep fielders inward to 25.0m ring edge
        if rule.max_outside_circle is not None:
            outside = [
                f for f in fixed if distance_to_inner_circle_axis(f.x, f.z) > circle_m
            ]
            if len(outside) > rule.max_outside_circle:
                for f in outside[rule.max_outside_circle :]:
                    dist = max(0.1, math.hypot(f.x, f.z))
                    target_r = max(18.0, circle_m - 3.0)
                    f.x = round((f.x / dist) * target_r, 1)
                    f.z = round((f.z / dist) * target_r, 1)
                    f.zone = "ring"

        for f in fixed:
            f.is_valid = True
            f.violation_reason = None
            f.distance_m = round(math.hypot(f.x, f.z), 1)
        return fixed


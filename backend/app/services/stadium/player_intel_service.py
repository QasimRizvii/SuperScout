"""
SuperScout Backend — Ball-by-Ball Batsman, Bowler & Opponent Weakness Analytics

Queries real PostgreSQL Delivery, BattingPerformance, BowlingPerformance, and PlayerMatchup
tables while transparently reporting sample sizes and separating verified Cricsheet counts
from tactical scoring-zone inferences.
"""
from collections import defaultdict
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.batting import BattingPerformance
from app.models.bowling import BowlingPerformance
from app.models.enums import PlayerRole
from app.models.foundation import Delivery
from app.models.match import Match
from app.models.matchup import PlayerMatchup
from app.models.player import Player
from app.schemas.stadium import (
    BatsmanIntelResponse,
    BowlerIntelResponse,
    OpponentWeaknessItem,
    OpponentWeaknessResponse,
    PhaseStatSplit,
    ScoringZoneEstimate,
)

MIN_WEAKNESS_SAMPLE_BALLS = 24


def _classify_bowler_category(role: Optional[PlayerRole], style: Optional[str]) -> str:
    style_l = (style or "").lower()
    role_l = (role.value if hasattr(role, "value") else str(role or "")).lower()
    if (
        "spin" in style_l
        or "orthodox" in style_l
        or "chinaman" in style_l
        or role_l == PlayerRole.SPINNER.value
    ):
        return "spin"
    if (
        "fast" in style_l
        or "medium" in style_l
        or "seam" in style_l
        or role_l in (PlayerRole.FAST_BOWLER.value, PlayerRole.MEDIUM_FAST_BOWLER.value)
    ):
        return "pace"
    return "unclassified"


class PlayerIntelService:
    @staticmethod
    def analyze_batsman(db: Session, player_id: int) -> Optional[BatsmanIntelResponse]:
        player = db.scalar(select(Player).where(Player.id == player_id))
        if not player:
            return None

        bat_rows = db.execute(
            select(BattingPerformance, Match.match_date)
            .join(Match, Match.id == BattingPerformance.match_id)
            .where(BattingPerformance.player_id == player_id)
            .order_by(desc(Match.match_date), desc(BattingPerformance.id))
        ).all()

        recent_runs = [b.runs for b, _ in bat_rows[:10]]
        positions = [b.batting_position for b, _ in bat_rows if b.batting_position is not None]
        inferred_pos = round(sum(positions) / len(positions)) if positions else None
        sample_matches = len({b.match_id for b, _ in bat_rows})

        deliv_rows = db.execute(
            select(
                Delivery.phase,
                Delivery.runs_batter,
                Delivery.extras_type,
                Delivery.is_legal_ball,
                Delivery.is_boundary_four,
                Delivery.is_boundary_six,
                Delivery.is_wicket,
                Delivery.dismissal_kind,
                Delivery.player_out_id,
                Player.role,
                Player.bowling_style,
            )
            .join(Player, Player.id == Delivery.bowler_id)
            .where(Delivery.batter_id == player_id)
        ).all()

        phase_agg: Dict[str, Dict[str, int]] = defaultdict(
            lambda: {"balls": 0, "runs": 0, "dots": 0, "bounds": 0, "outs": 0}
        )
        vs_agg: Dict[str, Dict[str, int]] = defaultdict(
            lambda: {"balls": 0, "runs": 0, "dots": 0, "bounds": 0, "outs": 0}
        )
        dismissal_counts: Dict[str, int] = defaultdict(int)

        tot_balls = tot_runs = tot_dots = tot_bounds = tot_rot_balls = tot_outs = 0
        tot_fours = tot_sixes = 0

        for ph, r_bat, ext_type, is_legal, is_4, is_6, is_wk, d_kind, out_pid, b_role, b_style in deliv_rows:
            is_batter_ball = (ext_type or "").lower() != "wides"
            b_inc = 1 if is_batter_ball else 0
            tot_balls += b_inc
            tot_runs += r_bat
            if is_batter_ball and r_bat == 0:
                tot_dots += 1
            if is_batter_ball and r_bat in (1, 2, 3) and not is_4 and not is_6:
                tot_rot_balls += 1
            if is_4:
                tot_bounds += 1
                tot_fours += 1
            if is_6:
                tot_bounds += 1
                tot_sixes += 1

            out_here = 1 if (is_wk and (out_pid is None or out_pid == player_id)) else 0
            tot_outs += out_here
            if out_here and d_kind:
                dismissal_counts[str(d_kind)] += 1

            p_key = ph if ph in ("powerplay", "middle", "death") else "middle"
            phase_agg[p_key]["balls"] += b_inc
            phase_agg[p_key]["runs"] += r_bat
            if is_batter_ball and r_bat == 0:
                phase_agg[p_key]["dots"] += 1
            if is_4 or is_6:
                phase_agg[p_key]["bounds"] += 1
            phase_agg[p_key]["outs"] += out_here

            cat = _classify_bowler_category(b_role, b_style)
            if cat in ("pace", "spin"):
                vs_agg[cat]["balls"] += b_inc
                vs_agg[cat]["runs"] += r_bat
                if is_batter_ball and r_bat == 0:
                    vs_agg[cat]["dots"] += 1
                if is_4 or is_6:
                    vs_agg[cat]["bounds"] += 1
                vs_agg[cat]["outs"] += out_here

        # Fallback cleanly to BattingPerformance totals if deliveries absent (e.g. unit fixtures)
        if tot_balls == 0 and bat_rows:
            tot_runs = sum(b.runs for b, _ in bat_rows)
            tot_balls = sum(b.balls_faced for b, _ in bat_rows)
            tot_fours = sum(b.fours for b, _ in bat_rows)
            tot_sixes = sum(b.sixes for b, _ in bat_rows)
            tot_bounds = tot_fours + tot_sixes
            tot_outs = sum(1 for b, _ in bat_rows if b.dismissal_type and str(b.dismissal_type) != "not_out")

        sr = round((tot_runs / tot_balls) * 100.0, 2) if tot_balls > 0 else 0.0
        avg = round(tot_runs / tot_outs, 2) if tot_outs > 0 else None
        dot_pct = round((tot_dots / tot_balls) * 100.0, 1) if tot_balls > 0 else 0.0
        bound_pct = round((tot_bounds / tot_balls) * 100.0, 1) if tot_balls > 0 else 0.0
        rot_pct = round((tot_rot_balls / tot_balls) * 100.0, 1) if tot_balls > 0 else 0.0

        def _build_split(label: str, d: Dict[str, int]) -> PhaseStatSplit:
            b = d["balls"]
            return PhaseStatSplit(
                phase=label,
                balls=b,
                runs=d["runs"],
                dismissals=d["outs"],
                strike_rate=round((d["runs"] / b) * 100.0, 2) if b > 0 else 0.0,
                dot_pct=round((d["dots"] / b) * 100.0, 1) if b > 0 else 0.0,
                boundary_pct=round((d["bounds"] / b) * 100.0, 1) if b > 0 else 0.0,
            )

        phase_splits = [_build_split(p, phase_agg[p]) for p in ("powerplay", "middle", "death")]

        # Statistical zone propensity estimates (transparently tagged as tactical estimates)
        pp_sr = phase_agg["powerplay"]["runs"] / max(1, phase_agg["powerplay"]["balls"]) * 100.0
        death_sr = phase_agg["death"]["runs"] / max(1, phase_agg["death"]["balls"]) * 100.0
        six_share = (tot_sixes * 6) / max(1, tot_runs) * 100.0
        four_share = (tot_fours * 4) / max(1, tot_runs) * 100.0

        is_lhb = player.batting_style and "left" in player.batting_style.lower()
        mirror = -1.0 if is_lhb else 1.0
        estimated_zones = [
            ScoringZoneEstimate(
                zone="Cover / Extra Cover",
                angle_center_deg=(65.0 * mirror) % 360.0,
                tendency_score=round(min(95.0, 48.0 + four_share * 0.65), 1),
                is_boundary_zone=four_share >= 35.0,
                basis="Estimated from boundary 4s proportion & powerplay scoring rate (not Hawk-Eye XY).",
            ),
            ScoringZoneEstimate(
                zone="Mid-Wicket / Cow Corner",
                angle_center_deg=(285.0 if not is_lhb else 75.0),
                tendency_score=round(min(96.0, 45.0 + six_share * 1.15 + (death_sr > 145) * 10), 1),
                is_boundary_zone=six_share >= 18.0,
                basis="Estimated from 6s share & death-overs scoring rate.",
            ),
            ScoringZoneEstimate(
                zone="Straight / Long-Off & Long-On",
                angle_center_deg=180.0,
                tendency_score=round(min(92.0, 42.0 + (sr > 130) * 15.0 + six_share * 0.5), 1),
                is_boundary_zone=sr >= 135.0,
                basis="Estimated from overall strike rate and straight lofted six ratios.",
            ),
            ScoringZoneEstimate(
                zone="Third Man / Point (Square Off)",
                angle_center_deg=(35.0 if not is_lhb else 325.0),
                tendency_score=round(min(90.0, 40.0 + (pp_sr > 125) * 12.0 + rot_pct * 0.45), 1),
                is_boundary_zone=pp_sr >= 135.0,
                basis="Estimated from powerplay glide/cut tempo & strike rotation.",
            ),
            ScoringZoneEstimate(
                zone="Square Leg / Fine Leg",
                angle_center_deg=(320.0 if not is_lhb else 40.0),
                tendency_score=round(min(88.0, 38.0 + rot_pct * 0.6), 1),
                is_boundary_zone=False,
                basis="Estimated from singles/twos strike-rotation rate.",
            ),
        ]

        bat_hand = None
        if player.batting_style:
            bat_hand = "LHB" if "left" in player.batting_style.lower() else "RHB"

        return BatsmanIntelResponse(
            player_id=player.id,
            player_name=player.name,
            photo_url=player.profile_image_url,
            role=player.role.value if hasattr(player.role, "value") else str(player.role),
            batting_hand=bat_hand,
            batting_style=player.batting_style,
            inferred_batting_position=inferred_pos,
            sample_matches=sample_matches,
            sample_balls=tot_balls,
            runs=tot_runs,
            average=avg,
            strike_rate=sr,
            boundary_pct=bound_pct,
            dot_ball_pct=dot_pct,
            rotation_pct=rot_pct,
            dismissals=tot_outs,
            dismissal_breakdown=dict(dismissal_counts),
            recent_form_runs=recent_runs,
            phase_splits=phase_splits,
            vs_pace=_build_split("vs_pace", vs_agg["pace"]) if vs_agg["pace"]["balls"] > 0 else None,
            vs_spin=_build_split("vs_spin", vs_agg["spin"]) if vs_agg["spin"]["balls"] > 0 else None,
            estimated_zones=estimated_zones,
            data_availability_note=(
                "Runs, strike rate, dot%, boundary%, phases, and dismissal kinds are verified from "
                "PostgreSQL Cricsheet ball-by-ball records. Wagon-wheel shot XY zones & ball speeds "
                "are not present in Cricsheet and are surfaced as labelled statistical inferences."
            ),
        )

    @staticmethod
    def analyze_bowler(
        db: Session, player_id: int, batter_id: Optional[int] = None
    ) -> Optional[BowlerIntelResponse]:
        player = db.scalar(select(Player).where(Player.id == player_id))
        if not player:
            return None

        bowl_rows = db.execute(
            select(BowlingPerformance, Match.match_date)
            .join(Match, Match.id == BowlingPerformance.match_id)
            .where(BowlingPerformance.player_id == player_id)
            .order_by(desc(Match.match_date), desc(BowlingPerformance.id))
        ).all()

        recent_wkts = [bw.wickets for bw, _ in bowl_rows[:10]]
        sample_matches = len({bw.match_id for bw, _ in bowl_rows})

        deliv_rows = db.execute(
            select(
                Delivery.phase,
                Delivery.runs_total,
                Delivery.runs_batter,
                Delivery.extras_type,
                Delivery.is_legal_ball,
                Delivery.is_boundary_four,
                Delivery.is_boundary_six,
                Delivery.is_wicket,
                Delivery.dismissal_kind,
            ).where(Delivery.bowler_id == player_id)
        ).all()

        phase_agg: Dict[str, Dict[str, int]] = defaultdict(
            lambda: {"balls": 0, "runs": 0, "dots": 0, "bounds": 0, "outs": 0}
        )
        tot_balls = tot_runs = tot_dots = tot_bounds = tot_wkts = wides = noballs = 0
        bowler_wicket_kinds = {"bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket", "hit_wicket"}

        for ph, r_tot, r_bat, ext_type, is_legal, is_4, is_6, is_wk, d_kind in deliv_rows:
            ext_l = (ext_type or "").lower()
            is_bye = ext_l in ("byes", "legbyes")
            conceded = 0 if is_bye else r_tot
            tot_runs += conceded
            if ext_l == "wides":
                wides += 1
            if ext_l == "noballs":
                noballs += 1
            b_inc = 1 if is_legal else 0
            tot_balls += b_inc
            if is_legal and conceded == 0:
                tot_dots += 1
            if is_4 or is_6:
                tot_bounds += 1
            w_here = 1 if (is_wk and (d_kind or "").lower() in bowler_wicket_kinds) else 0
            tot_wkts += w_here

            p_key = ph if ph in ("powerplay", "middle", "death") else "middle"
            phase_agg[p_key]["balls"] += b_inc
            phase_agg[p_key]["runs"] += conceded
            if is_legal and conceded == 0:
                phase_agg[p_key]["dots"] += 1
            if is_4 or is_6:
                phase_agg[p_key]["bounds"] += 1
            phase_agg[p_key]["outs"] += w_here

        if tot_balls == 0 and bowl_rows:
            tot_runs = sum(bw.runs_conceded for bw, _ in bowl_rows)
            tot_wkts = sum(bw.wickets for bw, _ in bowl_rows)
            tot_balls = sum(
                bw.balls_bowled if bw.balls_bowled is not None else (int(bw.overs) * 6 + round((bw.overs - int(bw.overs)) * 10))
                for bw, _ in bowl_rows
            )

        overs_val = round((tot_balls // 6) + (tot_balls % 6) / 10.0, 1)
        econ = round(tot_runs / (tot_balls / 6.0), 2) if tot_balls > 0 else 0.0
        b_avg = round(tot_runs / tot_wkts, 2) if tot_wkts > 0 else None
        b_sr = round(tot_balls / tot_wkts, 1) if tot_wkts > 0 else None
        dot_pct = round((tot_dots / tot_balls) * 100.0, 1) if tot_balls > 0 else 0.0
        b_conc_pct = round((tot_bounds / tot_balls) * 100.0, 1) if tot_balls > 0 else 0.0

        phase_splits: List[PhaseStatSplit] = []
        for ph in ("powerplay", "middle", "death"):
            d = phase_agg[ph]
            b = d["balls"]
            phase_splits.append(
                PhaseStatSplit(
                    phase=ph,
                    balls=b,
                    runs=d["runs"],
                    dismissals=d["outs"],
                    strike_rate=round(b / d["outs"], 1) if d["outs"] > 0 else 0.0,
                    dot_pct=round((d["dots"] / b) * 100.0, 1) if b > 0 else 0.0,
                    boundary_pct=round((d["bounds"] / b) * 100.0, 1) if b > 0 else 0.0,
                    economy=round(d["runs"] / (b / 6.0), 2) if b > 0 else 0.0,
                )
            )

        h2h: Optional[Dict[str, Any]] = None
        if batter_id is not None:
            mu = db.scalar(
                select(PlayerMatchup).where(
                    PlayerMatchup.batter_id == batter_id,
                    PlayerMatchup.bowler_id == player_id,
                )
            )
            if mu and mu.balls_faced > 0:
                h2h = {
                    "balls_faced": mu.balls_faced,
                    "runs": mu.runs,
                    "dismissals": mu.dismissals,
                    "strike_rate": mu.strike_rate,
                    "dot_ball_pct": mu.dot_ball_percentage,
                    "boundary_pct": mu.boundary_percentage,
                }

        b_arm = None
        if player.bowling_style:
            b_arm = "Left-arm" if "left" in player.bowling_style.lower() else "Right-arm"

        role_s = (player.role.value if hasattr(player.role, "value") else str(player.role)).lower()
        is_spin = "spin" in (player.bowling_style or "").lower() or role_s == PlayerRole.SPINNER.value
        rec_deliveries = (
            [
                {"delivery": "Good-Length Off-Stump / Fourth Stump", "reason": "Controls scoring angle while threatening top edge and bowled/LBW."},
                {"delivery": "Flighted Slider / Arm Ball", "reason": "Challenges cross-bat sweep/slog batters when surface grips."},
            ]
            if is_spin
            else [
                {"delivery": "Hard Good-Length Top of Off", "reason": "Restricts clean horizontal bat swing with square/cover protection."},
                {"delivery": "Wide / Stump-Line Yorker & Back-of-Hand Slower", "reason": "Key death-over containment options when boundary riders are stationed."},
            ]
        )

        return BowlerIntelResponse(
            player_id=player.id,
            player_name=player.name,
            photo_url=player.profile_image_url,
            role=role_s,
            bowling_style=player.bowling_style,
            bowling_arm=b_arm,
            sample_matches=sample_matches,
            balls_bowled=tot_balls,
            overs_bowled=overs_val,
            runs_conceded=tot_runs,
            wickets=tot_wkts,
            economy=econ,
            bowling_average=b_avg,
            bowling_strike_rate=b_sr,
            dot_ball_pct=dot_pct,
            boundary_conceded_pct=b_conc_pct,
            wides=wides,
            no_balls=noballs,
            recent_form_wickets=recent_wkts,
            phase_splits=phase_splits,
            head_to_head_vs_batter=h2h,
            recommended_deliveries=rec_deliveries,
            data_availability_note=(
                "Economy, phase splits, dot%, boundary conceded%, wides, and head-to-head matchups "
                "are calculated from real PostgreSQL ball-by-ball records. Ball speed & release trajectory "
                "metrics are not included in Cricsheet."
            ),
        )

    @staticmethod
    def predict_opponent_weaknesses(
        db: Session, batter_id: int, bowler_id: Optional[int] = None
    ) -> Optional[OpponentWeaknessResponse]:
        intel = PlayerIntelService.analyze_batsman(db, batter_id)
        if not intel:
            return None

        min_date, max_date = db.execute(
            select(func.min(Match.match_date), func.max(Match.match_date))
            .join(Delivery, Delivery.match_id == Match.id)
            .where(Delivery.batter_id == batter_id)
        ).one()
        period_str = f"{min_date} to {max_date}" if min_date and max_date else None

        vulns: List[OpponentWeaknessItem] = []

        def _confidence(balls: int) -> str:
            if balls >= 150:
                return "High"
            if balls >= 60:
                return "Medium"
            if balls >= MIN_WEAKNESS_SAMPLE_BALLS:
                return "Low"
            return "Insufficient Sample"

        # 1. Pace vs Spin Splits (evaluated strictly with sample threshold)
        for label, split in [("Pace Bowling", intel.vs_pace), ("Spin Bowling", intel.vs_spin)]:
            if not split or split.balls == 0:
                continue
            conf = _confidence(split.balls)
            if conf != "Insufficient Sample" and (split.strike_rate < 122.0 or split.dot_pct >= 38.0 or (split.dismissals >= 3 and (split.runs / split.dismissals) < 22.0)):
                w_score = round(min(92.0, max(20.0, (split.dot_pct * 0.9) + max(0.0, 130.0 - split.strike_rate) * 0.6)), 1)
                vulns.append(
                    OpponentWeaknessItem(
                        category="bowling_style",
                        title=f"Vulnerability vs {label}",
                        weakness_score_pct=w_score,
                        sample_balls=split.balls,
                        runs=split.runs,
                        dismissals=split.dismissals,
                        strike_rate=split.strike_rate,
                        dot_pct=split.dot_pct,
                        boundary_pct=split.boundary_pct,
                        historical_period=period_str,
                        confidence=conf,
                        recommendation=(
                            f"Batter has scored {split.runs} runs off {split.balls} balls (SR {split.strike_rate}, "
                            f"{split.dot_pct}% dots, {split.dismissals} dismissals) against classified {label.lower()} "
                            f"in the available sample. Consider attacking early with {label.lower()} when match context aligns."
                        ),
                        methodology="Calculated from ball-by-ball dot% and strike-rate deficit against threshold (min 24 balls).",
                    )
                )

        # 2. Phase Vulnerabilities (Powerplay / Middle / Death)
        for ph in intel.phase_splits:
            conf = _confidence(ph.balls)
            if conf == "Insufficient Sample":
                continue
            if ph.dot_pct >= 38.0 or ph.strike_rate < 118.0:
                w_score = round(min(90.0, (ph.dot_pct * 0.85) + max(0.0, 125.0 - ph.strike_rate) * 0.5), 1)
                vulns.append(
                    OpponentWeaknessItem(
                        category="match_phase",
                        title=f"High Dot-Ball Pressure in {ph.phase.title()} Overs",
                        weakness_score_pct=w_score,
                        sample_balls=ph.balls,
                        runs=ph.runs,
                        dismissals=ph.dismissals,
                        strike_rate=ph.strike_rate,
                        dot_pct=ph.dot_pct,
                        boundary_pct=ph.boundary_pct,
                        historical_period=period_str,
                        confidence=conf,
                        recommendation=(
                            f"During {ph.phase} overs, batter records {ph.dot_pct}% dots across {ph.balls} balls "
                            f"(SR {ph.strike_rate}). Squeeze singles inside the ring to force high-risk release shots."
                        ),
                        methodology="Phase-level ball-by-ball dot density and strike-rate analysis.",
                    )
                )

        # 3. Dismissal Pattern Propensity
        if intel.sample_balls >= MIN_WEAKNESS_SAMPLE_BALLS and intel.dismissals >= 3:
            caught_n = intel.dismissal_breakdown.get("caught", 0) + intel.dismissal_breakdown.get("caught and bowled", 0)
            stump_hit_n = intel.dismissal_breakdown.get("bowled", 0) + intel.dismissal_breakdown.get("lbw", 0)
            if stump_hit_n / intel.dismissals >= 0.30:
                pct = round((stump_hit_n / intel.dismissals) * 100.0, 1)
                vulns.append(
                    OpponentWeaknessItem(
                        category="dismissal_zone",
                        title="Bowled / LBW Vulnerability at the Stumps",
                        weakness_score_pct=pct,
                        sample_balls=intel.sample_balls,
                        runs=intel.runs,
                        dismissals=stump_hit_n,
                        strike_rate=intel.strike_rate,
                        dot_pct=intel.dot_ball_pct,
                        boundary_pct=intel.boundary_pct,
                        historical_period=period_str,
                        confidence=_confidence(intel.sample_balls),
                        recommendation=(
                            f"{stump_hit_n} of {intel.dismissals} dismissals ({pct}%) are bowled or LBW. "
                            "Attack the stumps with late swing, arm-balls, or yorkers alongside a straight mid-on/mid-wicket ring."
                        ),
                        methodology="Dismissal mode share across verified innings (min 3 dismissals & 24 balls).",
                    )
                )
            elif caught_n / intel.dismissals >= 0.65:
                pct = round((caught_n / intel.dismissals) * 100.0, 1)
                vulns.append(
                    OpponentWeaknessItem(
                        category="dismissal_zone",
                        title="Aerial Catch-Out Propensity",
                        weakness_score_pct=pct,
                        sample_balls=intel.sample_balls,
                        runs=intel.runs,
                        dismissals=caught_n,
                        strike_rate=intel.strike_rate,
                        dot_pct=intel.dot_ball_pct,
                        boundary_pct=intel.boundary_pct,
                        historical_period=period_str,
                        confidence=_confidence(intel.sample_balls),
                        recommendation=(
                            f"{caught_n} of {intel.dismissals} dismissals ({pct}%) are caught. "
                            "Keep catching protection in primary lofted boundary arcs (deep mid-wicket/long-on/deep cover)."
                        ),
                        methodology="Caught dismissal fraction across verified innings.",
                    )
                )

        # 4. Specific Bowler Head-to-Head Matchup (when bowler selected)
        if bowler_id is not None:
            mu = db.scalar(
                select(PlayerMatchup).where(
                    PlayerMatchup.batter_id == batter_id,
                    PlayerMatchup.bowler_id == bowler_id,
                )
            )
            if mu and mu.balls_faced > 0:
                conf = _confidence(mu.balls_faced)
                w_pct = (
                    round(min(95.0, (mu.dismissals * 22.0) + (mu.dot_ball_percentage * 0.5)), 1)
                    if conf != "Insufficient Sample"
                    else None
                )
                vulns.append(
                    OpponentWeaknessItem(
                        category="head_to_head",
                        title="Direct Head-to-Head Matchup Record",
                        weakness_score_pct=w_pct,
                        sample_balls=mu.balls_faced,
                        runs=mu.runs,
                        dismissals=mu.dismissals,
                        strike_rate=mu.strike_rate,
                        dot_pct=mu.dot_ball_percentage,
                        boundary_pct=mu.boundary_percentage,
                        historical_period=period_str,
                        confidence=conf,
                        recommendation=(
                            f"Direct matchup sample: {mu.runs} runs off {mu.balls_faced} balls "
                            f"({mu.dismissals} dismissals, SR {mu.strike_rate}). "
                            + (
                                "Sample < 24 balls — treat as directional context only, not a confirmed weakness."
                                if conf == "Insufficient Sample"
                                else "Sufficient historical matchup evidence to anchor line/length strategy."
                            )
                        ),
                        methodology="Verified PlayerMatchup head-to-head record with sample sufficiency gate.",
                    )
                )

        evidence_msg = (
            f"Evaluated {intel.sample_balls} historical deliveries across {intel.sample_matches} matches "
            f"({period_str or 'No historical dates'}). Weaknesses are suppressed whenever sample size < {MIN_WEAKNESS_SAMPLE_BALLS} balls."
        )
        return OpponentWeaknessResponse(
            batter_id=intel.player_id,
            batter_name=intel.player_name,
            bowler_id=bowler_id,
            vulnerabilities=vulns,
            evidence_summary=evidence_msg,
        )


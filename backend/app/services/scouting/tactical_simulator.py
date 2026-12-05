"""
SuperScout Backend — Tactical Role Simulation Engine

Lightweight tactical usage evaluator assessing role suitability against empirical metrics.
"""
from typing import Dict, List, Optional, Any, Tuple
from app.models.player import Player
from app.services.analytics.schemas import PlayerAnalyticsOverviewResponse
from app.services.scouting.schemas import TacticalRoleFitResponse


class TacticalSimulatorEngine:
    """Evaluates player tactical role fit against specific match scenarios."""

    @staticmethod
    def evaluate_tactical_role(
        player: Player,
        analytics: PlayerAnalyticsOverviewResponse,
        evaluated_role: str,
    ) -> TacticalRoleFitResponse:
        
        req_clean = evaluated_role.strip().lower()
        score_obj = analytics.intelligence_score
        batting = analytics.batting
        bowling = analytics.bowling
        confidence = score_obj.confidence_factor if score_obj else 0.5

        runs = batting.runs if batting else 0
        bat_avg = float(batting.batting_average.value) if (batting and batting.batting_average and batting.batting_average.value is not None) else 0.0
        sr = float(batting.strike_rate.value) if (batting and batting.strike_rate and batting.strike_rate.value is not None) else 0.0
        wickets = bowling.wickets if bowling else 0
        econ = float(bowling.economy_rate.value) if (bowling and bowling.economy_rate and bowling.economy_rate.value is not None) else 99.0

        bat_phases = batting.phases.model_dump() if (batting and hasattr(batting, "phases")) else {}
        bowl_phases = bowling.phases.model_dump() if (bowling and hasattr(bowling, "phases")) else {}
        overall_score = score_obj.overall_score if score_obj else 0.0
        phase_impact_score = (
            score_obj.phase_impact_score.score
            if (score_obj and getattr(score_obj, "phase_impact_score", None) is not None)
            else 0.0
        )

        advantages: List[str] = []
        disadvantages: List[str] = []
        supporting_metrics: Dict[str, Any] = {}

        # 1. Opener
        if "opener" in req_clean or "opening" in req_clean:
            pp_bat = bat_phases.get("powerplay") or {}
            pp_sr_val = pp_bat.get("strike_rate")
            pp_sr = float(pp_sr_val) if pp_sr_val is not None else sr
            suitability = round(min(100.0, max(0.0, (bat_avg * 1.5 + (sr / 1.5)) * 0.5 + (overall_score * 0.5))), 1)
            supporting_metrics = {"batting_average": bat_avg, "overall_strike_rate": sr, "powerplay_strike_rate": pp_sr}
            if batting and batting.sample_size > 0:
                if bat_avg >= 30.0:
                    advantages.append(f"Proven top-order run producer (average {bat_avg:.1f}).")
                if sr >= 130.0:
                    advantages.append(f"Fast powerplay starter ({sr:.1f} SR).")
                if bat_avg < 20.0:
                    disadvantages.append("Low batting average increases top-order collapse risk.")
                if sr < 115.0:
                    disadvantages.append("Slow scoring rate reduces powerplay efficiency.")
            else:
                disadvantages.append("No recorded batting innings available to verify opening output.")

        # 2. Middle Order / Specialist Batter
        elif "middle" in req_clean or req_clean == "batter":
            suitability = round(min(100.0, max(0.0, (bat_avg * 1.6 + sr * 0.4) * 0.5 + (overall_score * 0.5))), 1)
            supporting_metrics = {"batting_average": bat_avg, "strike_rate": sr, "total_runs": runs}
            if batting and batting.sample_size > 0:
                if bat_avg >= 32.0:
                    advantages.append(f"Strong middle-overs anchor ({bat_avg:.1f} average).")
                if sr >= 125.0:
                    advantages.append("Good spin and pace rotation capability.")
                if sr < 110.0:
                    disadvantages.append("Inability to accelerate when run rate required rises.")
            else:
                disadvantages.append("No recorded batting innings available for middle-order evaluation.")

        # 3. Finisher
        elif "finisher" in req_clean:
            death_bat = bat_phases.get("death") or bat_phases.get("death_overs") or {}
            death_sr_val = death_bat.get("strike_rate")
            death_sr = float(death_sr_val) if death_sr_val is not None else sr
            b_pct_val = batting.boundary_percentage.value if (batting and batting.boundary_percentage) else None
            b_pct = float(b_pct_val) if b_pct_val is not None else 0.0
            eff_sr = death_sr if death_sr_val is not None else sr
            suitability = round(min(100.0, max(0.0, (eff_sr * 0.5 + b_pct * 0.5) * 0.6 + (phase_impact_score * 0.4))), 1)
            supporting_metrics = {"death_strike_rate": death_sr, "overall_strike_rate": sr, "boundary_pct": b_pct}
            if batting and batting.sample_size > 0:
                if eff_sr >= 140.0:
                    advantages.append(f"Explosive strike rate ({eff_sr:.1f}) in final overs.")
                if b_pct >= 60.0:
                    advantages.append(f"High boundary production ({b_pct:.1f}% runs from boundaries).")
                if eff_sr < 125.0:
                    disadvantages.append("Lacks power hitting needed for death overs finishing.")
            else:
                disadvantages.append("No recorded batting innings available for finisher evaluation.")

        # 4. Wicketkeeper / Wicketkeeper-Batter
        elif "wicketkeeper" in req_clean or "keeper" in req_clean:
            is_wk = bool(getattr(player, "is_wicketkeeper", False)) or "keeper" in str(getattr(player.role, "value", player.role)).lower()
            wk_bonus = 75.0 if is_wk else 30.0
            bat_contrib = min(100.0, bat_avg * 1.4 + sr * 0.3) if (batting and batting.sample_size > 0) else 0.0
            suitability = round(min(100.0, max(0.0, wk_bonus * 0.4 + bat_contrib * 0.3 + overall_score * 0.3)), 1)
            supporting_metrics = {"is_wicketkeeper": is_wk, "batting_average": bat_avg, "strike_rate": sr}
            if is_wk:
                advantages.append("Verified wicketkeeping capability provides specialist glovework.")
            else:
                disadvantages.append("Player is not flagged as a specialist wicketkeeper.")
            if batting and batting.sample_size > 0 and sr >= 130.0:
                advantages.append(f"Adds scoring pace ({sr:.1f} SR) alongside keeping duties.")

        # 5. Powerplay Bowler / Fast or Medium-Fast Bowler
        elif "powerplay" in req_clean or "fast" in req_clean or "pace" in req_clean:
            pp_bowl = bowl_phases.get("powerplay") or {}
            pp_econ_val = pp_bowl.get("economy")
            pp_econ = float(pp_econ_val) if pp_econ_val is not None else econ
            has_bowl = bool(bowling and bowling.sample_size > 0)
            econ_score = max(0.0, (10.0 - pp_econ) * 10.0) if has_bowl else 0.0
            suitability = round(min(100.0, max(0.0, econ_score * 0.5 + (overall_score * 0.5))), 1)
            supporting_metrics = {"powerplay_economy": pp_econ if has_bowl else None, "overall_economy": econ if has_bowl else None, "total_wickets": wickets}
            if has_bowl:
                if pp_econ <= 7.5:
                    advantages.append(f"Tight new-ball economy ({pp_econ:.2f}).")
                if wickets >= 5:
                    advantages.append("Early wicket threat in opening 6 overs.")
                if pp_econ >= 9.0:
                    disadvantages.append("High powerplay economy rate.")
            else:
                disadvantages.append("No recorded bowling spells available for powerplay/pace evaluation.")

        # 6. Death Bowler
        elif "death" in req_clean:
            death_bowl = bowl_phases.get("death") or bowl_phases.get("death_overs") or {}
            death_econ_val = death_bowl.get("economy")
            death_econ = float(death_econ_val) if death_econ_val is not None else econ
            has_bowl = bool(bowling and bowling.sample_size > 0)
            econ_score = max(0.0, (12.0 - death_econ) * 8.0) if has_bowl else 0.0
            suitability = round(min(100.0, max(0.0, econ_score * 0.5 + (overall_score * 0.5))), 1)
            supporting_metrics = {"death_economy": death_econ if has_bowl else None, "overall_economy": econ if has_bowl else None, "wickets": wickets}
            if has_bowl:
                if death_econ <= 8.5:
                    advantages.append(f"Exceptional death overs execution ({death_econ:.2f} economy).")
                if death_econ >= 10.5:
                    disadvantages.append("Concedes high run volume in closing overs.")
            else:
                disadvantages.append("No recorded bowling spells available for death-overs evaluation.")

        # 7. Spinner / General Bowler
        elif "spin" in req_clean or req_clean == "bowler":
            has_bowl = bool(bowling and bowling.sample_size > 0)
            econ_score = max(0.0, (11.0 - econ) * 9.0) if has_bowl else 0.0
            suitability = round(min(100.0, max(0.0, econ_score * 0.5 + (overall_score * 0.5))), 1)
            supporting_metrics = {"overall_economy": econ if has_bowl else None, "wickets": wickets}
            if has_bowl:
                if econ <= 7.5:
                    advantages.append(f"Controlled economy rate ({econ:.2f}).")
                if wickets >= 3:
                    advantages.append(f"Wicket-taking threat ({wickets} wickets).")
                if econ >= 9.5:
                    disadvantages.append("High economy rate increases middle-overs pressure.")
            else:
                disadvantages.append("No recorded bowling spells available for bowling evaluation.")

        # 8. All-rounder / Default
        else:
            player_role_str = str(player.role.value if hasattr(player.role, "value") else player.role).lower()
            is_ar = "all_rounder" in player_role_str or "all-rounder" in player_role_str
            base_score = 85.0 if is_ar else 55.0
            suitability = round(min(100.0, max(0.0, base_score * 0.5 + (overall_score * 0.5))), 1)
            supporting_metrics = {"batting_average": bat_avg, "strike_rate": sr, "wickets": wickets, "economy": econ if (bowling and bowling.sample_size > 0) else None}
            if is_ar:
                advantages.append("Dual capability balances team playing XI composition.")
            else:
                advantages.append("Specialist focus provides baseline role reliability.")

        if not advantages:
            advantages.append("Provides functional baseline performance for requested role.")
        if not disadvantages:
            disadvantages.append("No critical metric vulnerability detected in available match data.")

        return TacticalRoleFitResponse(
            player_id=player.id,
            player_name=player.name,
            evaluated_role=evaluated_role,
            suitability_score=suitability,
            supporting_metrics=supporting_metrics,
            advantages=advantages,
            disadvantages=disadvantages,
            confidence=round(confidence, 2),
        )

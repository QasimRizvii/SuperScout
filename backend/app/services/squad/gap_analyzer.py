"""
SuperScout Backend — Squad Role Gap & Recruitment Analyzer

Identifies squad deficiencies, assigns recruitment priorities, and searches database for target recruits.
"""
from typing import Dict, List, Optional, Set, Tuple
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.models.auction import AuctionTransaction
from app.models.batting import BattingPerformance
from app.models.bowling import BowlingPerformance
from app.models.enums import AuctionStatus, PlayerRole
from app.models.match import Match
from app.models.player import Player
from app.models.team import Team
from app.services.analytics.player import PlayerAnalyticsService
from app.services.analytics.schemas import PlayerAnalyticsOverviewResponse
from app.services.squad.balance_analyzer import SquadBalanceAnalyzer
from app.services.squad.role_classifier import RoleClassifier
from app.services.squad.schemas import (
    RecruitCandidate,
    RoleGapRecommendation,
)


class RoleGapAnalyzer:
    """Engine for auditing squad deficiencies and identifying database recruitment candidates."""

    @classmethod
    def identify_gaps(
        cls,
        db: Session,
        team_id: int,
        team_name: str,
        players: List[Player],
        analytics_map: Dict[int, PlayerAnalyticsOverviewResponse],
    ) -> List[RoleGapRecommendation]:

        squad_ids = {p.id for p in players}
        balance_report = SquadBalanceAnalyzer.analyze_squad(
            team_id, team_name, players, analytics_map
        )
        dist = balance_report.role_distribution
        phase = balance_report.phase_coverage

        gaps: List[RoleGapRecommendation] = []

        # Gap 1: Wicketkeeper
        if dist.wicketkeepers_count < 2:
            priority = "CRITICAL" if dist.wicketkeepers_count == 0 else "HIGH"
            reason = "Squad has 0 specialist keepers!" if dist.wicketkeepers_count == 0 else "Only 1 keeper in squad; backup required."
            target_profile = "Wicketkeeper-Batter with high intelligence score and reliable glovework."

            candidates = cls._find_candidates(
                db,
                squad_ids,
                roles=[PlayerRole.WICKETKEEPER, PlayerRole.WICKETKEEPER_BATTER],
                include_wicketkeepers=True,
            )
            gaps.append(
                RoleGapRecommendation(
                    gap_title="Wicketkeeping Coverage & Depth",
                    priority=priority,
                    reason=reason,
                    target_player_profile=target_profile,
                    candidate_players=candidates,
                )
            )

        # Gap 2: Death Bowling
        if phase.death_bowlers_count < 2:
            priority = "HIGH" if phase.death_bowlers_count == 0 else "MEDIUM"
            reason = "Lack of proven death bowlers exposes squad to late-overs run leaks."
            target_profile = "Fast Bowler or Specialist death bowler with low economy rate in overs 16-20."

            candidates = cls._find_candidates(db, squad_ids, roles=[PlayerRole.FAST_BOWLER, PlayerRole.MEDIUM_FAST_BOWLER, PlayerRole.BOWLER])
            gaps.append(
                RoleGapRecommendation(
                    gap_title="Death Bowling Specialization",
                    priority=priority,
                    reason=reason,
                    target_player_profile=target_profile,
                    candidate_players=candidates,
                )
            )

        # Gap 3: All-Rounders
        if dist.all_rounders_count < 2:
            reason = "Insufficient all-rounders limits playing XI flexibility and bowling options."
            target_profile = "Pace or Spin All-Rounder capable of batting in middle order and bowling 2+ overs."

            candidates = cls._find_candidates(db, squad_ids, roles=[PlayerRole.ALL_ROUNDER, PlayerRole.BOWLING_ALL_ROUNDER])
            gaps.append(
                RoleGapRecommendation(
                    gap_title="All-Rounder Flexibility",
                    priority="MEDIUM",
                    reason=reason,
                    target_player_profile=target_profile,
                    candidate_players=candidates,
                )
            )

        # Gap 4: Pace/Spin Variety
        if dist.pace_bowlers_count == 0 or dist.spin_bowlers_count == 0:
            missing_type = "Pace" if dist.pace_bowlers_count == 0 else "Spin"
            target_roles = [PlayerRole.FAST_BOWLER, PlayerRole.MEDIUM_FAST_BOWLER] if dist.pace_bowlers_count == 0 else [PlayerRole.SPINNER]

            candidates = cls._find_candidates(db, squad_ids, roles=target_roles)
            gaps.append(
                RoleGapRecommendation(
                    gap_title=f"{missing_type} Bowling Variety Shortage",
                    priority="HIGH",
                    reason=f"Squad has zero {missing_type.lower()} bowlers available.",
                    target_player_profile=f"Specialist {missing_type} bowler for bowling variety across venues.",
                    candidate_players=candidates,
                )
            )

        return gaps

    @staticmethod
    def _resolve_latest_team_name(db: Session, player_id: int) -> Optional[str]:
        """Resolve a player's most recent recorded team from performances or auction transactions."""
        bat_row = db.execute(
            select(Team.name, Match.match_date)
            .join(BattingPerformance, BattingPerformance.team_id == Team.id)
            .join(Match, BattingPerformance.match_id == Match.id)
            .where(BattingPerformance.player_id == player_id)
            .order_by(desc(Match.match_date), desc(BattingPerformance.id))
            .limit(1)
        ).first()

        bowl_row = db.execute(
            select(Team.name, Match.match_date)
            .join(BowlingPerformance, BowlingPerformance.team_id == Team.id)
            .join(Match, BowlingPerformance.match_id == Match.id)
            .where(BowlingPerformance.player_id == player_id)
            .order_by(desc(Match.match_date), desc(BowlingPerformance.id))
            .limit(1)
        ).first()

        latest_perf: Optional[Tuple[str, object]] = None
        if bat_row and bowl_row:
            latest_perf = bat_row if bat_row[1] >= bowl_row[1] else bowl_row
        elif bat_row:
            latest_perf = bat_row
        elif bowl_row:
            latest_perf = bowl_row

        if latest_perf:
            return str(latest_perf[0])

        tx_team = db.scalar(
            select(Team.name)
            .join(AuctionTransaction, AuctionTransaction.team_id == Team.id)
            .where(
                AuctionTransaction.player_id == player_id,
                AuctionTransaction.team_id.is_not(None),
                AuctionTransaction.status.in_([AuctionStatus.SOLD, AuctionStatus.RETAINED]),
            )
            .order_by(desc(AuctionTransaction.created_at), desc(AuctionTransaction.id))
            .limit(1)
        )
        return str(tx_team) if tx_team else None

    @classmethod
    def _find_candidates(
        cls,
        db: Session,
        squad_ids: Set[int],
        roles: List[PlayerRole],
        limit: int = 3,
        include_wicketkeepers: bool = False,
    ) -> List[RecruitCandidate]:
        """Find active candidate players outside current squad using real analytics and team attribution."""
        role_filter = Player.role.in_(roles)
        if include_wicketkeepers:
            role_filter = or_(role_filter, Player.is_wicketkeeper.is_(True))

        stmt = select(Player).where(Player.is_active.is_(True), role_filter)
        if squad_ids:
            stmt = stmt.where(Player.id.not_in(squad_ids))

        candidates = list(db.scalars(stmt).all())
        if not candidates:
            return []

        analytics_svc = PlayerAnalyticsService(db)
        scored_results: List[RecruitCandidate] = []

        for p in candidates:
            overview = analytics_svc.compute_overview(p.id)
            intel = overview.intelligence_score
            sample_size = intel.sample_size if intel else 0
            real_score = round(intel.overall_score, 1) if (intel and sample_size > 0) else 0.0
            team_name = cls._resolve_latest_team_name(db, p.id)

            role_label = p.role.value.upper() if hasattr(p.role, "value") else str(p.role).upper()
            if sample_size > 0:
                fit_reason = (
                    f"Matches {role_label} requirement (Intelligence Score {real_score:.1f}/100 "
                    f"across {sample_size} innings)."
                )
            else:
                fit_reason = (
                    f"Matches {role_label} role profile; insufficient historical match statistics "
                    "(0 recorded innings)."
                )

            scored_results.append(
                RecruitCandidate(
                    player_id=p.id,
                    player_name=p.name,
                    role=p.role,
                    current_team_name=team_name,
                    intelligence_score=real_score,
                    fit_reason=fit_reason,
                )
            )

        scored_results.sort(key=lambda c: (c.intelligence_score, c.player_name), reverse=True)
        return scored_results[:limit]

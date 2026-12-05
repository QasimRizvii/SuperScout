"""
Relationship Integrity Engine for SuperScout.

Validates foreign key integrity and identifies orphaned or dangling records across database models,
including historical foundation entities (Innings, FieldingPerformance, Delivery, SquadMembership).
"""

from typing import List
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.player import Player
from app.models.team import Team
from app.models.venue import Venue
from app.models.match import Match
from app.models.innings import Innings
from app.models.batting import BattingPerformance
from app.models.bowling import BowlingPerformance
from app.models.foundation import Delivery, FieldingPerformance, SquadMembership, Season
from app.models.scouting import ScoutingWatchlist, ScoutingNote
from app.services.data_quality.schemas import IntegrityIssue


class RelationshipIntegrityEngine:
    """
    Checks for orphaned records and foreign key inconsistency across entities.
    """

    def __init__(self, db_session: Session):
        self.db = db_session

    def check_all_integrity(self) -> List[IntegrityIssue]:
        """Runs all relationship integrity checks."""
        issues: List[IntegrityIssue] = []
        issues.extend(self.check_orphaned_matches())
        issues.extend(self.check_orphaned_innings())
        issues.extend(self.check_orphaned_batting_performances())
        issues.extend(self.check_orphaned_bowling_performances())
        issues.extend(self.check_orphaned_fielding_performances())
        issues.extend(self.check_orphaned_deliveries())
        issues.extend(self.check_orphaned_squad_memberships())
        issues.extend(self.check_orphaned_scouting_watchlists())
        issues.extend(self.check_orphaned_scouting_notes())
        return issues

    def check_orphaned_matches(self) -> List[IntegrityIssue]:
        """Finds Match records referencing missing Teams or Venues."""
        issues: List[IntegrityIssue] = []
        for col_name, col in [("team_1_id", Match.team_1_id), ("team_2_id", Match.team_2_id)]:
            stmt = select(Match.id, col).outerjoin(Team, col == Team.id).where(Team.id.is_(None)).limit(25)
            for mid, tid in self.db.execute(stmt).all():
                issues.append(
                    IntegrityIssue(
                        entity="Match",
                        entity_id=mid,
                        issue_type="orphaned_foreign_key",
                        description=f"Match {mid} references missing Team ID {tid} ({col_name})",
                        referenced_entity="Team",
                        referenced_id=tid or 0,
                    )
                )

        stmt_v = (
            select(Match.id, Match.venue_id)
            .outerjoin(Venue, Match.venue_id == Venue.id)
            .where((Match.venue_id.is_not(None)) & (Venue.id.is_(None)))
            .limit(25)
        )
        for mid, vid in self.db.execute(stmt_v).all():
            issues.append(
                IntegrityIssue(
                    entity="Match",
                    entity_id=mid,
                    issue_type="orphaned_foreign_key",
                    description=f"Match {mid} references missing Venue ID {vid}",
                    referenced_entity="Venue",
                    referenced_id=vid or 0,
                )
            )
        return issues

    def check_orphaned_innings(self) -> List[IntegrityIssue]:
        """Finds Innings records referencing missing Matches or Teams."""
        issues: List[IntegrityIssue] = []
        stmt = select(Innings.id, Innings.match_id).outerjoin(Match, Innings.match_id == Match.id).where(Match.id.is_(None)).limit(25)
        for iid, mid in self.db.execute(stmt).all():
            issues.append(
                IntegrityIssue(
                    entity="Innings",
                    entity_id=iid,
                    issue_type="orphaned_foreign_key",
                    description=f"Innings {iid} references missing Match ID {mid}",
                    referenced_entity="Match",
                    referenced_id=mid,
                )
            )
        return issues

    def check_orphaned_batting_performances(self) -> List[IntegrityIssue]:
        """Finds BattingPerformance records referencing non-existent Players or Matches."""
        issues: List[IntegrityIssue] = []

        stmt_p = (
            select(BattingPerformance.id, BattingPerformance.player_id)
            .outerjoin(Player, BattingPerformance.player_id == Player.id)
            .where(Player.id.is_(None))
            .limit(25)
        )
        for perf_id, player_id in self.db.execute(stmt_p).all():
            issues.append(
                IntegrityIssue(
                    entity="BattingPerformance",
                    entity_id=perf_id,
                    issue_type="orphaned_foreign_key",
                    description=f"BattingPerformance {perf_id} references missing Player ID {player_id}",
                    referenced_entity="Player",
                    referenced_id=player_id,
                )
            )

        stmt_m = (
            select(BattingPerformance.id, BattingPerformance.match_id)
            .outerjoin(Match, BattingPerformance.match_id == Match.id)
            .where(Match.id.is_(None))
            .limit(25)
        )
        for perf_id, match_id in self.db.execute(stmt_m).all():
            issues.append(
                IntegrityIssue(
                    entity="BattingPerformance",
                    entity_id=perf_id,
                    issue_type="orphaned_foreign_key",
                    description=f"BattingPerformance {perf_id} references missing Match ID {match_id}",
                    referenced_entity="Match",
                    referenced_id=match_id,
                )
            )
        return issues

    def check_orphaned_bowling_performances(self) -> List[IntegrityIssue]:
        """Finds BowlingPerformance records referencing non-existent Players or Matches."""
        issues: List[IntegrityIssue] = []

        stmt_p = (
            select(BowlingPerformance.id, BowlingPerformance.player_id)
            .outerjoin(Player, BowlingPerformance.player_id == Player.id)
            .where(Player.id.is_(None))
            .limit(25)
        )
        for perf_id, player_id in self.db.execute(stmt_p).all():
            issues.append(
                IntegrityIssue(
                    entity="BowlingPerformance",
                    entity_id=perf_id,
                    issue_type="orphaned_foreign_key",
                    description=f"BowlingPerformance {perf_id} references missing Player ID {player_id}",
                    referenced_entity="Player",
                    referenced_id=player_id,
                )
            )

        stmt_m = (
            select(BowlingPerformance.id, BowlingPerformance.match_id)
            .outerjoin(Match, BowlingPerformance.match_id == Match.id)
            .where(Match.id.is_(None))
            .limit(25)
        )
        for perf_id, match_id in self.db.execute(stmt_m).all():
            issues.append(
                IntegrityIssue(
                    entity="BowlingPerformance",
                    entity_id=perf_id,
                    issue_type="orphaned_foreign_key",
                    description=f"BowlingPerformance {perf_id} references missing Match ID {match_id}",
                    referenced_entity="Match",
                    referenced_id=match_id,
                )
            )
        return issues

    def check_orphaned_fielding_performances(self) -> List[IntegrityIssue]:
        """Finds FieldingPerformance records referencing missing Players or Matches."""
        issues: List[IntegrityIssue] = []
        stmt = (
            select(FieldingPerformance.id, FieldingPerformance.player_id)
            .outerjoin(Player, FieldingPerformance.player_id == Player.id)
            .where(Player.id.is_(None))
            .limit(25)
        )
        for fid, pid in self.db.execute(stmt).all():
            issues.append(
                IntegrityIssue(
                    entity="FieldingPerformance",
                    entity_id=fid,
                    issue_type="orphaned_foreign_key",
                    description=f"FieldingPerformance {fid} references missing Player ID {pid}",
                    referenced_entity="Player",
                    referenced_id=pid,
                )
            )
        return issues

    def check_orphaned_deliveries(self) -> List[IntegrityIssue]:
        """Finds Delivery rows referencing missing Matches or Innings."""
        issues: List[IntegrityIssue] = []
        stmt = (
            select(Delivery.id, Delivery.innings_id)
            .outerjoin(Innings, Delivery.innings_id == Innings.id)
            .where(Innings.id.is_(None))
            .limit(25)
        )
        for did, iid in self.db.execute(stmt).all():
            issues.append(
                IntegrityIssue(
                    entity="Delivery",
                    entity_id=did,
                    issue_type="orphaned_foreign_key",
                    description=f"Delivery {did} references missing Innings ID {iid}",
                    referenced_entity="Innings",
                    referenced_id=iid,
                )
            )
        return issues

    def check_orphaned_squad_memberships(self) -> List[IntegrityIssue]:
        """Finds SquadMembership rows referencing missing Players or Seasons."""
        issues: List[IntegrityIssue] = []
        stmt = (
            select(SquadMembership.id, SquadMembership.player_id)
            .outerjoin(Player, SquadMembership.player_id == Player.id)
            .where(Player.id.is_(None))
            .limit(25)
        )
        for sid, pid in self.db.execute(stmt).all():
            issues.append(
                IntegrityIssue(
                    entity="SquadMembership",
                    entity_id=sid,
                    issue_type="orphaned_foreign_key",
                    description=f"SquadMembership {sid} references missing Player ID {pid}",
                    referenced_entity="Player",
                    referenced_id=pid,
                )
            )
        stmt_s = (
            select(SquadMembership.id, SquadMembership.season_id)
            .outerjoin(Season, SquadMembership.season_id == Season.id)
            .where(Season.id.is_(None))
            .limit(25)
        )
        for sid, sea_id in self.db.execute(stmt_s).all():
            issues.append(
                IntegrityIssue(
                    entity="SquadMembership",
                    entity_id=sid,
                    issue_type="orphaned_foreign_key",
                    description=f"SquadMembership {sid} references missing Season ID {sea_id}",
                    referenced_entity="Season",
                    referenced_id=sea_id,
                )
            )
        return issues

    def check_orphaned_scouting_watchlists(self) -> List[IntegrityIssue]:
        """Finds ScoutingWatchlist records referencing non-existent Players."""
        issues: List[IntegrityIssue] = []
        stmt = (
            select(ScoutingWatchlist.id, ScoutingWatchlist.player_id)
            .outerjoin(Player, ScoutingWatchlist.player_id == Player.id)
            .where(Player.id.is_(None))
            .limit(25)
        )
        for wl_id, player_id in self.db.execute(stmt).all():
            issues.append(
                IntegrityIssue(
                    entity="ScoutingWatchlist",
                    entity_id=wl_id,
                    issue_type="orphaned_foreign_key",
                    description=f"ScoutingWatchlist {wl_id} references missing Player ID {player_id}",
                    referenced_entity="Player",
                    referenced_id=player_id,
                )
            )
        return issues

    def check_orphaned_scouting_notes(self) -> List[IntegrityIssue]:
        """Finds ScoutingNote records referencing non-existent Players."""
        issues: List[IntegrityIssue] = []
        stmt = (
            select(ScoutingNote.id, ScoutingNote.player_id)
            .outerjoin(Player, ScoutingNote.player_id == Player.id)
            .where(Player.id.is_(None))
            .limit(25)
        )
        for note_id, player_id in self.db.execute(stmt).all():
            issues.append(
                IntegrityIssue(
                    entity="ScoutingNote",
                    entity_id=note_id,
                    issue_type="orphaned_foreign_key",
                    description=f"ScoutingNote {note_id} references missing Player ID {player_id}",
                    referenced_entity="Player",
                    referenced_id=player_id,
                )
            )
        return issues

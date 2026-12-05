"""
SuperScout Backend — Cricket Logical Consistency Engine

Validates domain business rules and cricket statistical logic across performances,
innings, deliveries, matches, venues, teams, and player identifiers without
silently modifying any questionable records.
"""
from datetime import date
from typing import Dict, List, Optional, Any
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models.batting import BattingPerformance
from app.models.bowling import BowlingPerformance
from app.models.foundation import Delivery, Franchise
from app.models.innings import Innings
from app.models.match import Match
from app.models.player import Player
from app.models.team import Team
from app.models.venue import Venue
from app.services.data_quality.schemas import (
    ConsistencyCheckRequest,
    ConsistencyCheckResponse,
    InconsistencyIssue,
    ConsistencyIssue,
)


def _has_invalid_over_notation(overs_val: Optional[float]) -> bool:
    """Return True if cricket overs notation decimal digit is outside 0..5 (e.g. 3.7)."""
    if overs_val is None:
        return False
    if overs_val < 0:
        return True
    frac_balls = round((overs_val - int(overs_val)) * 10)
    return frac_balls >= 6


class ConsistencyEngine:
    """Cricket-aware logical rule engine validating record integrity."""

    def __init__(self, db: Session):
        self.db = db

    def check_raw_performance(self, req: ConsistencyCheckRequest) -> ConsistencyCheckResponse:
        """Validate raw input parameters against cricket rules."""
        issues: List[InconsistencyIssue] = []

        if req.runs is not None and req.runs < 0:
            issues.append(
                InconsistencyIssue(
                    entity_type="BattingPerformance",
                    issue_code="NEGATIVE_RUNS",
                    message=f"Batting runs cannot be negative ({req.runs}).",
                    severity="critical",
                    field_name="runs",
                    invalid_value=req.runs,
                )
            )

        if req.balls is not None and req.balls < 0:
            issues.append(
                InconsistencyIssue(
                    entity_type="Performance",
                    issue_code="NEGATIVE_BALLS",
                    message=f"Balls count cannot be negative ({req.balls}).",
                    severity="critical",
                    field_name="balls",
                    invalid_value=req.balls,
                )
            )

        if req.overs is not None and _has_invalid_over_notation(req.overs):
            issues.append(
                InconsistencyIssue(
                    entity_type="BowlingPerformance",
                    issue_code="INVALID_OVERS_NOTATION",
                    message=f"Overs notation ({req.overs}) has invalid ball fraction >= .6.",
                    severity="critical",
                    field_name="overs",
                    invalid_value=req.overs,
                )
            )

        if req.wickets is not None:
            if req.wickets < 0:
                issues.append(
                    InconsistencyIssue(
                        entity_type="BowlingPerformance",
                        issue_code="NEGATIVE_WICKETS",
                        message=f"Wickets cannot be negative ({req.wickets}).",
                        severity="critical",
                        field_name="wickets",
                        invalid_value=req.wickets,
                    )
                )
            elif req.wickets > 10:
                issues.append(
                    InconsistencyIssue(
                        entity_type="BowlingPerformance",
                        issue_code="EXCESS_WICKETS",
                        message=f"Individual wickets ({req.wickets}) exceeds maximum legal innings limit of 10.",
                        severity="critical",
                        field_name="wickets",
                        invalid_value=req.wickets,
                    )
                )

        if req.runs is not None and req.fours is not None and req.sixes is not None:
            boundary_runs = (req.fours * 4) + (req.sixes * 6)
            if boundary_runs > req.runs:
                issues.append(
                    InconsistencyIssue(
                        entity_type="BattingPerformance",
                        issue_code="BOUNDARY_RUNS_EXCEED_TOTAL",
                        message=(
                            f"Boundary runs ({req.fours} fours + {req.sixes} sixes = {boundary_runs}) "
                            f"exceed total runs ({req.runs})."
                        ),
                        severity="critical",
                        field_name="boundary_runs",
                        invalid_value={"fours": req.fours, "sixes": req.sixes, "runs": req.runs},
                    )
                )

        if req.toss_winner_team_id is not None and req.team1_id is not None and req.team2_id is not None:
            if req.toss_winner_team_id not in (req.team1_id, req.team2_id):
                issues.append(
                    InconsistencyIssue(
                        entity_type="Match",
                        issue_code="TOSS_WINNER_MISMATCH",
                        message=(
                            f"Toss winner team ID ({req.toss_winner_team_id}) is not one of the "
                            f"competing match teams ({req.team1_id}, {req.team2_id})."
                        ),
                        severity="critical",
                        field_name="toss_winner_team_id",
                        invalid_value=req.toss_winner_team_id,
                    )
                )

        return ConsistencyCheckResponse(
            is_valid=(len(issues) == 0),
            issues_found_count=len(issues),
            issues=issues,
        )

    def scan_all_database_records(self) -> List[InconsistencyIssue]:
        """Scan entire database for logical, match-rule, overs, score, identifier, and team inconsistencies."""
        issues: List[InconsistencyIssue] = []

        # 1. Batting Performance Rules (SQL-filtered for speed across 19k+ rows)
        bad_bats = self.db.scalars(
            select(BattingPerformance).where(
                (BattingPerformance.runs < 0)
                | (BattingPerformance.balls_faced < 0)
                | (
                    (BattingPerformance.fours.is_not(None))
                    & (BattingPerformance.sixes.is_not(None))
                    & (((BattingPerformance.fours * 4) + (BattingPerformance.sixes * 6)) > BattingPerformance.runs)
                )
            )
        ).all()
        for b in bad_bats:
            if b.runs < 0:
                issues.append(
                    InconsistencyIssue(
                        entity_type="BattingPerformance",
                        entity_id=b.id,
                        issue_code="NEGATIVE_RUNS",
                        message=f"Batting performance ID {b.id} has negative runs ({b.runs}).",
                        severity="critical",
                        field_name="runs",
                        invalid_value=b.runs,
                    )
                )
            if b.balls_faced < 0:
                issues.append(
                    InconsistencyIssue(
                        entity_type="BattingPerformance",
                        entity_id=b.id,
                        issue_code="NEGATIVE_BALLS",
                        message=f"Batting performance ID {b.id} has negative balls faced ({b.balls_faced}).",
                        severity="critical",
                        field_name="balls_faced",
                        invalid_value=b.balls_faced,
                    )
                )
            if b.fours is not None and b.sixes is not None:
                b_runs = (b.fours * 4) + (b.sixes * 6)
                if b_runs > b.runs:
                    issues.append(
                        InconsistencyIssue(
                            entity_type="BattingPerformance",
                            entity_id=b.id,
                            issue_code="BOUNDARY_RUNS_EXCEED_TOTAL",
                            message=f"Batting performance ID {b.id} boundary runs ({b_runs}) exceed total runs ({b.runs}).",
                            severity="critical",
                            field_name="fours/sixes",
                            invalid_value={"fours": b.fours, "sixes": b.sixes, "runs": b.runs},
                        )
                    )

        # 2. Bowling Performance Rules & Overs Notation
        bowl_perfs = list(
            self.db.execute(
                select(
                    BowlingPerformance.id,
                    BowlingPerformance.runs_conceded,
                    BowlingPerformance.wickets,
                    BowlingPerformance.overs,
                    BowlingPerformance.balls_bowled,
                )
            ).all()
        )
        for bw_id, runs_conc, wickets, overs, balls_bowled in bowl_perfs:
            if runs_conc < 0:
                issues.append(
                    InconsistencyIssue(
                        entity_type="BowlingPerformance",
                        entity_id=bw_id,
                        issue_code="NEGATIVE_RUNS_CONCEDED",
                        message=f"Bowling performance ID {bw_id} has negative runs conceded ({runs_conc}).",
                        severity="critical",
                        field_name="runs_conceded",
                        invalid_value=runs_conc,
                    )
                )
            if wickets < 0:
                issues.append(
                    InconsistencyIssue(
                        entity_type="BowlingPerformance",
                        entity_id=bw_id,
                        issue_code="NEGATIVE_WICKETS",
                        message=f"Bowling performance ID {bw_id} has negative wickets ({wickets}).",
                        severity="critical",
                        field_name="wickets",
                        invalid_value=wickets,
                    )
                )
            elif wickets > 10:
                issues.append(
                    InconsistencyIssue(
                        entity_type="BowlingPerformance",
                        entity_id=bw_id,
                        issue_code="EXCESS_WICKETS",
                        message=f"Bowling performance ID {bw_id} has {wickets} wickets (exceeds max 10).",
                        severity="critical",
                        field_name="wickets",
                        invalid_value=wickets,
                    )
                )
            if _has_invalid_over_notation(overs):
                issues.append(
                    InconsistencyIssue(
                        entity_type="BowlingPerformance",
                        entity_id=bw_id,
                        issue_code="INVALID_OVERS_NOTATION",
                        message=f"Bowling performance ID {bw_id} has invalid overs notation ({overs}).",
                        severity="critical",
                        field_name="overs",
                        invalid_value=overs,
                    )
                )
            if balls_bowled is not None and balls_bowled < 0:
                issues.append(
                    InconsistencyIssue(
                        entity_type="BowlingPerformance",
                        entity_id=bw_id,
                        issue_code="NEGATIVE_BALLS_BOWLED",
                        message=f"Bowling performance ID {bw_id} has negative balls_bowled ({balls_bowled}).",
                        severity="critical",
                        field_name="balls_bowled",
                        invalid_value=balls_bowled,
                    )
                )

        # 3. Matches: dates, team relationships, toss/winner validation
        matches = list(self.db.scalars(select(Match)).all())
        match_map: Dict[int, Match] = {m.id: m for m in matches}
        ipl_earliest = date(2008, 1, 1)
        latest_sane = date(2028, 12, 31)
        for m in matches:
            t1 = m.team_1_id
            t2 = m.team_2_id
            if m.match_date is None:
                issues.append(
                    InconsistencyIssue(
                        entity_type="Match",
                        entity_id=m.id,
                        issue_code="MISSING_MATCH_DATE",
                        message=f"Match ID {m.id} has no match_date.",
                        severity="critical",
                        field_name="match_date",
                    )
                )
            elif m.match_date < ipl_earliest or m.match_date > latest_sane:
                issues.append(
                    InconsistencyIssue(
                        entity_type="Match",
                        entity_id=m.id,
                        issue_code="INVALID_MATCH_DATE_RANGE",
                        message=f"Match ID {m.id} has out-of-range match_date ({m.match_date}).",
                        severity="warning",
                        field_name="match_date",
                        invalid_value=str(m.match_date),
                    )
                )

            if t1 and t2 and t1 == t2:
                issues.append(
                    InconsistencyIssue(
                        entity_type="Match",
                        entity_id=m.id,
                        issue_code="SAME_TEAM_MATCH",
                        message=f"Match ID {m.id} has identical team_1_id and team_2_id ({t1}).",
                        severity="critical",
                        field_name="team_1_id/team_2_id",
                        invalid_value=t1,
                    )
                )
            if m.winner_team_id and t1 and t2 and m.winner_team_id not in (t1, t2):
                issues.append(
                    InconsistencyIssue(
                        entity_type="Match",
                        entity_id=m.id,
                        issue_code="WINNER_TEAM_MISMATCH",
                        message=f"Match ID {m.id} winner_team_id ({m.winner_team_id}) is not competing ({t1}, {t2}).",
                        severity="critical",
                        field_name="winner_team_id",
                        invalid_value=m.winner_team_id,
                    )
                )
            if m.toss_winner_id and t1 and t2 and m.toss_winner_id not in (t1, t2):
                issues.append(
                    InconsistencyIssue(
                        entity_type="Match",
                        entity_id=m.id,
                        issue_code="TOSS_WINNER_MISMATCH",
                        message=f"Match ID {m.id} toss_winner_id ({m.toss_winner_id}) is not competing ({t1}, {t2}).",
                        severity="critical",
                        field_name="toss_winner_id",
                        invalid_value=m.toss_winner_id,
                    )
                )

        # 4. Innings: scores, wickets, overs, legal balls, team membership, score reconciliation
        innings_rows = list(self.db.scalars(select(Innings)).all())
        bat_sums_by_innings: Dict[tuple, int] = {}
        for mid, iid, sum_runs in self.db.execute(
            select(
                BattingPerformance.match_id,
                BattingPerformance.innings_id,
                func.coalesce(func.sum(BattingPerformance.runs), 0),
            ).group_by(BattingPerformance.match_id, BattingPerformance.innings_id)
        ).all():
            bat_sums_by_innings[(mid, iid)] = int(sum_runs or 0)

        for inn in innings_rows:
            if inn.total_runs < 0 or inn.wickets < 0 or inn.wickets > 10:
                issues.append(
                    InconsistencyIssue(
                        entity_type="Innings",
                        entity_id=inn.id,
                        issue_code="INVALID_INNINGS_SCORE_OR_WICKETS",
                        message=(
                            f"Innings ID {inn.id} has invalid score/wickets "
                            f"(runs={inn.total_runs}, wickets={inn.wickets})."
                        ),
                        severity="critical",
                        field_name="total_runs/wickets",
                        invalid_value={"runs": inn.total_runs, "wickets": inn.wickets},
                    )
                )
            if _has_invalid_over_notation(inn.overs):
                issues.append(
                    InconsistencyIssue(
                        entity_type="Innings",
                        entity_id=inn.id,
                        issue_code="INVALID_INNINGS_OVERS",
                        message=f"Innings ID {inn.id} has invalid overs notation ({inn.overs}).",
                        severity="critical",
                        field_name="overs",
                        invalid_value=inn.overs,
                    )
                )
            m = match_map.get(inn.match_id)
            if m:
                if inn.batting_team_id not in (m.team_1_id, m.team_2_id):
                    issues.append(
                        InconsistencyIssue(
                            entity_type="Innings",
                            entity_id=inn.id,
                            issue_code="INNINGS_TEAM_MISMATCH",
                            message=f"Innings ID {inn.id} batting_team_id ({inn.batting_team_id}) does not match Match {m.id}.",
                            severity="critical",
                            field_name="batting_team_id",
                            invalid_value=inn.batting_team_id,
                        )
                    )
                if not inn.is_super_over and inn.overs is not None and not _has_invalid_over_notation(inn.overs):
                    legal_balls_est = (int(inn.overs) * (m.balls_per_over or 6)) + round((inn.overs - int(inn.overs)) * 10)
                    max_legal = (m.overs_limit or 20) * (m.balls_per_over or 6)
                    if legal_balls_est > max_legal:
                        issues.append(
                            InconsistencyIssue(
                                entity_type="Innings",
                                entity_id=inn.id,
                                issue_code="EXCESS_INNINGS_OVERS",
                                message=f"Innings ID {inn.id} overs ({inn.overs}) exceeds match limit ({m.overs_limit or 20}).",
                                severity="warning",
                                field_name="overs",
                                invalid_value=inn.overs,
                            )
                        )
            # Check batter + extras reconciliation (when batting records exist)
            if (inn.match_id, inn.id) in bat_sums_by_innings and inn.total_runs > 0:
                bat_sum = bat_sums_by_innings[(inn.match_id, inn.id)]
                reconciled = bat_sum + (inn.extras or 0)
                if reconciled != inn.total_runs:
                    issues.append(
                        InconsistencyIssue(
                            entity_type="Innings",
                            entity_id=inn.id,
                            issue_code="INNINGS_SCORE_MISMATCH",
                            message=(
                                f"Innings ID {inn.id} total_runs ({inn.total_runs}) differs from "
                                f"batter_runs ({bat_sum}) + extras ({inn.extras or 0}) = {reconciled}."
                            ),
                            severity="warning",
                            field_name="total_runs",
                            invalid_value={"total_runs": inn.total_runs, "reconciled": reconciled},
                        )
                    )

        # 5. Ball-by-ball Delivery Arithmetic (aggregate SQL check for speed)
        bad_deliveries = self.db.execute(
            select(Delivery.id, Delivery.match_id, Delivery.runs_total, Delivery.runs_batter, Delivery.runs_extras)
            .where(
                (Delivery.runs_total < 0)
                | (Delivery.runs_batter < 0)
                | (Delivery.runs_extras < 0)
                | (Delivery.runs_total != (Delivery.runs_batter + Delivery.runs_extras))
            )
            .limit(25)
        ).all()
        for did, dmid, rtot, rbat, rext in bad_deliveries:
            issues.append(
                InconsistencyIssue(
                    entity_type="Delivery",
                    entity_id=did,
                    issue_code="DELIVERY_RUNS_MISMATCH",
                    message=f"Delivery ID {did} (match {dmid}) runs_total ({rtot}) != batter ({rbat}) + extras ({rext}).",
                    severity="critical",
                    field_name="runs_total",
                    invalid_value={"total": rtot, "batter": rbat, "extras": rext},
                )
            )

        # 6. Player Identifiers & Team / Franchise Linkage
        dup_csids = self.db.execute(
            select(Player.cricsheet_id, func.count(Player.id))
            .where(Player.cricsheet_id.is_not(None))
            .group_by(Player.cricsheet_id)
            .having(func.count(Player.id) > 1)
        ).all()
        for csid, cnt in dup_csids:
            issues.append(
                InconsistencyIssue(
                    entity_type="Player",
                    entity_id=None,
                    issue_code="DUPLICATE_CRICSHEET_ID",
                    message=f"Cricsheet player identifier '{csid}' is assigned to {cnt} player records.",
                    severity="critical",
                    field_name="cricsheet_id",
                    invalid_value=csid,
                )
            )

        unlinked_teams = self.db.scalars(
            select(Team).where((Team.team_type == "franchise") & (Team.franchise_id.is_(None)))
        ).all()
        for t in unlinked_teams:
            issues.append(
                InconsistencyIssue(
                    entity_type="Team",
                    entity_id=t.id,
                    issue_code="UNLINKED_FRANCHISE_TEAM",
                    message=f"Franchise team '{t.name}' (ID {t.id}) has no linked canonical franchise_id.",
                    severity="warning",
                    field_name="franchise_id",
                    invalid_value=t.name,
                )
            )

        # 7. Venue missing city warnings (explicitly flagged without mutating raw names)
        venues_missing_city = self.db.scalars(select(Venue).where(Venue.city.is_(None))).all()
        for v in venues_missing_city:
            issues.append(
                InconsistencyIssue(
                    entity_type="Venue",
                    entity_id=v.id,
                    issue_code="MISSING_VENUE_CITY",
                    message=f"Venue '{v.name}' (ID {v.id}) has NULL city metadata.",
                    severity="warning",
                    field_name="city",
                    invalid_value=v.name,
                )
            )

        return issues


class ConsistencyChecker(ConsistencyEngine):
    """Bridge wrapper class providing standardized method signatures."""

    def check_all_consistency(self) -> List[ConsistencyIssue]:
        raw_issues = self.scan_all_database_records()
        return [
            ConsistencyIssue(
                entity=i.entity_type,
                entity_id=i.entity_id or 0,
                rule_broken=i.issue_code,
                description=i.message,
                severity="HIGH" if i.severity == "critical" else "MEDIUM",
            )
            for i in raw_issues
        ]

    def check_player_performance_consistency(self, player_id: int) -> List[ConsistencyIssue]:
        bat_ids = set(
            self.db.scalars(
                select(BattingPerformance.id).where(BattingPerformance.player_id == player_id)
            ).all()
        )
        bowl_ids = set(
            self.db.scalars(
                select(BowlingPerformance.id).where(BowlingPerformance.player_id == player_id)
            ).all()
        )
        all_issues = self.check_all_consistency()
        matched: List[ConsistencyIssue] = []
        for i in all_issues:
            if i.entity == "Player" and i.entity_id == player_id:
                matched.append(i)
            elif i.entity == "BattingPerformance" and i.entity_id in bat_ids:
                matched.append(i)
            elif i.entity == "BowlingPerformance" and i.entity_id in bowl_ids:
                matched.append(i)
        return matched

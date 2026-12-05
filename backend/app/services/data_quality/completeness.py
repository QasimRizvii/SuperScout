"""
SuperScout Backend — Data Completeness Evaluator

Evaluates SQL-aggregated field-level completeness and missing data ratios across all core
and Phase 1 historical domain entities without mutating source values.
"""
from typing import Dict, List, Optional
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models.player import Player
from app.models.venue import Venue
from app.models.match import Match
from app.models.innings import Innings
from app.models.batting import BattingPerformance
from app.models.bowling import BowlingPerformance
from app.services.data_quality.schemas import (
    CompletenessReportResponse,
    EntityCompletenessSummary,
    FieldCompletenessItem,
    CompletenessReport,
)


class CompletenessChecker:
    """Evaluates field completeness percentages and missing field alerts across entities."""

    def __init__(self, db: Session):
        self.db = db

    def check_player_completeness(self, player_id: Optional[int] = None) -> CompletenessReport:
        if player_id:
            player = self.db.execute(select(Player).where(Player.id == player_id)).scalar_one_or_none()
            if not player:
                return CompletenessReport(
                    entity_name="Player",
                    total_records=0,
                    complete_records=0,
                    completeness_percentage=0.0,
                    missing_fields=["Player record not found"],
                )

            missing = []
            field_checks = [
                ("name", player.name),
                ("nationality", player.nationality),
                ("role", player.role),
                ("batting_style", player.batting_style),
                ("bowling_style", player.bowling_style),
                ("date_of_birth", player.date_of_birth),
            ]
            present_count = 0
            for name, val in field_checks:
                if val is not None and str(val).strip() != "":
                    present_count += 1
                else:
                    missing.append(name)

            pct = (present_count / len(field_checks)) * 100.0
            return CompletenessReport(
                entity_name="Player",
                total_records=1,
                complete_records=1 if len(missing) == 0 else 0,
                completeness_percentage=round(pct, 2),
                missing_fields=missing,
            )

        total = self.db.scalar(select(func.count(Player.id))) or 0
        if total == 0:
            return CompletenessReport(
                entity_name="Player",
                total_records=0,
                complete_records=0,
                completeness_percentage=100.0,
                missing_fields=[],
            )

        complete_count = (
            self.db.scalar(
                select(func.count(Player.id)).where(
                    Player.name.is_not(None),
                    Player.nationality.is_not(None),
                    Player.role.is_not(None),
                    Player.batting_style.is_not(None),
                    Player.bowling_style.is_not(None),
                    Player.date_of_birth.is_not(None),
                )
            )
            or 0
        )

        # Report which bio/identifier fields have missing entries across the directory
        missing_fields: List[str] = []
        checks = [
            ("cricsheet_id", Player.cricsheet_id),
            ("nationality", Player.nationality),
            ("batting_style", Player.batting_style),
            ("bowling_style", Player.bowling_style),
            ("date_of_birth", Player.date_of_birth),
        ]
        for fname, col in checks:
            if (self.db.scalar(select(func.count(Player.id)).where(col.is_(None))) or 0) > 0:
                missing_fields.append(fname)

        pct = (complete_count / total) * 100.0
        return CompletenessReport(
            entity_name="Player",
            total_records=total,
            complete_records=complete_count,
            completeness_percentage=round(pct, 2),
            missing_fields=missing_fields,
        )

    def check_match_completeness(self) -> CompletenessReport:
        total = self.db.scalar(select(func.count(Match.id))) or 0
        if total == 0:
            return CompletenessReport(
                entity_name="Match",
                total_records=0,
                complete_records=0,
                completeness_percentage=100.0,
                missing_fields=[],
            )

        complete_count = (
            self.db.scalar(
                select(func.count(Match.id)).where(
                    Match.match_date.is_not(None),
                    Match.venue_id.is_not(None),
                    Match.match_type.is_not(None),
                    Match.season.is_not(None),
                    Match.team_1_id.is_not(None),
                    Match.team_2_id.is_not(None),
                )
            )
            or 0
        )
        missing_fields = []
        for fname, col in [
            ("match_date", Match.match_date),
            ("venue_id", Match.venue_id),
            ("season", Match.season),
            ("winner_team_id", Match.winner_team_id),
            ("toss_winner_id", Match.toss_winner_id),
        ]:
            if (self.db.scalar(select(func.count(Match.id)).where(col.is_(None))) or 0) > 0:
                missing_fields.append(fname)

        pct = (complete_count / total) * 100.0
        return CompletenessReport(
            entity_name="Match",
            total_records=total,
            complete_records=complete_count,
            completeness_percentage=round(pct, 2),
            missing_fields=missing_fields,
        )

    def check_performance_completeness(self) -> CompletenessReport:
        total = self.db.scalar(select(func.count(BattingPerformance.id))) or 0
        if total == 0:
            return CompletenessReport(
                entity_name="BattingPerformance",
                total_records=0,
                complete_records=0,
                completeness_percentage=100.0,
                missing_fields=[],
            )

        complete_count = (
            self.db.scalar(
                select(func.count(BattingPerformance.id)).where(
                    BattingPerformance.player_id.is_not(None),
                    BattingPerformance.match_id.is_not(None),
                    BattingPerformance.runs.is_not(None),
                    BattingPerformance.balls_faced.is_not(None),
                )
            )
            or 0
        )
        pct = (complete_count / total) * 100.0
        return CompletenessReport(
            entity_name="BattingPerformance",
            total_records=total,
            complete_records=complete_count,
            completeness_percentage=round(pct, 2),
            missing_fields=[],
        )

    def check_venue_completeness(self) -> CompletenessReport:
        total = self.db.scalar(select(func.count(Venue.id))) or 0
        if total == 0:
            return CompletenessReport(
                entity_name="Venue",
                total_records=0,
                complete_records=0,
                completeness_percentage=100.0,
                missing_fields=[],
            )
        complete_count = (
            self.db.scalar(
                select(func.count(Venue.id)).where(
                    Venue.name.is_not(None),
                    Venue.city.is_not(None),
                    Venue.country.is_not(None),
                )
            )
            or 0
        )
        missing_fields = []
        for fname, col in [("city", Venue.city), ("country", Venue.country)]:
            if (self.db.scalar(select(func.count(Venue.id)).where(col.is_(None))) or 0) > 0:
                missing_fields.append(fname)

        return CompletenessReport(
            entity_name="Venue",
            total_records=total,
            complete_records=complete_count,
            completeness_percentage=round((complete_count / total) * 100.0, 2),
            missing_fields=missing_fields,
        )

    def check_innings_completeness(self) -> CompletenessReport:
        total = self.db.scalar(select(func.count(Innings.id))) or 0
        if total == 0:
            return CompletenessReport(
                entity_name="Innings",
                total_records=0,
                complete_records=0,
                completeness_percentage=100.0,
                missing_fields=[],
            )
        complete_count = (
            self.db.scalar(
                select(func.count(Innings.id)).where(
                    Innings.match_id.is_not(None),
                    Innings.batting_team_id.is_not(None),
                    Innings.bowling_team_id.is_not(None),
                    Innings.total_runs.is_not(None),
                )
            )
            or 0
        )
        return CompletenessReport(
            entity_name="Innings",
            total_records=total,
            complete_records=complete_count,
            completeness_percentage=round((complete_count / total) * 100.0, 2),
            missing_fields=[],
        )


class CompletenessEvaluator(CompletenessChecker):
    """Alias evaluating structured field-by-field entity summaries."""

    def evaluate_all(self) -> CompletenessReportResponse:
        reports = [
            self.check_player_completeness(),
            self.check_match_completeness(),
            self.check_performance_completeness(),
            self.check_venue_completeness(),
            self.check_innings_completeness(),
        ]
        entities: Dict[str, EntityCompletenessSummary] = {}
        for r in reports:
            severity = "LOW"
            if r.completeness_percentage < 50:
                severity = "MEDIUM" if r.entity_name == "Player" else "HIGH"
            elif r.completeness_percentage < 90:
                severity = "MEDIUM"
            entities[r.entity_name] = EntityCompletenessSummary(
                entity_type=r.entity_name,
                total_records=r.total_records,
                overall_completeness_pct=r.completeness_percentage,
                field_breakdown=[
                    FieldCompletenessItem(
                        field_name=f,
                        missing_count=max(0, r.total_records - r.complete_records),
                        present_count=r.complete_records,
                        field_completeness_pct=r.completeness_percentage,
                    )
                    for f in r.missing_fields
                ],
                affected_records_count=max(0, r.total_records - r.complete_records),
                severity=severity,
            )
        avg = sum(r.completeness_percentage for r in reports) / max(1, len(reports))
        return CompletenessReportResponse(
            overall_completeness_score=round(avg, 2),
            entities=entities,
        )

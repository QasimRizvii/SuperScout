"""
SuperScout Backend — Phase 1 Data Centre Service

Aggregates dataset overview KPIs, authorized source registry, season coverage,
import audit history, validation/warning summaries, and admin-gated Cricsheet runs.
"""
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from sqlalchemy import select, func, desc
from sqlalchemy.orm import Session

from app.models.batting import BattingPerformance
from app.models.bowling import BowlingPerformance
from app.models.foundation import (
    Competition,
    DataImportRun,
    DataSource,
    Delivery,
    FieldingPerformance,
    Franchise,
    PlayerRoleHistory,
    Season,
    SquadMembership,
)
from app.models.innings import Innings
from app.models.match import Match
from app.models.matchup import PlayerMatchup
from app.models.player import Player
from app.models.team import Team
from app.models.venue import Venue
from app.schemas.data_centre import (
    DataCentreOverviewResponse,
    DataImportRunItem,
    DataSourceItem,
    EntityCountSummary,
    RuleIssueBreakdownItem,
    SeasonCoverageItem,
    ValidationCompletenessItem,
    ValidationSummaryResponse,
)
from app.services.data_quality.quality_engine import DataQualityEngine
from app.services.ingestion.cricsheet_ingestor import CricsheetIPLIngestor


def _default_cricsheet_paths() -> Tuple[Path, Path]:
    base = Path(__file__).resolve().parents[3] / "data" / "raw" / "cricsheet"
    return base / "ipl_json.zip", base / "people.csv"


class DataCentreService:
    @staticmethod
    def get_overview(db: Session) -> DataCentreOverviewResponse:
        counts = EntityCountSummary(
            competitions=int(db.scalar(select(func.count(Competition.id))) or 0),
            seasons=int(db.scalar(select(func.count(Season.id))) or 0),
            franchises=int(db.scalar(select(func.count(Franchise.id))) or 0),
            teams=int(db.scalar(select(func.count(Team.id))) or 0),
            venues=int(db.scalar(select(func.count(Venue.id))) or 0),
            players=int(db.scalar(select(func.count(Player.id))) or 0),
            players_with_cricsheet_id=int(
                db.scalar(select(func.count(Player.id)).where(Player.cricsheet_id.is_not(None))) or 0
            ),
            matches=int(db.scalar(select(func.count(Match.id))) or 0),
            innings=int(db.scalar(select(func.count(Innings.id))) or 0),
            deliveries=int(db.scalar(select(func.count(Delivery.id))) or 0),
            batting_performances=int(db.scalar(select(func.count(BattingPerformance.id))) or 0),
            bowling_performances=int(db.scalar(select(func.count(BowlingPerformance.id))) or 0),
            fielding_performances=int(db.scalar(select(func.count(FieldingPerformance.id))) or 0),
            squad_memberships=int(db.scalar(select(func.count(SquadMembership.id))) or 0),
            player_role_history=int(db.scalar(select(func.count(PlayerRoleHistory.id))) or 0),
            player_matchups=int(db.scalar(select(func.count(PlayerMatchup.id))) or 0),
        )
        earliest, latest = db.execute(
            select(func.min(Match.match_date), func.max(Match.match_date))
        ).one()

        sources_count = int(db.scalar(select(func.count(DataSource.id))) or 0)
        last_run = db.scalar(
            select(DataImportRun).order_by(desc(DataImportRun.started_at), desc(DataImportRun.id)).limit(1)
        )

        quality_report = DataQualityEngine(db).generate_full_report()
        summary = quality_report.summary or {}

        return DataCentreOverviewResponse(
            dataset_scope="Historical IPL & T20 Cricket Foundation (No Live Feeds)",
            counts=counts,
            earliest_match_date=earliest,
            latest_match_date=latest,
            health_score=quality_report.overall_score,
            health_grade=str(summary.get("health_grade", "N/A")),
            core_completeness_pct=float(summary.get("core_structural_completeness_percentage", 0.0)),
            consistency_issues_count=len(quality_report.consistency_issues),
            duplicate_players_count=len(quality_report.duplicate_candidates),
            duplicate_matches_count=int(summary.get("duplicate_match_candidates", 0)),
            integrity_issues_count=len(quality_report.integrity_issues),
            anomalies_count=len(quality_report.anomalies),
            sources_count=sources_count,
            last_import_run=DataImportRunItem.model_validate(last_run) if last_run else None,
        )

    @staticmethod
    def list_sources(db: Session) -> List[DataSourceItem]:
        rows = list(db.scalars(select(DataSource).order_by(DataSource.id.asc())).all())
        return [DataSourceItem.model_validate(r) for r in rows]

    @staticmethod
    def list_imports(
        db: Session, page: int = 1, page_size: int = 20, status_filter: Optional[str] = None
    ) -> Tuple[List[DataImportRunItem], int]:
        stmt = select(DataImportRun)
        if status_filter:
            stmt = stmt.where(DataImportRun.status == status_filter)
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = list(
            db.scalars(
                stmt.order_by(desc(DataImportRun.started_at), desc(DataImportRun.id))
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return [DataImportRunItem.model_validate(r) for r in rows], int(total)

    @staticmethod
    def get_season_coverage(db: Session) -> List[SeasonCoverageItem]:
        seasons = list(db.scalars(select(Season).order_by(desc(Season.name))).all())
        comp_names = dict(db.execute(select(Competition.id, Competition.short_name)).all())

        m_counts = dict(
            db.execute(
                select(Match.season_id, func.count(Match.id))
                .where(Match.season_id.is_not(None))
                .group_by(Match.season_id)
            ).all()
        )
        inn_counts = dict(
            db.execute(
                select(Match.season_id, func.count(Innings.id))
                .join(Innings, Innings.match_id == Match.id)
                .where(Match.season_id.is_not(None))
                .group_by(Match.season_id)
            ).all()
        )
        deliv_counts = dict(
            db.execute(
                select(Match.season_id, func.count(Delivery.id))
                .join(Delivery, Delivery.match_id == Match.id)
                .where(Match.season_id.is_not(None))
                .group_by(Match.season_id)
            ).all()
        )
        bat_counts = dict(
            db.execute(
                select(Match.season_id, func.count(BattingPerformance.id))
                .join(BattingPerformance, BattingPerformance.match_id == Match.id)
                .where(Match.season_id.is_not(None))
                .group_by(Match.season_id)
            ).all()
        )
        bowl_counts = dict(
            db.execute(
                select(Match.season_id, func.count(BowlingPerformance.id))
                .join(BowlingPerformance, BowlingPerformance.match_id == Match.id)
                .where(Match.season_id.is_not(None))
                .group_by(Match.season_id)
            ).all()
        )

        # Active teams per season
        team_sets: Dict[int, set] = defaultdict(set)
        for sid, t1, t2 in db.execute(
            select(Match.season_id, Match.team_1_id, Match.team_2_id).where(Match.season_id.is_not(None))
        ).all():
            team_sets[sid].add(t1)
            team_sets[sid].add(t2)

        return [
            SeasonCoverageItem(
                season=s.name,
                competition=comp_names.get(s.competition_id) or "IPL",
                start_date=s.start_date,
                end_date=s.end_date,
                matches=int(m_counts.get(s.id, s.match_count or 0)),
                innings=int(inn_counts.get(s.id, 0)),
                deliveries=int(deliv_counts.get(s.id, 0)),
                teams_active=len(team_sets.get(s.id, set())),
                batting_performances=int(bat_counts.get(s.id, 0)),
                bowling_performances=int(bowl_counts.get(s.id, 0)),
            )
            for s in seasons
        ]

    @staticmethod
    def get_validation_summary(db: Session) -> ValidationSummaryResponse:
        report = DataQualityEngine(db).generate_full_report()
        summary = report.summary or {}

        grouped: Dict[Tuple[str, str, str], List[str]] = defaultdict(list)
        for iss in report.consistency_issues:
            grouped[(iss.rule_broken, iss.entity, iss.severity)].append(iss.description)

        rule_items = [
            RuleIssueBreakdownItem(
                rule_code=code,
                entity=ent,
                severity=sev,
                count=len(descs),
                sample_description=descs[0],
            )
            for (code, ent, sev), descs in sorted(grouped.items(), key=lambda kv: -len(kv[1]))
        ]

        return ValidationSummaryResponse(
            health_score=report.overall_score,
            health_grade=str(summary.get("health_grade", "N/A")),
            summary=summary,
            completeness=[
                ValidationCompletenessItem(
                    entity_name=c.entity_name,
                    total_records=c.total_records,
                    complete_records=c.complete_records,
                    completeness_percentage=c.completeness_percentage,
                    missing_fields=c.missing_fields,
                )
                for c in report.completeness
            ],
            rule_breakdown=rule_items,
            duplicate_players_sample=[
                {
                    "player1_id": d.player1_id,
                    "player1_name": d.player1_name,
                    "player2_id": d.player2_id,
                    "player2_name": d.player2_name,
                    "similarity_score": d.similarity_score,
                    "matching_fields": d.matching_fields,
                    "recommendation": d.recommendation,
                }
                for d in report.duplicate_candidates[:25]
            ],
            duplicate_matches_count=int(summary.get("duplicate_match_candidates", 0)),
            integrity_issues_count=len(report.integrity_issues),
            anomalies_count=len(report.anomalies),
            recommendations=report.recommendations,
        )

    @staticmethod
    def trigger_cricsheet_import(
        db: Session, dry_run: bool = True, limit: Optional[int] = None, triggered_by: str = "admin_data_centre"
    ) -> DataImportRunItem:
        archive, people = _default_cricsheet_paths()
        if not archive.exists():
            raise FileNotFoundError(f"Authorized Cricsheet archive not found at {archive}")
        ingestor = CricsheetIPLIngestor(db=db, triggered_by=triggered_by)
        run = ingestor.ingest_archive(
            archive_path=archive,
            people_csv_path=people if people.exists() else None,
            limit=limit,
            dry_run=dry_run,
        )
        return DataImportRunItem.model_validate(run)

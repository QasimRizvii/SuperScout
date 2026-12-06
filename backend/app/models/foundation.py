"""
SuperScout Backend — Phase 1 Historical Cricket Data Foundation Models

Defines normalized entities for data provenance, franchises, competitions, seasons,
ball-by-ball deliveries, fielding performances, squad memberships, and role history.
"""
from datetime import date, datetime
from typing import Any, Dict, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum as SQLEnum,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import PlayerRole


class DataSource(Base):
    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False, default="archive")
    url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    license_name: Mapped[str] = mapped_column(String(120), nullable=False)
    license_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    attribution_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    import_runs = relationship("DataImportRun", back_populates="data_source")


class DataImportRun(Base):
    __tablename__ = "data_import_runs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"), nullable=False, index=True)
    batch_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    dataset_version: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    raw_archive_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    raw_checksum: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="running", index=True)
    files_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    matches_processed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    matches_inserted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    matches_skipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    deliveries_inserted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    warnings_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    errors_summary: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    warnings_summary: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    triggered_by: Mapped[str] = mapped_column(String(100), default="cli", nullable=False)
    triggered_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    data_source = relationship("DataSource", back_populates="import_runs")


class Franchise(Base):
    __tablename__ = "franchises"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    canonical_name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False, index=True)
    short_name: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    country: Mapped[str] = mapped_column(String(100), default="India", nullable=False)
    founded_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    teams = relationship("Team", back_populates="franchise")


class Competition(Base):
    __tablename__ = "competitions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    short_name: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    match_type: Mapped[str] = mapped_column(String(20), default="T20", nullable=False)
    country: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    organizer: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    seasons = relationship("Season", back_populates="competition", cascade="all, delete-orphan")


class Season(Base):
    __tablename__ = "seasons"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    competition_id: Mapped[int] = mapped_column(
        ForeignKey("competitions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    match_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("competition_id", "name", name="uq_competition_season_name"),
    )

    competition = relationship("Competition", back_populates="seasons")


class Delivery(Base):
    __tablename__ = "deliveries"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    innings_id: Mapped[int] = mapped_column(
        ForeignKey("innings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    over_number: Mapped[int] = mapped_column(Integer, nullable=False)
    ball_number: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    phase: Mapped[str] = mapped_column(String(20), nullable=False, default="middle", index=True)
    batting_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), nullable=False)
    bowling_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), nullable=False)
    batter_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False, index=True)
    bowler_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False, index=True)
    non_striker_id: Mapped[Optional[int]] = mapped_column(ForeignKey("players.id"), nullable=True)
    runs_batter: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    runs_extras: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    runs_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    extras_type: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    is_legal_ball: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_boundary_four: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_boundary_six: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_wicket: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dismissal_kind: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    player_out_id: Mapped[Optional[int]] = mapped_column(ForeignKey("players.id"), nullable=True)
    fielder_id: Mapped[Optional[int]] = mapped_column(ForeignKey("players.id"), nullable=True)

    __table_args__ = (
        UniqueConstraint("innings_id", "delivery_sequence", name="uq_innings_delivery_sequence"),
        Index("ix_deliveries_batter_bowler", "batter_id", "bowler_id"),
        CheckConstraint("over_number >= 0", name="chk_delivery_over_non_negative"),
        CheckConstraint("runs_batter >= 0", name="chk_delivery_runs_batter_non_negative"),
        CheckConstraint("runs_extras >= 0", name="chk_delivery_runs_extras_non_negative"),
        CheckConstraint("runs_total >= 0", name="chk_delivery_runs_total_non_negative"),
    )


class FieldingPerformance(Base):
    __tablename__ = "fielding_performances"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    innings_id: Mapped[int] = mapped_column(
        ForeignKey("innings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False, index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), nullable=False)
    catches: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    stumpings: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    run_outs_direct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    run_outs_assisted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("innings_id", "player_id", name="uq_fielding_innings_player"),
        CheckConstraint("catches >= 0", name="chk_fielding_catches_non_negative"),
        CheckConstraint("stumpings >= 0", name="chk_fielding_stumpings_non_negative"),
        CheckConstraint("run_outs_direct >= 0", name="chk_fielding_run_outs_direct_non_negative"),
        CheckConstraint("run_outs_assisted >= 0", name="chk_fielding_run_outs_assisted_non_negative"),
    )


class SquadMembership(Base):
    __tablename__ = "squad_memberships"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    franchise_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("franchises.id", ondelete="SET NULL"), nullable=True, index=True
    )
    team_id: Mapped[int] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    season_id: Mapped[int] = mapped_column(
        ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    player_id: Mapped[int] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role_in_season: Mapped[PlayerRole] = mapped_column(
        SQLEnum(PlayerRole, native_enum=False, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=PlayerRole.BATTER,
    )
    matches_played: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    membership_source: Mapped[str] = mapped_column(
        String(50), default="observed_match_participation", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("team_id", "season_id", "player_id", name="uq_squad_team_season_player"),
    )

    team = relationship("Team")
    franchise = relationship("Franchise")
    season = relationship("Season")
    player = relationship("Player")


class PlayerRoleHistory(Base):
    __tablename__ = "player_role_history"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True
    )
    season_id: Mapped[int] = mapped_column(
        ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[PlayerRole] = mapped_column(
        SQLEnum(PlayerRole, native_enum=False, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    evidence_source: Mapped[str] = mapped_column(
        String(80), default="observed_match_participation", nullable=False
    )
    matches_observed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("player_id", "season_id", name="uq_player_role_history_season"),
    )


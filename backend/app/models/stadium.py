"""
SuperScout Backend — AI Stadium Intelligence & Dynamic Field Placement Models
"""
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class StadiumProfile(Base):
    """Comprehensive cricket stadium metadata linked to canonical Venue records where matched."""

    __tablename__ = "stadium_profiles"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    venue_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("venues.id", ondelete="SET NULL"), unique=True, nullable=True, index=True
    )
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    short_name: Mapped[str] = mapped_column(String(40), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    country: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    capacity: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Orientation & Geometry (degrees clockwise from True North for main pitch strip axis)
    pitch_orientation_deg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    north_end_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    south_end_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    boundary_straight_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    boundary_square_off_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    boundary_square_leg_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    boundary_fine_leg_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    boundary_third_man_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    dimensions_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    boundary_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Pitch & Ground Characteristics (verified surface metadata vs model parameters)
    pitch_surface_type: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    pitch_slope_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    default_pace_rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    default_spin_rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    default_bounce_rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    default_seam_rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    metadata_source: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)

    # 3D Stadium Visualization Configuration
    model_variant: Mapped[str] = mapped_column(String(50), nullable=False, default="international_bowl")
    stands_config: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    venue = relationship("Venue")

    __table_args__ = (
        CheckConstraint("latitude >= -90.0 AND latitude <= 90.0", name="chk_stadium_lat_valid"),
        CheckConstraint("longitude >= -180.0 AND longitude <= 180.0", name="chk_stadium_lon_valid"),
    )


class CompetitionFieldingRule(Base):
    """Configurable Laws of Cricket & competition playing condition fielding restrictions."""

    __tablename__ = "competition_fielding_rules"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    format: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # T20, ODI, Test, Domestic
    phase: Mapped[str] = mapped_column(String(30), nullable=False, index=True)   # powerplay, middle, death, all
    over_start: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    over_end: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_outside_circle: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    min_inside_circle: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_behind_square_leg: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    max_behind_square_off: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    circle_radius_yards: Mapped[float] = mapped_column(Float, nullable=False, default=30.0)
    rule_scope: Mapped[str] = mapped_column(
        String(60), nullable=False, default="Competition Playing Condition"
    )
    law_reference: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class FieldPlacementConfig(Base):
    """Persisted tactical 9-fielder strategies saved by Scouts, Analysts, or Admins."""

    __tablename__ = "field_placement_configs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    stadium_id: Mapped[int] = mapped_column(
        ForeignKey("stadium_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    format: Mapped[str] = mapped_column(String(30), nullable=False, default="T20")
    strategy_mode: Mapped[str] = mapped_column(String(40), nullable=False, default="balanced")
    rule_code: Mapped[str] = mapped_column(String(80), nullable=False, default="IPL_T20_NON_PP")
    batter_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("players.id", ondelete="SET NULL"), nullable=True, index=True
    )
    bowler_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("players.id", ondelete="SET NULL"), nullable=True, index=True
    )
    bowling_end: Mapped[str] = mapped_column(String(30), nullable=False, default="north")
    innings_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    over_number: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    current_score: Mapped[int] = mapped_column(Integer, nullable=False, default=52)
    wickets_lost: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    target_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    fielders: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False)
    is_legal: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    validation_summary: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    tactical_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    stadium = relationship("StadiumProfile")


class PlatformConfig(Base):
    """Administrator-managed provider and AI module settings (no secrets stored here)."""

    __tablename__ = "platform_configs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    weather_provider: Mapped[str] = mapped_column(String(60), nullable=False, default="open_meteo")
    cricket_data_provider: Mapped[str] = mapped_column(String(60), nullable=False, default="cricsheet_postgres")
    live_match_provider: Mapped[str] = mapped_column(String(60), nullable=False, default="manual")
    ai_explanation_mode: Mapped[str] = mapped_column(String(60), nullable=False, default="statistical_tactical")
    settings_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    updated_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


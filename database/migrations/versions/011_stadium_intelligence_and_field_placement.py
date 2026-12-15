"""Stadium Intelligence, Competition Fielding Rules, Saved Strategies & Platform Config

Revision ID: 011_stadium_intelligence_fields
Revises: 010_phase2_auth_rbac_audit
Create Date: 2026-12-16 01:25:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "011_stadium_intelligence_fields"
down_revision: Union[str, None] = "010_phase2_auth_rbac_audit"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "stadium_profiles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("venue_id", sa.Integer(), nullable=True),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("short_name", sa.String(length=40), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("country", sa.String(length=100), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default="UTC"),
        sa.Column("capacity", sa.Integer(), nullable=True),
        sa.Column("pitch_orientation_deg", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("north_end_name", sa.String(length=100), nullable=True),
        sa.Column("south_end_name", sa.String(length=100), nullable=True),
        sa.Column("boundary_straight_m", sa.Float(), nullable=True),
        sa.Column("boundary_square_off_m", sa.Float(), nullable=True),
        sa.Column("boundary_square_leg_m", sa.Float(), nullable=True),
        sa.Column("boundary_fine_leg_m", sa.Float(), nullable=True),
        sa.Column("boundary_third_man_m", sa.Float(), nullable=True),
        sa.Column("dimensions_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("boundary_notes", sa.Text(), nullable=True),
        sa.Column("pitch_surface_type", sa.String(length=120), nullable=True),
        sa.Column("pitch_slope_notes", sa.Text(), nullable=True),
        sa.Column("default_pace_rating", sa.Float(), nullable=True),
        sa.Column("default_spin_rating", sa.Float(), nullable=True),
        sa.Column("default_bounce_rating", sa.Float(), nullable=True),
        sa.Column("default_seam_rating", sa.Float(), nullable=True),
        sa.Column("metadata_source", sa.String(length=180), nullable=True),
        sa.Column("model_variant", sa.String(length=50), nullable=False, server_default="international_bowl"),
        sa.Column("stands_config", sa.JSON(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("latitude >= -90.0 AND latitude <= 90.0", name="chk_stadium_lat_valid"),
        sa.CheckConstraint("longitude >= -180.0 AND longitude <= 180.0", name="chk_stadium_lon_valid"),
        sa.ForeignKeyConstraint(["venue_id"], ["venues.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_stadium_profiles_code"),
        sa.UniqueConstraint("venue_id", name="uq_stadium_profiles_venue_id"),
    )
    op.create_index("ix_stadium_profiles_code", "stadium_profiles", ["code"], unique=True)
    op.create_index("ix_stadium_profiles_name", "stadium_profiles", ["name"])
    op.create_index("ix_stadium_profiles_city", "stadium_profiles", ["city"])
    op.create_index("ix_stadium_profiles_country", "stadium_profiles", ["country"])
    op.create_index("ix_stadium_profiles_is_active", "stadium_profiles", ["is_active"])

    op.create_table(
        "competition_fielding_rules",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("format", sa.String(length=30), nullable=False),
        sa.Column("phase", sa.String(length=30), nullable=False),
        sa.Column("over_start", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("over_end", sa.Integer(), nullable=True),
        sa.Column("max_outside_circle", sa.Integer(), nullable=True),
        sa.Column("min_inside_circle", sa.Integer(), nullable=True),
        sa.Column("max_behind_square_leg", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("max_behind_square_off", sa.Integer(), nullable=True),
        sa.Column("circle_radius_yards", sa.Float(), nullable=False, server_default="30.0"),
        sa.Column("rule_scope", sa.String(length=60), nullable=False, server_default="Competition Playing Condition"),
        sa.Column("law_reference", sa.String(length=120), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_competition_fielding_rules_code"),
    )
    op.create_index("ix_competition_fielding_rules_code", "competition_fielding_rules", ["code"], unique=True)
    op.create_index("ix_competition_fielding_rules_format", "competition_fielding_rules", ["format"])
    op.create_index("ix_competition_fielding_rules_phase", "competition_fielding_rules", ["phase"])

    op.create_table(
        "field_placement_configs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("stadium_id", sa.Integer(), nullable=False),
        sa.Column("format", sa.String(length=30), nullable=False, server_default="T20"),
        sa.Column("strategy_mode", sa.String(length=40), nullable=False, server_default="balanced"),
        sa.Column("rule_code", sa.String(length=80), nullable=False, server_default="IPL_T20_NON_PP"),
        sa.Column("batter_id", sa.Integer(), nullable=True),
        sa.Column("bowler_id", sa.Integer(), nullable=True),
        sa.Column("bowling_end", sa.String(length=30), nullable=False, server_default="north"),
        sa.Column("innings_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("over_number", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("current_score", sa.Integer(), nullable=False, server_default="52"),
        sa.Column("wickets_lost", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("target_score", sa.Integer(), nullable=True),
        sa.Column("fielders", sa.JSON(), nullable=False),
        sa.Column("is_legal", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("validation_summary", sa.JSON(), nullable=True),
        sa.Column("tactical_summary", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["stadium_id"], ["stadium_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["batter_id"], ["players.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["bowler_id"], ["players.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_field_placement_configs_stadium_id", "field_placement_configs", ["stadium_id"])
    op.create_index("ix_field_placement_configs_batter_id", "field_placement_configs", ["batter_id"])
    op.create_index("ix_field_placement_configs_bowler_id", "field_placement_configs", ["bowler_id"])
    op.create_index("ix_field_placement_configs_created_by_user_id", "field_placement_configs", ["created_by_user_id"])

    op.create_table(
        "platform_configs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("weather_provider", sa.String(length=60), nullable=False, server_default="open_meteo"),
        sa.Column("cricket_data_provider", sa.String(length=60), nullable=False, server_default="cricsheet_postgres"),
        sa.Column("live_match_provider", sa.String(length=60), nullable=False, server_default="manual"),
        sa.Column("ai_explanation_mode", sa.String(length=60), nullable=False, server_default="statistical_tactical"),
        sa.Column("settings_json", sa.JSON(), nullable=True),
        sa.Column("updated_by_user_id", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key", name="uq_platform_configs_key"),
    )
    op.create_index("ix_platform_configs_key", "platform_configs", ["key"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_platform_configs_key", table_name="platform_configs")
    op.drop_table("platform_configs")

    op.drop_index("ix_field_placement_configs_created_by_user_id", table_name="field_placement_configs")
    op.drop_index("ix_field_placement_configs_bowler_id", table_name="field_placement_configs")
    op.drop_index("ix_field_placement_configs_batter_id", table_name="field_placement_configs")
    op.drop_index("ix_field_placement_configs_stadium_id", table_name="field_placement_configs")
    op.drop_table("field_placement_configs")

    op.drop_index("ix_competition_fielding_rules_phase", table_name="competition_fielding_rules")
    op.drop_index("ix_competition_fielding_rules_format", table_name="competition_fielding_rules")
    op.drop_index("ix_competition_fielding_rules_code", table_name="competition_fielding_rules")
    op.drop_table("competition_fielding_rules")

    op.drop_index("ix_stadium_profiles_is_active", table_name="stadium_profiles")
    op.drop_index("ix_stadium_profiles_country", table_name="stadium_profiles")
    op.drop_index("ix_stadium_profiles_city", table_name="stadium_profiles")
    op.drop_index("ix_stadium_profiles_name", table_name="stadium_profiles")
    op.drop_index("ix_stadium_profiles_code", table_name="stadium_profiles")
    op.drop_table("stadium_profiles")


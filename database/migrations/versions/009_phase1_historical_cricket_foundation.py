"""Phase 1 Historical Cricket Data Foundation Schema

Revision ID: 009_phase1_historical_foundation
Revises: 008_sync_postgresql_sequences
Create Date: 2026-12-05

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "009_phase1_historical_foundation"
down_revision: Union[str, None] = "008_sync_postgresql_sequences"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── 1. Data Sources & Import History ─────────────────────────────────────
    op.create_table(
        "data_sources",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("source_type", sa.String(length=50), nullable=False, server_default="archive"),
        sa.Column("url", sa.String(length=255), nullable=True),
        sa.Column("license_name", sa.String(length=120), nullable=False),
        sa.Column("license_url", sa.String(length=255), nullable=True),
        sa.Column("attribution_text", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_data_sources_code", "data_sources", ["code"])

    op.create_table(
        "data_import_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.String(length=100), nullable=False),
        sa.Column("dataset_version", sa.String(length=80), nullable=True),
        sa.Column("raw_archive_path", sa.String(length=255), nullable=True),
        sa.Column("raw_checksum", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="running"),
        sa.Column("files_total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("matches_processed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("matches_inserted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("matches_skipped", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("deliveries_inserted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records_failed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("warnings_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("errors_summary", sa.JSON(), nullable=True),
        sa.Column("warnings_summary", sa.JSON(), nullable=True),
        sa.Column("triggered_by", sa.String(length=100), nullable=False, server_default="cli"),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_id"),
    )
    op.create_index("ix_data_import_runs_source_id", "data_import_runs", ["source_id"])
    op.create_index("ix_data_import_runs_batch_id", "data_import_runs", ["batch_id"])
    op.create_index("ix_data_import_runs_status", "data_import_runs", ["status"])

    # ── 2. Franchises, Competitions, Seasons ─────────────────────────────────
    op.create_table(
        "franchises",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("canonical_name", sa.String(length=150), nullable=False),
        sa.Column("short_name", sa.String(length=30), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("country", sa.String(length=100), nullable=False, server_default="India"),
        sa.Column("founded_year", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("canonical_name"),
    )
    op.create_index("ix_franchises_canonical_name", "franchises", ["canonical_name"])
    op.create_index("ix_franchises_short_name", "franchises", ["short_name"])
    op.create_index("ix_franchises_is_active", "franchises", ["is_active"])

    op.create_table(
        "competitions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("short_name", sa.String(length=50), nullable=True),
        sa.Column("match_type", sa.String(length=20), nullable=False, server_default="T20"),
        sa.Column("country", sa.String(length=100), nullable=True),
        sa.Column("organizer", sa.String(length=150), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_competitions_code", "competitions", ["code"])

    op.create_table(
        "seasons",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("competition_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("match_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["competition_id"], ["competitions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("competition_id", "name", name="uq_competition_season_name"),
    )
    op.create_index("ix_seasons_competition_id", "seasons", ["competition_id"])
    op.create_index("ix_seasons_name", "seasons", ["name"])

    # ── 3. Additive Identity & Provenance Columns on Existing Tables ─────────
    op.add_column("players", sa.Column("cricsheet_id", sa.String(length=32), nullable=True))
    op.add_column("players", sa.Column("unique_name", sa.String(length=150), nullable=True))
    op.add_column("players", sa.Column("key_cricinfo", sa.String(length=40), nullable=True))
    op.add_column("players", sa.Column("key_bcci", sa.String(length=40), nullable=True))
    op.add_column("players", sa.Column("source_id", sa.Integer(), nullable=True))
    op.create_unique_constraint("uq_players_cricsheet_id", "players", ["cricsheet_id"])
    op.create_index("ix_players_cricsheet_id", "players", ["cricsheet_id"])
    op.create_index("ix_players_unique_name", "players", ["unique_name"])
    op.create_index("ix_players_key_cricinfo", "players", ["key_cricinfo"])
    op.create_index("ix_players_source_id", "players", ["source_id"])
    op.create_foreign_key("fk_players_source_id", "players", "data_sources", ["source_id"], ["id"])

    op.add_column("teams", sa.Column("franchise_id", sa.Integer(), nullable=True))
    op.add_column("teams", sa.Column("source_id", sa.Integer(), nullable=True))
    op.create_index("ix_teams_franchise_id", "teams", ["franchise_id"])
    op.create_index("ix_teams_source_id", "teams", ["source_id"])
    op.create_foreign_key("fk_teams_franchise_id", "teams", "franchises", ["franchise_id"], ["id"])
    op.create_foreign_key("fk_teams_source_id", "teams", "data_sources", ["source_id"], ["id"])

    op.add_column("venues", sa.Column("canonical_name", sa.String(length=150), nullable=True))
    op.add_column("venues", sa.Column("source_id", sa.Integer(), nullable=True))
    op.create_index("ix_venues_canonical_name", "venues", ["canonical_name"])
    op.create_index("ix_venues_source_id", "venues", ["source_id"])
    op.create_foreign_key("fk_venues_source_id", "venues", "data_sources", ["source_id"], ["id"])

    op.add_column("matches", sa.Column("competition_id", sa.Integer(), nullable=True))
    op.add_column("matches", sa.Column("season_id", sa.Integer(), nullable=True))
    op.add_column("matches", sa.Column("source_id", sa.Integer(), nullable=True))
    op.add_column("matches", sa.Column("balls_per_over", sa.Integer(), nullable=False, server_default="6"))
    op.add_column("matches", sa.Column("overs_limit", sa.Integer(), nullable=True))
    op.add_column("matches", sa.Column("player_of_match_id", sa.Integer(), nullable=True))
    op.add_column("matches", sa.Column("outcome_result", sa.String(length=50), nullable=True))
    op.create_index("ix_matches_competition_id", "matches", ["competition_id"])
    op.create_index("ix_matches_season_id", "matches", ["season_id"])
    op.create_index("ix_matches_source_id", "matches", ["source_id"])
    op.create_foreign_key("fk_matches_competition_id", "matches", "competitions", ["competition_id"], ["id"])
    op.create_foreign_key("fk_matches_season_id", "matches", "seasons", ["season_id"], ["id"])
    op.create_foreign_key("fk_matches_source_id", "matches", "data_sources", ["source_id"], ["id"])
    op.create_foreign_key("fk_matches_player_of_match_id", "matches", "players", ["player_of_match_id"], ["id"])

    op.add_column("innings", sa.Column("is_super_over", sa.Boolean(), nullable=False, server_default="false"))
    op.add_column("innings", sa.Column("target_runs", sa.Integer(), nullable=True))
    op.add_column("innings", sa.Column("target_overs", sa.Float(), nullable=True))

    op.create_unique_constraint("uq_batting_match_innings_player", "batting_performances", ["match_id", "innings_id", "player_id"])
    op.create_unique_constraint("uq_bowling_match_innings_player", "bowling_performances", ["match_id", "innings_id", "player_id"])

    # ── 4. Deliveries, Fielding, Squad Memberships, Role History ──────────────
    op.create_table(
        "deliveries",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("match_id", sa.Integer(), nullable=False),
        sa.Column("innings_id", sa.Integer(), nullable=False),
        sa.Column("over_number", sa.Integer(), nullable=False),
        sa.Column("ball_number", sa.Integer(), nullable=False),
        sa.Column("delivery_sequence", sa.Integer(), nullable=False),
        sa.Column("phase", sa.String(length=20), nullable=False, server_default="middle"),
        sa.Column("batting_team_id", sa.Integer(), nullable=False),
        sa.Column("bowling_team_id", sa.Integer(), nullable=False),
        sa.Column("batter_id", sa.Integer(), nullable=False),
        sa.Column("bowler_id", sa.Integer(), nullable=False),
        sa.Column("non_striker_id", sa.Integer(), nullable=True),
        sa.Column("runs_batter", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("runs_extras", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("runs_total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("extras_type", sa.String(length=30), nullable=True),
        sa.Column("is_legal_ball", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_boundary_four", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_boundary_six", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_wicket", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("dismissal_kind", sa.String(length=50), nullable=True),
        sa.Column("player_out_id", sa.Integer(), nullable=True),
        sa.Column("fielder_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["match_id"], ["matches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["innings_id"], ["innings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["batting_team_id"], ["teams.id"]),
        sa.ForeignKeyConstraint(["bowling_team_id"], ["teams.id"]),
        sa.ForeignKeyConstraint(["batter_id"], ["players.id"]),
        sa.ForeignKeyConstraint(["bowler_id"], ["players.id"]),
        sa.ForeignKeyConstraint(["non_striker_id"], ["players.id"]),
        sa.ForeignKeyConstraint(["player_out_id"], ["players.id"]),
        sa.ForeignKeyConstraint(["fielder_id"], ["players.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("innings_id", "delivery_sequence", name="uq_innings_delivery_sequence"),
        sa.CheckConstraint("over_number >= 0", name="chk_delivery_over_non_negative"),
        sa.CheckConstraint("runs_batter >= 0", name="chk_delivery_runs_batter_non_negative"),
        sa.CheckConstraint("runs_extras >= 0", name="chk_delivery_runs_extras_non_negative"),
        sa.CheckConstraint("runs_total >= 0", name="chk_delivery_runs_total_non_negative"),
    )
    op.create_index("ix_deliveries_match_id", "deliveries", ["match_id"])
    op.create_index("ix_deliveries_innings_id", "deliveries", ["innings_id"])
    op.create_index("ix_deliveries_phase", "deliveries", ["phase"])
    op.create_index("ix_deliveries_batter_id", "deliveries", ["batter_id"])
    op.create_index("ix_deliveries_bowler_id", "deliveries", ["bowler_id"])
    op.create_index("ix_deliveries_batter_bowler", "deliveries", ["batter_id", "bowler_id"])

    op.create_table(
        "fielding_performances",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("match_id", sa.Integer(), nullable=False),
        sa.Column("innings_id", sa.Integer(), nullable=False),
        sa.Column("player_id", sa.Integer(), nullable=False),
        sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("catches", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("stumpings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("run_outs_direct", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("run_outs_assisted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["match_id"], ["matches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["innings_id"], ["innings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["player_id"], ["players.id"]),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("innings_id", "player_id", name="uq_fielding_innings_player"),
        sa.CheckConstraint("catches >= 0", name="chk_fielding_catches_non_negative"),
        sa.CheckConstraint("stumpings >= 0", name="chk_fielding_stumpings_non_negative"),
        sa.CheckConstraint("run_outs_direct >= 0", name="chk_fielding_run_outs_direct_non_negative"),
        sa.CheckConstraint("run_outs_assisted >= 0", name="chk_fielding_run_outs_assisted_non_negative"),
    )
    op.create_index("ix_fielding_performances_match_id", "fielding_performances", ["match_id"])
    op.create_index("ix_fielding_performances_innings_id", "fielding_performances", ["innings_id"])
    op.create_index("ix_fielding_performances_player_id", "fielding_performances", ["player_id"])

    op.create_table(
        "squad_memberships",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("franchise_id", sa.Integer(), nullable=True),
        sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("season_id", sa.Integer(), nullable=False),
        sa.Column("player_id", sa.Integer(), nullable=False),
        sa.Column("role_in_season", sa.String(length=50), nullable=False, server_default="batter"),
        sa.Column("matches_played", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("membership_source", sa.String(length=50), nullable=False, server_default="observed_match_participation"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["franchise_id"], ["franchises.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["season_id"], ["seasons.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["player_id"], ["players.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("team_id", "season_id", "player_id", name="uq_squad_team_season_player"),
    )
    op.create_index("ix_squad_memberships_franchise_id", "squad_memberships", ["franchise_id"])
    op.create_index("ix_squad_memberships_team_id", "squad_memberships", ["team_id"])
    op.create_index("ix_squad_memberships_season_id", "squad_memberships", ["season_id"])
    op.create_index("ix_squad_memberships_player_id", "squad_memberships", ["player_id"])

    op.create_table(
        "player_role_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("player_id", sa.Integer(), nullable=False),
        sa.Column("season_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=50), nullable=False),
        sa.Column("evidence_source", sa.String(length=80), nullable=False, server_default="observed_match_participation"),
        sa.Column("matches_observed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["player_id"], ["players.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["season_id"], ["seasons.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("player_id", "season_id", name="uq_player_role_history_season"),
    )
    op.create_index("ix_player_role_history_player_id", "player_role_history", ["player_id"])
    op.create_index("ix_player_role_history_season_id", "player_role_history", ["season_id"])


def downgrade() -> None:
    op.drop_table("player_role_history")
    op.drop_table("squad_memberships")
    op.drop_table("fielding_performances")
    op.drop_table("deliveries")

    op.drop_constraint("uq_bowling_match_innings_player", "bowling_performances", type_="unique")
    op.drop_constraint("uq_batting_match_innings_player", "batting_performances", type_="unique")

    op.drop_column("innings", "target_overs")
    op.drop_column("innings", "target_runs")
    op.drop_column("innings", "is_super_over")

    op.drop_constraint("fk_matches_player_of_match_id", "matches", type_="foreignkey")
    op.drop_constraint("fk_matches_source_id", "matches", type_="foreignkey")
    op.drop_constraint("fk_matches_season_id", "matches", type_="foreignkey")
    op.drop_constraint("fk_matches_competition_id", "matches", type_="foreignkey")
    op.drop_index("ix_matches_source_id", table_name="matches")
    op.drop_index("ix_matches_season_id", table_name="matches")
    op.drop_index("ix_matches_competition_id", table_name="matches")
    op.drop_column("matches", "outcome_result")
    op.drop_column("matches", "player_of_match_id")
    op.drop_column("matches", "overs_limit")
    op.drop_column("matches", "balls_per_over")
    op.drop_column("matches", "source_id")
    op.drop_column("matches", "season_id")
    op.drop_column("matches", "competition_id")

    op.drop_constraint("fk_venues_source_id", "venues", type_="foreignkey")
    op.drop_index("ix_venues_source_id", table_name="venues")
    op.drop_index("ix_venues_canonical_name", table_name="venues")
    op.drop_column("venues", "source_id")
    op.drop_column("venues", "canonical_name")

    op.drop_constraint("fk_teams_source_id", "teams", type_="foreignkey")
    op.drop_constraint("fk_teams_franchise_id", "teams", type_="foreignkey")
    op.drop_index("ix_teams_source_id", table_name="teams")
    op.drop_index("ix_teams_franchise_id", table_name="teams")
    op.drop_column("teams", "source_id")
    op.drop_column("teams", "franchise_id")

    op.drop_constraint("fk_players_source_id", "players", type_="foreignkey")
    op.drop_index("ix_players_source_id", table_name="players")
    op.drop_index("ix_players_key_cricinfo", table_name="players")
    op.drop_index("ix_players_unique_name", table_name="players")
    op.drop_index("ix_players_cricsheet_id", table_name="players")
    op.drop_constraint("uq_players_cricsheet_id", "players", type_="unique")
    op.drop_column("players", "source_id")
    op.drop_column("players", "key_bcci")
    op.drop_column("players", "key_cricinfo")
    op.drop_column("players", "unique_name")
    op.drop_column("players", "cricsheet_id")

    op.drop_table("seasons")
    op.drop_table("competitions")
    op.drop_table("franchises")
    op.drop_table("data_import_runs")
    op.drop_table("data_sources")


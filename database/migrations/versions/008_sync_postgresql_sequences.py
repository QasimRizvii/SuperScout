"""Synchronize PostgreSQL serial sequences after explicit ID seeds

Revision ID: 008_sync_postgresql_sequences
Revises: 007_ipl_2026_and_provenance
Create Date: 2026-12-05

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "008_sync_postgresql_sequences"
down_revision: Union[str, None] = "007_ipl_2026_and_provenance"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES_WITH_ID_SEQ = [
    "players",
    "teams",
    "venues",
    "matches",
    "innings",
    "batting_performances",
    "bowling_performances",
    "player_matchups",
    "auctions",
    "auction_transactions",
    "scouting_watchlists",
    "scouting_notes",
    "data_provenance_logs",
]


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    for table in TABLES_WITH_ID_SEQ:
        bind.execute(
            sa.text(
                f"""
                SELECT setval(
                    pg_get_serial_sequence('{table}', 'id'),
                    COALESCE((SELECT MAX(id) FROM {table}), 1),
                    (SELECT COUNT(*) > 0 FROM {table})
                )
                WHERE pg_get_serial_sequence('{table}', 'id') IS NOT NULL;
                """
            )
        )


def downgrade() -> None:
    # Sequence synchronization is non-destructive and does not require reverting.
    pass


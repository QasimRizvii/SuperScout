"""Register IPL 2026 season and synthetic sample data provenance

Revision ID: 007_ipl_2026_and_provenance
Revises: 006_update_canonical_ipl_teams
Create Date: 2026-09-23

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '007_ipl_2026_and_provenance'
down_revision: Union[str, None] = '006_update_canonical_ipl_teams'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── 1. Create IPL 2026 Season Auction Entry ────────────────────────────────
    op.execute(
        """
        INSERT INTO auctions (id, season, auction_name, auction_date, auction_type, created_at)
        VALUES (1, '2026', 'IPL 2026 Mega Auction', '2026-02-01', 'mega', NOW())
        ON CONFLICT (id) DO UPDATE SET
            season = '2026',
            auction_name = 'IPL 2026 Mega Auction',
            auction_type = 'mega';
        """
    )

    # ── 2. Register Data Provenance Log for Synthetic Sample Data ──────────────
    op.execute(
        """
        INSERT INTO data_provenance_logs (batch_id, source_name, source_type, dataset_version, records_processed, status, details, imported_at)
        VALUES (
            'BATCH_SYNTHETIC_SAMPLE_2024_01',
            'data/sample',
            'sample_csv',
            '0.1-synthetic-demo',
            12,
            'completed',
            '{"is_synthetic": true, "environment": "demo", "description": "Synthetic sample dataset for development and initial platform testing"}',
            NOW()
        )
        ON CONFLICT DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM auctions WHERE season = '2026';")
    op.execute("DELETE FROM data_provenance_logs WHERE batch_id = 'BATCH_SYNTHETIC_SAMPLE_2024_01';")

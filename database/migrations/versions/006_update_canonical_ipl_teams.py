"""Update and seed canonical 10 IPL franchise teams

Revision ID: 006_update_canonical_ipl_teams
Revises: 005_add_data_provenance_tables
Create Date: 2026-09-23

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '006_update_canonical_ipl_teams'
down_revision: Union[str, None] = '005_add_data_provenance_tables'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── 1. Update Existing Team IDs 1–4 to Canonical IPL Franchises ─────────────
    op.execute(
        """
        UPDATE teams
        SET name = 'Mumbai Indians',
            short_name = 'MI',
            abbreviation = 'MI',
            city = 'Mumbai',
            country = 'India',
            team_type = 'franchise',
            is_active = true
        WHERE id = 1;
        """
    )
    op.execute(
        """
        UPDATE teams
        SET name = 'Delhi Capitals',
            short_name = 'DC',
            abbreviation = 'DC',
            city = 'Delhi',
            country = 'India',
            team_type = 'franchise',
            is_active = true
        WHERE id = 2;
        """
    )
    op.execute(
        """
        UPDATE teams
        SET name = 'Chennai Super Kings',
            short_name = 'CSK',
            abbreviation = 'CSK',
            city = 'Chennai',
            country = 'India',
            team_type = 'franchise',
            is_active = true
        WHERE id = 3;
        """
    )
    op.execute(
        """
        UPDATE teams
        SET name = 'Royal Challengers Bengaluru',
            short_name = 'RCB',
            abbreviation = 'RCB',
            city = 'Bengaluru',
            country = 'India',
            team_type = 'franchise',
            is_active = true
        WHERE id = 4;
        """
    )

    # ── 2. Insert Missing 6 Canonical IPL Franchises (IDs 5–10) ─────────────────
    op.execute(
        """
        INSERT INTO teams (id, name, short_name, abbreviation, city, country, team_type, is_active, created_at, updated_at)
        VALUES
            (5, 'Kolkata Knight Riders', 'KKR', 'KKR', 'Kolkata', 'India', 'franchise', true, NOW(), NOW()),
            (6, 'Sunrisers Hyderabad', 'SRH', 'SRH', 'Hyderabad', 'India', 'franchise', true, NOW(), NOW()),
            (7, 'Rajasthan Royals', 'RR', 'RR', 'Jaipur', 'India', 'franchise', true, NOW(), NOW()),
            (8, 'Punjab Kings', 'PBKS', 'PBKS', 'Mohali', 'India', 'franchise', true, NOW(), NOW()),
            (9, 'Gujarat Titans', 'GT', 'GT', 'Ahmedabad', 'India', 'franchise', true, NOW(), NOW()),
            (10, 'Lucknow Super Giants', 'LSG', 'LSG', 'Lucknow', 'India', 'franchise', true, NOW(), NOW())
        ON CONFLICT (id) DO UPDATE SET
            name = EXCLUDED.name,
            short_name = EXCLUDED.short_name,
            abbreviation = EXCLUDED.abbreviation,
            city = EXCLUDED.city,
            country = EXCLUDED.country,
            team_type = EXCLUDED.team_type,
            is_active = EXCLUDED.is_active,
            updated_at = NOW();
        """
    )

    # ── 3. Update Result Descriptions in Synthetic Sample Matches for Consistency ──
    op.execute(
        """
        UPDATE matches
        SET result_description = 'Mumbai Indians won by 15 runs'
        WHERE id = 1 AND result_description LIKE '%Mumbai Mavericks%';
        """
    )
    op.execute(
        """
        UPDATE matches
        SET result_description = 'Chennai Super Kings won by 4 wickets'
        WHERE id = 2 AND result_description LIKE '%Chennai Champions%';
        """
    )


def downgrade() -> None:
    # Remove newly created teams (IDs 5–10)
    op.execute("DELETE FROM teams WHERE id IN (5, 6, 7, 8, 9, 10);")

    # Revert teams 1–4 back to original mock names
    op.execute(
        """
        UPDATE teams
        SET name = 'Mumbai Mavericks', short_name = 'Mavericks', abbreviation = 'MM', city = 'Mumbai'
        WHERE id = 1;
        """
    )
    op.execute(
        """
        UPDATE teams
        SET name = 'Delhi Dragons', short_name = 'Dragons', abbreviation = 'DD', city = 'Delhi'
        WHERE id = 2;
        """
    )
    op.execute(
        """
        UPDATE teams
        SET name = 'Chennai Champions', short_name = 'Champions', abbreviation = 'CC', city = 'Chennai'
        WHERE id = 3;
        """
    )
    op.execute(
        """
        UPDATE teams
        SET name = 'Royal Challengers', short_name = 'Rays', abbreviation = 'RC', city = 'Bangalore'
        WHERE id = 4;
        """
    )

    # Revert match result descriptions
    op.execute("UPDATE matches SET result_description = 'Mumbai Mavericks won by 15 runs' WHERE id = 1;")
    op.execute("UPDATE matches SET result_description = 'Chennai Champions won by 4 wickets' WHERE id = 2;")

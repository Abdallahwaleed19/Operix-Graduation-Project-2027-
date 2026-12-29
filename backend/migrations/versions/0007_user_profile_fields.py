"""Add user profile fields (phone, contact_number, address, job_title, bio, avatar_url) to users table.

Revision ID: 0007_user_profile_fields
Revises: 0006_alerts_lifecycle_audit
Create Date: 2026-12-29 18:00:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0007_user_profile_fields"
down_revision: Union[str, None] = "0006_alerts_lifecycle_audit"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE users
            ADD COLUMN IF NOT EXISTS phone text,
            ADD COLUMN IF NOT EXISTS contact_number text,
            ADD COLUMN IF NOT EXISTS address text,
            ADD COLUMN IF NOT EXISTS job_title text,
            ADD COLUMN IF NOT EXISTS bio text,
            ADD COLUMN IF NOT EXISTS avatar_url text;

        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'ck_users_avatar_url_size'
                  AND conrelid = 'public.users'::regclass
            ) THEN
                ALTER TABLE users
                    ADD CONSTRAINT ck_users_avatar_url_size
                    CHECK (avatar_url IS NULL OR octet_length(avatar_url) <= 524288);
            END IF;
        END $$
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE users
            DROP CONSTRAINT IF EXISTS ck_users_avatar_url_size;

        ALTER TABLE users
            DROP COLUMN IF EXISTS avatar_url,
            DROP COLUMN IF EXISTS bio,
            DROP COLUMN IF EXISTS job_title,
            DROP COLUMN IF EXISTS address,
            DROP COLUMN IF EXISTS contact_number,
            DROP COLUMN IF EXISTS phone
        """
    )

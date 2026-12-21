"""Add alert read/lifecycle columns, email notification channel, and general audit_logs table with FORCE RLS.

Revision ID: 0006_alerts_lifecycle_audit
Revises: 0005_fix_discovered_camera_fk
Create Date: 2026-12-21 02:00:00.000000

NOTE: Keep unapplied on production Supabase until explicitly approved by the database owner.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0006_alerts_lifecycle_audit"
down_revision: Union[str, None] = "0005_fix_discovered_camera_fk"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # PostgreSQL forbids `ALTER TYPE ... ADD VALUE` inside PL/pgSQL DO blocks;
    # executing as a top-level DDL statement works both online (PG 12+) and offline (--sql).
    op.execute("ALTER TYPE notification_channel ADD VALUE IF NOT EXISTS 'email'")

    op.execute(
        """
        ALTER TABLE alerts
            ADD COLUMN IF NOT EXISTS read_at timestamptz,
            ADD COLUMN IF NOT EXISTS read_by uuid,
            ADD COLUMN IF NOT EXISTS acknowledged_at timestamptz,
            ADD COLUMN IF NOT EXISTS acknowledged_by uuid,
            ADD COLUMN IF NOT EXISTS resolved_at timestamptz,
            ADD COLUMN IF NOT EXISTS resolved_by uuid,
            ADD COLUMN IF NOT EXISTS resolution_note text;

        CREATE INDEX IF NOT EXISTS alerts_unread_idx
            ON alerts (factory_id, created_at DESC)
            WHERE read_at IS NULL;

        CREATE TABLE IF NOT EXISTS audit_logs (
            id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            factory_id      uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
            actor_user_id   uuid REFERENCES users (id) ON DELETE SET NULL,
            actor_role      varchar(40),
            action          varchar(80) NOT NULL,
            resource_type   varchar(60) NOT NULL,
            resource_id     varchar(120),
            outcome         varchar(20) NOT NULL DEFAULT 'success',
            details         jsonb,
            ip_address      varchar(64),
            created_at      timestamptz NOT NULL DEFAULT now()
        );

        CREATE INDEX IF NOT EXISTS audit_logs_factory_time_idx
            ON audit_logs (factory_id, created_at DESC);
        CREATE INDEX IF NOT EXISTS audit_logs_resource_idx
            ON audit_logs (factory_id, resource_type, resource_id);

        ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
        ALTER TABLE audit_logs FORCE ROW LEVEL SECURITY;

        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_policies
                WHERE schemaname = 'public' AND tablename = 'audit_logs' AND policyname = 'tenant_isolation'
            ) THEN
                CREATE POLICY tenant_isolation ON audit_logs
                    USING (factory_id = app_factory_id())
                    WITH CHECK (factory_id = app_factory_id());
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS audit_logs CASCADE;
        DROP INDEX IF EXISTS alerts_unread_idx;
        ALTER TABLE alerts
            DROP COLUMN IF EXISTS resolution_note,
            DROP COLUMN IF EXISTS resolved_by,
            DROP COLUMN IF EXISTS resolved_at,
            DROP COLUMN IF EXISTS acknowledged_by,
            DROP COLUMN IF EXISTS acknowledged_at,
            DROP COLUMN IF EXISTS read_by,
            DROP COLUMN IF EXISTS read_at;
        """
    )

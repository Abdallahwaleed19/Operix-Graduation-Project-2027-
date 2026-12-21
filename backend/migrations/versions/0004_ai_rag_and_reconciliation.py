"""Reconcile AI/RAG tables, pgvector extension (when available), and sensor_readings default partition.

Revision ID: 0004_ai_rag_and_reconciliation
Revises: 0003_edge_pairing_requests
Create Date: 2026-12-15 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_ai_rag_and_reconciliation"
down_revision: Union[str, None] = "0003_edge_pairing_requests"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    from alembic import context as alembic_context

    if alembic_context.is_offline_mode():
        has_vector = False
    else:
        bind = op.get_bind()
        has_vector = bool(
            bind.execute(sa.text("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")).scalar()
        )
    if has_vector:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        embedding_col_type = "vector(1536)"
    else:
        # Fallback matches VectorOrJSON(1536) in app/models/ai.py when pgvector is absent
        embedding_col_type = "jsonb"

    op.execute(
        """
        INSERT INTO permissions (code, description)
        VALUES (
            'ai.sensitive_data.read',
            'Read administrator-only sensitive factory, employee, and restricted investigation data via AI assistant'
        )
        ON CONFLICT (code) DO NOTHING;

        INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id
        FROM roles r
        JOIN permissions p ON p.code = 'ai.sensitive_data.read'
        WHERE r.code = 'factory_admin'
        ON CONFLICT DO NOTHING;

        CREATE TABLE IF NOT EXISTS ai_conversations (
            id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            factory_id  uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
            user_id     uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
            title       varchar(200) NOT NULL DEFAULT 'New Chat',
            created_at  timestamptz NOT NULL DEFAULT now(),
            updated_at  timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS ai_conversations_owner_idx
            ON ai_conversations (factory_id, user_id, updated_at DESC);

        CREATE TABLE IF NOT EXISTS ai_messages (
            id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            conversation_id     uuid NOT NULL REFERENCES ai_conversations (id) ON DELETE CASCADE,
            factory_id          uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
            role                varchar(20) NOT NULL CHECK (role IN ('user', 'assistant')),
            content             text NOT NULL,
            language            varchar(8) NOT NULL DEFAULT 'en',
            structured_data     jsonb,
            citations           jsonb,
            suggested_actions   jsonb,
            follow_up_questions jsonb,
            created_at          timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS ai_messages_conv_idx
            ON ai_messages (conversation_id, created_at ASC);

        CREATE TABLE IF NOT EXISTS ai_documents (
            id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            factory_id      uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
            title           varchar(200) NOT NULL,
            source_type     varchar(60) NOT NULL DEFAULT 'safety_manual',
            source_ref      varchar(200),
            classification  varchar(20) NOT NULL DEFAULT 'ordinary' CHECK (classification IN ('ordinary', 'sensitive')),
            language        varchar(8) NOT NULL DEFAULT 'en',
            content_hash    varchar(64),
            created_at      timestamptz NOT NULL DEFAULT now(),
            updated_at      timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS ai_documents_factory_idx
            ON ai_documents (factory_id, classification);
        """
    )

    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS ai_document_chunks (
            id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            document_id     uuid NOT NULL REFERENCES ai_documents (id) ON DELETE CASCADE,
            factory_id      uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
            chunk_index     integer NOT NULL DEFAULT 0,
            content         text NOT NULL,
            metadata        jsonb,
            embedding       {embedding_col_type},
            classification  varchar(20) NOT NULL DEFAULT 'ordinary' CHECK (classification IN ('ordinary', 'sensitive')),
            created_at      timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS ai_document_chunks_factory_idx
            ON ai_document_chunks (factory_id, classification);
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ai_audit_logs (
            id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            factory_id      uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
            user_id         uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
            role_code       varchar(40) NOT NULL,
            data_category   varchar(30) NOT NULL,
            operation       varchar(80) NOT NULL,
            outcome         varchar(20) NOT NULL CHECK (outcome IN ('allowed', 'denied')),
            record_ids      jsonb,
            correlation_id  varchar(64) NOT NULL,
            created_at      timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS ai_audit_logs_factory_idx
            ON ai_audit_logs (factory_id, created_at DESC);
        CREATE INDEX IF NOT EXISTS ai_audit_logs_user_idx
            ON ai_audit_logs (user_id, created_at DESC);

        DO $$
        DECLARE t text;
        BEGIN
            FOREACH t IN ARRAY ARRAY['ai_conversations','ai_messages','ai_documents','ai_document_chunks','ai_audit_logs']
            LOOP
                EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
                EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
                IF NOT EXISTS (
                    SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = t AND policyname = 'tenant_isolation'
                ) THEN
                    EXECUTE format('CREATE POLICY tenant_isolation ON %I USING (factory_id = app_factory_id()) WITH CHECK (factory_id = app_factory_id())', t);
                END IF;
            END LOOP;
        END $$;

        DO $$
        BEGIN
            IF to_regclass('public.sensor_readings') IS NOT NULL
               AND NOT EXISTS (
                   SELECT 1
                   FROM pg_inherits i
                   JOIN pg_class c ON c.oid = i.inhrelid
                   WHERE i.inhparent = 'public.sensor_readings'::regclass
                     AND pg_get_expr(c.relpartbound, c.oid) = 'DEFAULT'
               )
            THEN
                CREATE TABLE sensor_readings_default PARTITION OF sensor_readings DEFAULT;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS sensor_readings_default;
        DROP TABLE IF EXISTS ai_audit_logs, ai_document_chunks, ai_documents, ai_messages, ai_conversations CASCADE;
        DELETE FROM role_permissions
        WHERE permission_id IN (SELECT id FROM permissions WHERE code = 'ai.sensitive_data.read');
        DELETE FROM permissions WHERE code = 'ai.sensitive_data.read';
        """
    )

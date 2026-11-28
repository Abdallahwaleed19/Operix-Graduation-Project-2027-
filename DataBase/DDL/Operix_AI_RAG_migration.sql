-- =============================================================================
-- Operix AI Assistant & Hybrid RAG Migration (Development / Staging Branch)
-- Safe, idempotent DDL for:
--   1. pgvector extension
--   2. ai.sensitive_data.read permission (assigned ONLY to factory_admin)
--   3. ai_conversations, ai_messages, ai_documents, ai_document_chunks, ai_audit_logs
--   4. Row-Level Security (RLS) tenant isolation on all AI tables
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS vector;

-- 1. Seed ai.sensitive_data.read permission ONLY for factory_admin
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

-- 2. Persistent AI Conversations & Messages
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

-- 3. Semantic RAG Documents & Chunks (pgvector 1536-dim)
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

CREATE TABLE IF NOT EXISTS ai_document_chunks (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id     uuid NOT NULL REFERENCES ai_documents (id) ON DELETE CASCADE,
    factory_id      uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    chunk_index     integer NOT NULL DEFAULT 0,
    content         text NOT NULL,
    metadata        jsonb,
    embedding       vector(1536),
    classification  varchar(20) NOT NULL DEFAULT 'ordinary' CHECK (classification IN ('ordinary', 'sensitive')),
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ai_document_chunks_factory_idx
    ON ai_document_chunks (factory_id, classification);

-- 4. Administrator Sensitive-Data Audit Logs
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

-- 5. Enable Row-Level Security (RLS) on all new AI tables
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

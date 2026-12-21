-- =============================================================================
-- Operix — Complete Supabase-Ready PostgreSQL Bootstrap Script
-- Safe to run once (and idempotent on re-runs) in: Supabase Dashboard -> SQL Editor
--
-- Includes:
--   1. Required extensions: citext, vector (pgvector)
--   2. Core MVP enums, tables, indexes, and composite tenant FKs
--   3. Smart Camera Discovery & Edge Agent tables/columns (Alembic 0001-0003)
--   4. Hybrid AI RAG tables (ai_conversations, ai_messages, ai_documents,
--      ai_document_chunks, ai_audit_logs)
--   5. sensor_readings partitions for 2026-11 through 2027-12 + DEFAULT catch-all
--   6. RLS helper functions + Row-Level Security (compatible with Supabase
--      `postgres` role — NO `CREATE ROLE ... BYPASSRLS` that fails without superuser)
--   7. Seed for all 4 roles, permissions (incl. ai.sensitive_data.read), and default factory
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS citext WITH SCHEMA public;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;

-- ----------------------------------------------------------------------------- Enums
DO $$ BEGIN
    CREATE TYPE factory_status AS ENUM ('active', 'suspended');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE user_status AS ENUM ('invited', 'active', 'disabled');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE token_purpose AS ENUM ('activation', 'password_reset', 'refresh');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE camera_type AS ENUM ('cctv', 'thermal');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE sensor_type AS ENUM ('temperature');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE source_status AS ENUM ('configured', 'connecting', 'available', 'unavailable', 'recovering');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE zone_type AS ENUM ('restricted', 'ppe_required', 'monitored');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE event_type AS ENUM (
        'ppe_violation', 'fall', 'restricted_zone_intrusion', 'potential_fatigue',
        'fire', 'smoke', 'temperature_anomaly', 'source_failure'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE severity_level AS ENUM ('low', 'medium', 'high', 'critical');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE incident_state AS ENUM (
        'detected', 'classified', 'recorded', 'alert_pending',
        'alert_dispatched', 'under_review', 'resolved'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE evidence_kind AS ENUM ('snapshot', 'clip');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE alert_status AS ENUM ('pending', 'dispatched', 'failed');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE notification_channel AS ENUM ('dashboard', 'email', 'sms', 'whatsapp', 'telegram');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
ALTER TYPE notification_channel ADD VALUE IF NOT EXISTS 'email';

DO $$ BEGIN
    CREATE TYPE delivery_status AS ENUM ('queued', 'sent', 'failed', 'abandoned');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE gap_reason AS ENUM ('stream_lost', 'camera_blocked', 'poor_quality', 'other');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- ============================================================================= TENANT & ACCESS
CREATE TABLE IF NOT EXISTS factories (
    id                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name                     varchar(120) NOT NULL,
    slug                     varchar(60)  NOT NULL UNIQUE,
    status                   factory_status NOT NULL DEFAULT 'active',
    timezone                 varchar(40)  NOT NULL DEFAULT 'UTC',
    evidence_retention_days  integer      NOT NULL DEFAULT 30 CHECK (evidence_retention_days > 0),
    created_at               timestamptz  NOT NULL DEFAULT now(),
    updated_at               timestamptz  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS users (
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email                 citext       NOT NULL UNIQUE,
    password_hash         text         NOT NULL,
    full_name             varchar(120) NOT NULL,
    status                user_status  NOT NULL DEFAULT 'invited',
    is_platform_admin     boolean      NOT NULL DEFAULT false,
    failed_login_count    smallint     NOT NULL DEFAULT 0,
    locked_until          timestamptz,
    last_login_at         timestamptz,
    activated_at          timestamptz,
    password_changed_at   timestamptz  NOT NULL DEFAULT now(),
    created_at            timestamptz  NOT NULL DEFAULT now(),
    CONSTRAINT users_active_has_activation CHECK (status <> 'active' OR activated_at IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS auth_tokens (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     uuid          NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    purpose     token_purpose NOT NULL,
    token_hash  char(64)      NOT NULL UNIQUE,
    expires_at  timestamptz   NOT NULL,
    used_at     timestamptz,
    revoked_at  timestamptz,
    created_at  timestamptz   NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS auth_tokens_user_idx
    ON auth_tokens (user_id, purpose) WHERE used_at IS NULL AND revoked_at IS NULL;

CREATE TABLE IF NOT EXISTS roles (
    id    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code  varchar(40)  NOT NULL UNIQUE,
    name  varchar(80)  NOT NULL
);

CREATE TABLE IF NOT EXISTS permissions (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code         varchar(60)  NOT NULL UNIQUE,
    description  varchar(200) NOT NULL
);

CREATE TABLE IF NOT EXISTS role_permissions (
    role_id        uuid NOT NULL REFERENCES roles (id) ON DELETE CASCADE,
    permission_id  uuid NOT NULL REFERENCES permissions (id) ON DELETE CASCADE,
    PRIMARY KEY (role_id, permission_id)
);

CREATE TABLE IF NOT EXISTS factory_memberships (
    factory_id  uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    user_id     uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    role_id     uuid NOT NULL REFERENCES roles (id),
    is_active   boolean     NOT NULL DEFAULT true,
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (factory_id, user_id)
);
CREATE INDEX IF NOT EXISTS factory_memberships_user_idx ON factory_memberships (user_id);

-- ============================================================================= OPERATIONAL RESOURCES
CREATE TABLE IF NOT EXISTS departments (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    factory_id  uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    name        varchar(100) NOT NULL,
    created_at  timestamptz  NOT NULL DEFAULT now(),
    UNIQUE (factory_id, id),
    UNIQUE (factory_id, name)
);

CREATE TABLE IF NOT EXISTS cameras (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    factory_id      uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    department_id   uuid,
    name            varchar(100) NOT NULL,
    camera_type     camera_type  NOT NULL DEFAULT 'cctv',
    location_label  varchar(200),
    mac_address     varchar(17),
    current_ip      varchar(45),
    previous_ip     varchar(45),
    manufacturer    varchar(80),
    model           varchar(80),
    onvif_supported boolean      NOT NULL DEFAULT false,
    last_seen_at    timestamptz,
    stream_url_ref  text         NOT NULL,
    status          source_status NOT NULL DEFAULT 'configured',
    status_since    timestamptz   NOT NULL DEFAULT now(),
    is_active       boolean       NOT NULL DEFAULT true,
    created_at      timestamptz   NOT NULL DEFAULT now(),
    updated_at      timestamptz   NOT NULL DEFAULT now(),
    UNIQUE (factory_id, id),
    UNIQUE (factory_id, name),
    FOREIGN KEY (factory_id, department_id) REFERENCES departments (factory_id, id) ON DELETE SET NULL (department_id)
);
CREATE INDEX IF NOT EXISTS cameras_status_idx ON cameras (factory_id, status);

CREATE TABLE IF NOT EXISTS sensors (
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    factory_id           uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    department_id        uuid,
    name                 varchar(100) NOT NULL,
    sensor_type          sensor_type  NOT NULL DEFAULT 'temperature',
    unit                 varchar(8)   NOT NULL DEFAULT 'C',
    location_label       varchar(200),
    sampling_interval_s  integer      NOT NULL DEFAULT 60 CHECK (sampling_interval_s > 0),
    device_key_hash      char(64),
    status               source_status NOT NULL DEFAULT 'configured',
    status_since         timestamptz   NOT NULL DEFAULT now(),
    is_active            boolean       NOT NULL DEFAULT true,
    created_at           timestamptz   NOT NULL DEFAULT now(),
    updated_at           timestamptz   NOT NULL DEFAULT now(),
    UNIQUE (factory_id, id),
    UNIQUE (factory_id, name),
    FOREIGN KEY (factory_id, department_id) REFERENCES departments (factory_id, id) ON DELETE SET NULL (department_id)
);

CREATE TABLE IF NOT EXISTS monitoring_zones (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    factory_id     uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    camera_id      uuid NOT NULL,
    department_id  uuid,
    name           varchar(100) NOT NULL,
    zone_type      zone_type    NOT NULL,
    polygon        jsonb        NOT NULL,
    version        integer      NOT NULL DEFAULT 1,
    is_active      boolean      NOT NULL DEFAULT true,
    created_at     timestamptz  NOT NULL DEFAULT now(),
    updated_at     timestamptz  NOT NULL DEFAULT now(),
    UNIQUE (factory_id, id),
    CHECK (jsonb_typeof(polygon) = 'array' AND jsonb_array_length(polygon) >= 3),
    FOREIGN KEY (factory_id, camera_id)     REFERENCES cameras (factory_id, id) ON DELETE CASCADE,
    FOREIGN KEY (factory_id, department_id) REFERENCES departments (factory_id, id) ON DELETE SET NULL (department_id)
);
CREATE INDEX IF NOT EXISTS monitoring_zones_camera_idx
    ON monitoring_zones (factory_id, camera_id) WHERE is_active;

CREATE TABLE IF NOT EXISTS safety_rules (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    factory_id       uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    name             varchar(120) NOT NULL,
    event_type       event_type     NOT NULL,
    severity         severity_level NOT NULL,
    zone_id          uuid,
    department_id    uuid,
    sensor_id        uuid,
    min_confidence   real          CHECK (min_confidence BETWEEN 0 AND 1),
    min_duration_s   integer       CHECK (min_duration_s >= 0),
    threshold_value  numeric(8,3),
    notify           boolean       NOT NULL DEFAULT true,
    is_enabled       boolean       NOT NULL DEFAULT true,
    version          integer       NOT NULL DEFAULT 1,
    created_at       timestamptz   NOT NULL DEFAULT now(),
    updated_at       timestamptz   NOT NULL DEFAULT now(),
    UNIQUE (factory_id, id),
    CHECK (num_nonnulls(zone_id, department_id, sensor_id) <= 1),
    FOREIGN KEY (factory_id, zone_id)       REFERENCES monitoring_zones (factory_id, id) ON DELETE CASCADE,
    FOREIGN KEY (factory_id, department_id) REFERENCES departments (factory_id, id)      ON DELETE CASCADE,
    FOREIGN KEY (factory_id, sensor_id)     REFERENCES sensors (factory_id, id)          ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS unobserved_gaps (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    factory_id  uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    camera_id   uuid NOT NULL,
    started_at  timestamptz NOT NULL,
    ended_at    timestamptz,
    reason      gap_reason  NOT NULL DEFAULT 'stream_lost',
    created_at  timestamptz NOT NULL DEFAULT now(),
    CHECK (ended_at IS NULL OR ended_at >= started_at),
    FOREIGN KEY (factory_id, camera_id) REFERENCES cameras (factory_id, id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS unobserved_gaps_camera_idx
    ON unobserved_gaps (factory_id, camera_id, started_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS unobserved_gaps_one_open
    ON unobserved_gaps (camera_id) WHERE ended_at IS NULL;

-- ============================================================================= SENSOR MEASUREMENTS
CREATE TABLE IF NOT EXISTS sensor_readings (
    sensor_id    uuid        NOT NULL,
    recorded_at  timestamptz NOT NULL,
    factory_id   uuid        NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    value        numeric(8,3) NOT NULL,
    ingested_at  timestamptz  NOT NULL DEFAULT now(),
    PRIMARY KEY (sensor_id, recorded_at),
    FOREIGN KEY (factory_id, sensor_id) REFERENCES sensors (factory_id, id) ON DELETE CASCADE
) PARTITION BY RANGE (recorded_at);

CREATE TABLE IF NOT EXISTS sensor_readings_2026_11 PARTITION OF sensor_readings FOR VALUES FROM ('2026-11-01') TO ('2026-12-01');
CREATE TABLE IF NOT EXISTS sensor_readings_2026_12 PARTITION OF sensor_readings FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');
CREATE TABLE IF NOT EXISTS sensor_readings_2027_01 PARTITION OF sensor_readings FOR VALUES FROM ('2027-01-01') TO ('2027-02-01');
CREATE TABLE IF NOT EXISTS sensor_readings_2027_02 PARTITION OF sensor_readings FOR VALUES FROM ('2027-02-01') TO ('2027-03-01');
CREATE TABLE IF NOT EXISTS sensor_readings_2027_03 PARTITION OF sensor_readings FOR VALUES FROM ('2027-03-01') TO ('2027-04-01');
CREATE TABLE IF NOT EXISTS sensor_readings_2027_04 PARTITION OF sensor_readings FOR VALUES FROM ('2027-04-01') TO ('2027-05-01');
CREATE TABLE IF NOT EXISTS sensor_readings_2027_05 PARTITION OF sensor_readings FOR VALUES FROM ('2027-05-01') TO ('2027-06-01');
CREATE TABLE IF NOT EXISTS sensor_readings_2027_06 PARTITION OF sensor_readings FOR VALUES FROM ('2027-06-01') TO ('2027-07-01');
CREATE TABLE IF NOT EXISTS sensor_readings_2027_07 PARTITION OF sensor_readings FOR VALUES FROM ('2027-07-01') TO ('2027-08-01');
CREATE TABLE IF NOT EXISTS sensor_readings_2027_08 PARTITION OF sensor_readings FOR VALUES FROM ('2027-08-01') TO ('2027-09-01');
CREATE TABLE IF NOT EXISTS sensor_readings_2027_09 PARTITION OF sensor_readings FOR VALUES FROM ('2027-09-01') TO ('2027-10-01');
CREATE TABLE IF NOT EXISTS sensor_readings_2027_10 PARTITION OF sensor_readings FOR VALUES FROM ('2027-10-01') TO ('2027-11-01');
CREATE TABLE IF NOT EXISTS sensor_readings_2027_11 PARTITION OF sensor_readings FOR VALUES FROM ('2027-11-01') TO ('2027-12-01');
CREATE TABLE IF NOT EXISTS sensor_readings_2027_12 PARTITION OF sensor_readings FOR VALUES FROM ('2027-12-01') TO ('2028-01-01');
CREATE TABLE IF NOT EXISTS sensor_readings_default PARTITION OF sensor_readings DEFAULT;

-- ============================================================================= INCIDENTS & EVENTS
CREATE TABLE IF NOT EXISTS incidents (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    factory_id      uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    incident_type   event_type     NOT NULL,
    severity        severity_level NOT NULL,
    state           incident_state NOT NULL DEFAULT 'detected',
    opened_at       timestamptz    NOT NULL DEFAULT now(),
    last_event_at   timestamptz    NOT NULL DEFAULT now(),
    reviewed_by     uuid,
    reviewed_at     timestamptz,
    resolved_by     uuid,
    resolved_at     timestamptz,
    resolution_note text,
    updated_at      timestamptz    NOT NULL DEFAULT now(),
    UNIQUE (factory_id, id),
    CHECK (state <> 'resolved' OR resolved_at IS NOT NULL),
    FOREIGN KEY (factory_id, reviewed_by) REFERENCES factory_memberships (factory_id, user_id) ON DELETE SET NULL (reviewed_by),
    FOREIGN KEY (factory_id, resolved_by) REFERENCES factory_memberships (factory_id, user_id) ON DELETE SET NULL (resolved_by)
);
CREATE INDEX IF NOT EXISTS incidents_open_idx
    ON incidents (factory_id, state, opened_at DESC) WHERE state <> 'resolved';
CREATE INDEX IF NOT EXISTS incidents_time_idx ON incidents (factory_id, opened_at DESC);

CREATE TABLE IF NOT EXISTS events (
    id           uuid PRIMARY KEY,
    factory_id   uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    event_type   event_type NOT NULL,
    camera_id    uuid,
    zone_id      uuid,
    rule_id      uuid,
    sensor_id    uuid,
    incident_id  uuid,
    detected_at  timestamptz NOT NULL,
    ingested_at  timestamptz NOT NULL DEFAULT now(),
    confidence   real CHECK (confidence BETWEEN 0 AND 1),
    track_ref    integer,
    bbox_x       real CHECK (bbox_x BETWEEN 0 AND 1),
    bbox_y       real CHECK (bbox_y BETWEEN 0 AND 1),
    bbox_w       real CHECK (bbox_w BETWEEN 0 AND 1),
    bbox_h       real CHECK (bbox_h BETWEEN 0 AND 1),
    details      jsonb,
    UNIQUE (factory_id, id),
    CHECK (num_nonnulls(camera_id, sensor_id) = 1),
    FOREIGN KEY (factory_id, camera_id)   REFERENCES cameras (factory_id, id)          ON DELETE CASCADE,
    FOREIGN KEY (factory_id, zone_id)     REFERENCES monitoring_zones (factory_id, id) ON DELETE SET NULL (zone_id),
    FOREIGN KEY (factory_id, rule_id)     REFERENCES safety_rules (factory_id, id)     ON DELETE SET NULL (rule_id),
    FOREIGN KEY (factory_id, sensor_id)   REFERENCES sensors (factory_id, id)          ON DELETE CASCADE,
    FOREIGN KEY (factory_id, incident_id) REFERENCES incidents (factory_id, id)        ON DELETE SET NULL (incident_id)
);
CREATE INDEX IF NOT EXISTS events_time_idx     ON events (factory_id, detected_at DESC);
CREATE INDEX IF NOT EXISTS events_type_idx     ON events (factory_id, event_type, detected_at DESC);
CREATE INDEX IF NOT EXISTS events_camera_idx   ON events (factory_id, camera_id, detected_at DESC) WHERE camera_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS events_incident_idx ON events (factory_id, incident_id) WHERE incident_id IS NOT NULL;

-- ============================================================================= EVIDENCE
CREATE TABLE IF NOT EXISTS evidence_files (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    factory_id    uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    event_id      uuid NOT NULL,
    kind          evidence_kind NOT NULL,
    storage_key   text          NOT NULL UNIQUE,
    content_type  varchar(60)   NOT NULL,
    size_bytes    bigint        NOT NULL CHECK (size_bytes > 0),
    sha256        char(64),
    duration_s    numeric(6,2),
    captured_at   timestamptz   NOT NULL,
    expires_at    timestamptz,
    purged_at     timestamptz,
    created_at    timestamptz   NOT NULL DEFAULT now(),
    CHECK (kind = 'snapshot' OR duration_s IS NOT NULL),
    CHECK (storage_key LIKE 'f/' || factory_id::text || '/%'),
    FOREIGN KEY (factory_id, event_id) REFERENCES events (factory_id, id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS evidence_event_idx  ON evidence_files (factory_id, event_id);
CREATE INDEX IF NOT EXISTS evidence_expiry_idx ON evidence_files (expires_at) WHERE purged_at IS NULL AND expires_at IS NOT NULL;

-- ============================================================================= ALERTS & NOTIFICATIONS
CREATE TABLE IF NOT EXISTS alerts (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    factory_id      uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    incident_id     uuid NOT NULL,
    severity        severity_level NOT NULL,
    message         text           NOT NULL,
    status          alert_status   NOT NULL DEFAULT 'pending',
    created_at      timestamptz    NOT NULL DEFAULT now(),
    dispatched_at   timestamptz,
    read_at         timestamptz,
    read_by         uuid,
    acknowledged_at timestamptz,
    acknowledged_by uuid,
    resolved_at     timestamptz,
    resolved_by     uuid,
    resolution_note text,
    UNIQUE (factory_id, id),
    FOREIGN KEY (factory_id, incident_id) REFERENCES incidents (factory_id, id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS alerts_time_idx     ON alerts (factory_id, created_at DESC);
CREATE INDEX IF NOT EXISTS alerts_incident_idx ON alerts (factory_id, incident_id);
CREATE INDEX IF NOT EXISTS alerts_unread_idx   ON alerts (factory_id, created_at DESC) WHERE read_at IS NULL;

CREATE TABLE IF NOT EXISTS notification_targets (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    factory_id    uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    label         varchar(100) NOT NULL,
    channel       notification_channel NOT NULL,
    address       varchar(255) NOT NULL,
    min_severity  severity_level NOT NULL DEFAULT 'high',
    is_enabled    boolean        NOT NULL DEFAULT true,
    created_at    timestamptz    NOT NULL DEFAULT now(),
    UNIQUE (factory_id, id)
);

CREATE TABLE IF NOT EXISTS alert_deliveries (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    factory_id       uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    alert_id         uuid NOT NULL,
    target_id        uuid,
    channel          notification_channel NOT NULL,
    status           delivery_status NOT NULL DEFAULT 'queued',
    attempt_count    smallint        NOT NULL DEFAULT 0,
    last_attempt_at  timestamptz,
    sent_at          timestamptz,
    provider_ref     varchar(120),
    error_detail     text,
    created_at       timestamptz     NOT NULL DEFAULT now(),
    FOREIGN KEY (factory_id, alert_id)  REFERENCES alerts (factory_id, id) ON DELETE CASCADE,
    FOREIGN KEY (factory_id, target_id) REFERENCES notification_targets (factory_id, id) ON DELETE SET NULL (target_id)
);
CREATE INDEX IF NOT EXISTS alert_deliveries_alert_idx ON alert_deliveries (factory_id, alert_id);
CREATE INDEX IF NOT EXISTS alert_deliveries_retry_idx
    ON alert_deliveries (status, last_attempt_at) WHERE status IN ('queued', 'failed');

-- ============================================================================= EDGE AGENTS & CAMERA DISCOVERY (Migrations 0001-0003)
CREATE TABLE IF NOT EXISTS edge_agents (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    factory_id        uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    name              varchar(100) NOT NULL,
    agent_key_hash    varchar(64) NOT NULL,
    status            varchar(24) NOT NULL DEFAULT 'pending',
    version           varchar(32),
    hostname          varchar(120),
    network_cidrs     jsonb,
    last_heartbeat_at timestamptz,
    is_active         boolean NOT NULL DEFAULT true,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_edge_agent_factory_id UNIQUE (factory_id, id),
    CONSTRAINT uq_edge_agent_factory_name UNIQUE (factory_id, name)
);
CREATE INDEX IF NOT EXISTS edge_agents_factory_status_idx ON edge_agents (factory_id, status);

CREATE TABLE IF NOT EXISTS camera_discovery_sessions (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    factory_id    uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    agent_id      uuid REFERENCES edge_agents (id) ON DELETE SET NULL,
    requested_by  uuid REFERENCES users (id) ON DELETE SET NULL,
    status        varchar(24) NOT NULL DEFAULT 'pending',
    target_cidrs  jsonb,
    error_message text,
    created_at    timestamptz NOT NULL DEFAULT now(),
    completed_at  timestamptz
);
CREATE INDEX IF NOT EXISTS discovery_sessions_factory_status_idx
    ON camera_discovery_sessions (factory_id, status);

CREATE TABLE IF NOT EXISTS discovered_cameras (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    factory_id        uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
    session_id        uuid NOT NULL REFERENCES camera_discovery_sessions (id) ON DELETE CASCADE,
    matched_camera_id uuid,
    mac_address       varchar(17),
    mac_confidence    varchar(16) NOT NULL DEFAULT 'unknown',
    ip_address        varchar(45) NOT NULL,
    manufacturer      varchar(80),
    model             varchar(80),
    onvif_supported   boolean NOT NULL DEFAULT false,
    rtsp_available    boolean NOT NULL DEFAULT false,
    rtsp_urls         jsonb,
    match_status      varchar(24) NOT NULL DEFAULT 'discovered',
    conflict_reason   text,
    confirmed_by      uuid REFERENCES users (id) ON DELETE SET NULL,
    confirmed_at      timestamptz,
    created_at        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT fk_discovered_matched_camera
        FOREIGN KEY (factory_id, matched_camera_id)
        REFERENCES cameras (factory_id, id) ON DELETE SET NULL (matched_camera_id)
);
CREATE INDEX IF NOT EXISTS discovered_cameras_session_idx
    ON discovered_cameras (factory_id, session_id);

CREATE TABLE IF NOT EXISTS edge_pairing_requests (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    pairing_code        varchar(16) NOT NULL UNIQUE,
    pairing_secret_hash varchar(64) NOT NULL,
    hostname            varchar(120),
    version             varchar(32),
    network_cidrs       jsonb,
    status              varchar(24) NOT NULL DEFAULT 'pending',
    factory_id          uuid,
    agent_id            uuid,
    issued_agent_key    text,
    expires_at          timestamptz NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS edge_pairing_code_idx ON edge_pairing_requests (pairing_code);

-- ============================================================================= HYBRID AI RAG & PERSISTENT CHAT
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

-- ============================================================================= GENERAL AUDIT LOGS (Migration 0006)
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

-- ============================================================================= HELPER FUNCTIONS & RLS
CREATE OR REPLACE FUNCTION public.app_factory_id() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT NULLIF(current_setting('app.factory_id', true), '')::uuid $$;

CREATE OR REPLACE FUNCTION public.app_user_id() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT NULLIF(current_setting('app.user_id', true), '')::uuid $$;

-- Supabase-safe SECURITY DEFINER function owned by the executing role (postgres),
-- avoiding CREATE ROLE ... BYPASSRLS which Supabase disallows for non-superusers.
CREATE OR REPLACE FUNCTION public.authenticate_edge_agent(
    p_agent_id uuid,
    p_key_hash varchar(64)
)
RETURNS uuid
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
    SELECT factory_id
    FROM public.edge_agents
    WHERE id = p_agent_id
      AND agent_key_hash = p_key_hash
      AND is_active = true
    LIMIT 1;
$$;
REVOKE ALL ON FUNCTION public.authenticate_edge_agent(uuid, varchar) FROM PUBLIC;

DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'departments','cameras','sensors','monitoring_zones','safety_rules','unobserved_gaps',
        'sensor_readings','incidents','events','evidence_files','alerts','notification_targets',
        'alert_deliveries','edge_agents','camera_discovery_sessions','discovered_cameras',
        'ai_conversations','ai_messages','ai_documents','ai_document_chunks','ai_audit_logs',
        'audit_logs'
    ]
    LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY', t);
        IF NOT EXISTS (
            SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = t AND policyname = 'tenant_isolation'
        ) THEN
            EXECUTE format(
                'CREATE POLICY tenant_isolation ON public.%I USING (factory_id = public.app_factory_id()) WITH CHECK (factory_id = public.app_factory_id())',
                t
            );
        END IF;
    END LOOP;
END $$;

ALTER TABLE public.factories ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.factories FORCE ROW LEVEL SECURITY;
DO $$ BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'factories' AND policyname = 'tenant_isolation'
    ) THEN
        CREATE POLICY tenant_isolation ON public.factories
            USING (id = public.app_factory_id()) WITH CHECK (id = public.app_factory_id());
    END IF;
END $$;

ALTER TABLE public.factory_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.factory_memberships FORCE ROW LEVEL SECURITY;
DO $$ BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'factory_memberships' AND policyname = 'membership_read'
    ) THEN
        CREATE POLICY membership_read ON public.factory_memberships FOR SELECT
            USING (factory_id = public.app_factory_id() OR user_id = public.app_user_id());
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'factory_memberships' AND policyname = 'membership_write'
    ) THEN
        CREATE POLICY membership_write ON public.factory_memberships FOR ALL
            USING (factory_id = public.app_factory_id()) WITH CHECK (factory_id = public.app_factory_id());
    END IF;
END $$;

-- ============================================================================= SEED ROLES, PERMISSIONS & DEFAULT FACTORY
INSERT INTO public.roles (code, name) VALUES
    ('factory_admin',     'System Administrator'),
    ('factory_manager',   'Factory Manager'),
    ('safety_supervisor', 'Safety Supervisor'),
    ('viewer',            'Viewer')
ON CONFLICT (code) DO NOTHING;

INSERT INTO public.permissions (code, description) VALUES
    ('users.manage',           'Create and manage users and memberships of the factory'),
    ('resources.manage',       'Manage departments, cameras, sensors and zones'),
    ('rules.manage',           'Manage safety rules and notification targets'),
    ('events.view',            'View events'),
    ('incidents.view',         'View incidents and alerts'),
    ('incidents.review',       'Review and resolve incidents'),
    ('evidence.view',          'View evidence files'),
    ('analytics.view',         'View dashboards and statistics'),
    ('ai.sensitive_data.read', 'Read administrator-only sensitive factory, employee, and restricted investigation data via AI assistant')
ON CONFLICT (code) DO NOTHING;

INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles r
JOIN public.permissions p ON
    (r.code = 'factory_admin'     AND p.code IN ('users.manage','resources.manage','rules.manage','events.view','incidents.view','analytics.view','ai.sensitive_data.read'))
 OR (r.code = 'factory_manager'   AND p.code IN ('events.view','incidents.view','evidence.view','analytics.view'))
 OR (r.code = 'safety_supervisor' AND p.code IN ('events.view','incidents.view','incidents.review','evidence.view'))
ON CONFLICT DO NOTHING;

-- Default factory matching DEFAULT_FACTORY_ID in Backend/app/core/config.py
INSERT INTO public.factories (id, name, slug, status, timezone, evidence_retention_days)
VALUES (
    'aaaaaaaa-0001-0001-0001-000000000001',
    'Plant 1 · Menoufia',
    'plant-1',
    'active',
    'Africa/Cairo',
    30
)
ON CONFLICT (slug) DO NOTHING;

-- ============================================================================= PHASE 5: LEAST-PRIVILEGE ROLE & PRIVILEGE HARDENING
-- Password is NEVER stored in SQL or Git. Provision login credentials separately
-- via an authorized secret manager and ALTER ROLE operix_app WITH LOGIN PASSWORD ...
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'operix_app') THEN
        CREATE ROLE operix_app WITH
            NOLOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOREPLICATION
            NOINHERIT
            NOBYPASSRLS;
    ELSE
        ALTER ROLE operix_app WITH
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOREPLICATION
            NOINHERIT
            NOBYPASSRLS;
    END IF;
END $$;

DO $$
BEGIN
    IF NOT has_schema_privilege('operix_app', 'public', 'USAGE') THEN
        EXECUTE 'GRANT USAGE ON SCHEMA public TO operix_app';
    END IF;
    IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'extensions')
       AND NOT has_schema_privilege('operix_app', 'extensions', 'USAGE') THEN
        EXECUTE 'GRANT USAGE ON SCHEMA extensions TO operix_app';
    END IF;
END $$;

DO $$
DECLARE
    tbl text;
BEGIN
    FOR tbl IN
        SELECT tablename
        FROM pg_tables
        WHERE schemaname = 'public'
    LOOP
        EXECUTE format('REVOKE ALL PRIVILEGES ON TABLE public.%I FROM PUBLIC, anon, authenticated, operix_app', tbl);
    END LOOP;
END $$;

-- Read-only RBAC catalog tables
GRANT SELECT ON TABLE
    public.roles,
    public.permissions,
    public.role_permissions
TO operix_app;

-- Append-only security audit tables
GRANT SELECT, INSERT ON TABLE
    public.audit_logs,
    public.ai_audit_logs
TO operix_app;

-- Factories (no runtime DELETE)
GRANT SELECT, INSERT, UPDATE ON TABLE
    public.factories
TO operix_app;

-- Operational, auth, incident, edge, and AI tables (DML only; zero TRUNCATE/REFERENCES/TRIGGER/DDL)
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    public.users,
    public.auth_tokens,
    public.factory_memberships,
    public.departments,
    public.cameras,
    public.sensors,
    public.monitoring_zones,
    public.safety_rules,
    public.unobserved_gaps,
    public.sensor_readings,
    public.sensor_readings_default,
    public.incidents,
    public.events,
    public.evidence_files,
    public.alerts,
    public.notification_targets,
    public.alert_deliveries,
    public.edge_agents,
    public.camera_discovery_sessions,
    public.discovered_cameras,
    public.edge_pairing_requests,
    public.ai_conversations,
    public.ai_messages,
    public.ai_documents,
    public.ai_document_chunks
TO operix_app;

-- Lock down Operix functions and grant EXECUTE to operix_app
REVOKE ALL ON FUNCTION public.app_factory_id() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.app_factory_id() TO operix_app;

REVOKE ALL ON FUNCTION public.app_user_id() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.app_user_id() TO operix_app;

REVOKE ALL ON FUNCTION public.authenticate_edge_agent(uuid, varchar) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.authenticate_edge_agent(uuid, varchar) TO operix_app;

-- Prevent future auto-grants from postgres to PUBLIC, anon, authenticated in public
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    REVOKE ALL ON TABLES FROM PUBLIC, anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    REVOKE ALL ON SEQUENCES FROM PUBLIC, anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    REVOKE ALL ON FUNCTIONS FROM PUBLIC, anon, authenticated;

-- Enforce RLS + FORCE RLS on all sensor_readings child partitions (including sensor_readings_default)
DO $$
DECLARE
    part text;
BEGIN
    FOR part IN
        SELECT c.relname
        FROM pg_inherits i
        JOIN pg_class c ON c.oid = i.inhrelid
        JOIN pg_class p ON p.oid = i.inhparent
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND p.relname = 'sensor_readings'
    LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', part);
        EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY', part);
        IF NOT EXISTS (
            SELECT 1 FROM pg_policies
            WHERE schemaname = 'public' AND tablename = part AND policyname = 'tenant_isolation'
        ) THEN
            EXECUTE format(
                'CREATE POLICY tenant_isolation ON public.%I USING (factory_id = public.app_factory_id()) WITH CHECK (factory_id = public.app_factory_id())',
                part
            );
        END IF;
        EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.%I TO operix_app', part);
    END LOOP;
END $$;

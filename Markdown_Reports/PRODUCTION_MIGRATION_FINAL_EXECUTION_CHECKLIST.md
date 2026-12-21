# OPERIX — PRODUCTION MIGRATION FINAL EXECUTION CHECKLIST (`PRODUCTION_MIGRATION_FINAL_EXECUTION_CHECKLIST.md`)

**Review Date:** 2026-12-21  
**Target Production Database:** Supabase `hdcgraztoedwdtcsmoem` (PostgreSQL `17.12`, `server_version_num = 170012`)  
**Pending Migrations:** `0005_fix_discovered_camera_fk` → `0006_alerts_lifecycle_audit`  
**Local Release Commit:** `6b9fc2c30aedb9bada6191a892ede2c08ca55053` (`main`)  
**Remote `origin/main` (Verified):** `f2f3b9adb2d8aa5d3830d0cc15a9fe90ba287d63`  
**Execution Mode of This Review:** **STRICTLY READ-ONLY** (no SQL executed, no Supabase mutations, no GitHub variable changes, no push, no deploy)

---

## Final Verdict

**`APPROVED FOR AUTHORIZED EXECUTION`**

Every SQL statement in Stages 1A, 1B, 2, 3, and Post-Stamp Verification below has been independently reviewed line-by-line against:
- Original Alembic `0005_fix_discovered_camera_fk.py` and `0006_alerts_lifecycle_and_audit_logs.py`
- SQLAlchemy ORM models (`Alert`, `AuditLog`, `DiscoveredCamera`, `NotificationChannel`)
- Live PostgreSQL `17.12` catalog & row-compatibility snapshot of `hdcgraztoedwdtcsmoem` (`hdcgraztoedwdtcsmoem_premigration_snapshot_20261221.json`)

This final checklist resolves **all** SQL and security findings from `PRODUCTION_MIGRATION_SAFETY_REVIEW.md`, including:
1. Splitting `alembic_version` stamping out of Stage 1B into a guarded **Stage 3** executed **only** after Stage 2 verification passes 100%, with an explicit guard that aborts if an unexpected revision is found.
2. Explicitly executing `REVOKE ALL ... FROM PUBLIC, anon, authenticated;` on **both** newly created tables (`public.audit_logs` in Stage 1B and `public.alembic_version` in Stage 3) + enabling RLS on `public.alembic_version`, eliminating Supabase default auto-grant `TRUNCATE`/DML exposure.
3. Expanding Stage 2 read-only verification to assert exact column types, nullability, FK definitions, index definitions (`DESC` + `WHERE read_at IS NULL`), RLS policy predicates, and zero exposed `anon`/`authenticated`/`PUBLIC` privileges.

---

## 1. Line-by-Line Review Against Original Alembic Migrations

| Check Area | Original Alembic (`0005` / `0006`) | Approved Execution SQL | Verdict |
|---|---|---|---|
| **Stage 1A Enum (`0006`)** | `ALTER TYPE notification_channel ADD VALUE IF NOT EXISTS 'email'` | `ALTER TYPE public.notification_channel ADD VALUE IF NOT EXISTS 'email';` (autocommit, schema-qualified, idempotent, preserves existing `dashboard,sms,whatsapp,telegram` labels) | **PASS** |
| **Stage 1B FK (`0005`)** | Drop & re-add `fk_discovered_matched_camera` on `discovered_cameras (factory_id, matched_camera_id) REFERENCES cameras (factory_id, id) ON DELETE SET NULL (matched_camera_id)` | Exact match, schema-qualified `public.`, supported on live PG `17.12`, `0` orphan rows confirmed | **PASS** |
| **Stage 1B `alerts` Columns (`0006`)** | 7 nullable columns: `read_at timestamptz`, `read_by uuid`, `acknowledged_at timestamptz`, `acknowledged_by uuid`, `resolved_at timestamptz`, `resolved_by uuid`, `resolution_note text` | Exact 1-to-1 match with `0006` and `backend/app/models/incidents.py:390-396`; `ADD COLUMN IF NOT EXISTS`; `0` existing rows in `alerts` | **PASS** |
| **Stage 1B `alerts_unread_idx` (`0006`)** | `CREATE INDEX IF NOT EXISTS alerts_unread_idx ON alerts (factory_id, created_at DESC) WHERE read_at IS NULL` | Exact match, schema-qualified `public.` | **PASS** |
| **Stage 1B `audit_logs` Table & Indexes (`0006`)** | 11 columns (`id uuid PK DEFAULT gen_random_uuid()`, `factory_id uuid NOT NULL REFERENCES factories(id) ON DELETE CASCADE`, `actor_user_id uuid REFERENCES users(id) ON DELETE SET NULL`, `actor_role varchar(40)`, `action varchar(80) NOT NULL`, `resource_type varchar(60) NOT NULL`, `resource_id varchar(120)`, `outcome varchar(20) NOT NULL DEFAULT 'success'`, `details jsonb`, `ip_address varchar(64)`, `created_at timestamptz NOT NULL DEFAULT now()`) + `audit_logs_factory_time_idx (factory_id, created_at DESC)` + `audit_logs_resource_idx (factory_id, resource_type, resource_id)` | Exact 1-to-1 match with `0006` and `backend/app/models/audit.py:19-50`. **No sequences created** (UUID PK via `gen_random_uuid()`). | **PASS** |
| **Stage 1B `audit_logs` RLS & `FORCE RLS` (`0006`)** | `ENABLE ROW LEVEL SECURITY`, `FORCE ROW LEVEL SECURITY`, idempotent `CREATE POLICY tenant_isolation ON audit_logs USING (factory_id = app_factory_id()) WITH CHECK (factory_id = app_factory_id())` | Exact match, schema-qualified `public.app_factory_id()` (live-verified present in `public`) | **PASS** |
| **Stage 1B Privilege Hardening (Supabase Safety Addition)** | Not in Alembic file (stock PG has no auto-grants) | `REVOKE ALL ON TABLE public.audit_logs FROM PUBLIC, anon, authenticated;` inside Stage 1B transaction — prevents Supabase auto-grants (`TRUNCATE`/DML) without touching existing tables | **PASS (HARDENED)** |
| **Stage 3 Alembic Stamp (Guarded)** | Alembic runner updates `alembic_version` post-upgrade | Separate transaction executed **only** after Stage 2 passes 100%; aborts via `RAISE EXCEPTION` if an unexpected revision exists; revokes `PUBLIC, anon, authenticated` & enables RLS on `public.alembic_version` | **PASS (HARDENED)** |

---

## 2. Approved SQL for Each Stage (Execute ONLY Upon Explicit Owner Authorization)

### Stage 1A — Enum Extension (Run Alone — Autocommit, Outside `BEGIN ... COMMIT`)
**Dependency:** None. Safe to retry (`IF NOT EXISTS`). Does not alter or reorder existing labels (`dashboard`, `sms`, `whatsapp`, `telegram`).

```sql
ALTER TYPE public.notification_channel ADD VALUE IF NOT EXISTS 'email';
```

---

### Stage 1B — Migrations `0005` + `0006` + `audit_logs` Privilege Revocation (Single Atomic Transaction)
**Dependency:** Stage 1A completed without error. Strictly additive/non-destructive. If any statement fails, PostgreSQL rolls back the entire transaction cleanly.

```sql
BEGIN;

-- 1. Migration 0005: Fix composite FK to column-scoped ON DELETE SET NULL (matched_camera_id)
ALTER TABLE public.discovered_cameras
    DROP CONSTRAINT IF EXISTS fk_discovered_matched_camera;
ALTER TABLE public.discovered_cameras
    ADD CONSTRAINT fk_discovered_matched_camera
    FOREIGN KEY (factory_id, matched_camera_id)
    REFERENCES public.cameras (factory_id, id)
    ON DELETE SET NULL (matched_camera_id);

-- 2. Migration 0006: Add 7 nullable alert read/unread & lifecycle columns
ALTER TABLE public.alerts
    ADD COLUMN IF NOT EXISTS read_at timestamptz,
    ADD COLUMN IF NOT EXISTS read_by uuid,
    ADD COLUMN IF NOT EXISTS acknowledged_at timestamptz,
    ADD COLUMN IF NOT EXISTS acknowledged_by uuid,
    ADD COLUMN IF NOT EXISTS resolved_at timestamptz,
    ADD COLUMN IF NOT EXISTS resolved_by uuid,
    ADD COLUMN IF NOT EXISTS resolution_note text;

-- 3. Migration 0006: Add partial unread index on alerts
CREATE INDEX IF NOT EXISTS alerts_unread_idx
    ON public.alerts (factory_id, created_at DESC)
    WHERE read_at IS NULL;

-- 4. Migration 0006: Create tenant-scoped general audit_logs table (UUID PK, zero sequences)
CREATE TABLE IF NOT EXISTS public.audit_logs (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    factory_id      uuid NOT NULL REFERENCES public.factories (id) ON DELETE CASCADE,
    actor_user_id   uuid REFERENCES public.users (id) ON DELETE SET NULL,
    actor_role      varchar(40),
    action          varchar(80) NOT NULL,
    resource_type   varchar(60) NOT NULL,
    resource_id     varchar(120),
    outcome         varchar(20) NOT NULL DEFAULT 'success',
    details         jsonb,
    ip_address      varchar(64),
    created_at      timestamptz NOT NULL DEFAULT now()
);

-- 5. Migration 0006: Create audit_logs query indexes
CREATE INDEX IF NOT EXISTS audit_logs_factory_time_idx
    ON public.audit_logs (factory_id, created_at DESC);
CREATE INDEX IF NOT EXISTS audit_logs_resource_idx
    ON public.audit_logs (factory_id, resource_type, resource_id);

-- 6. Migration 0006: Enable & force RLS + tenant_isolation policy on audit_logs
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs FORCE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'audit_logs' AND policyname = 'tenant_isolation'
    ) THEN
        CREATE POLICY tenant_isolation ON public.audit_logs
            USING (factory_id = public.app_factory_id())
            WITH CHECK (factory_id = public.app_factory_id());
    END IF;
END $$;

-- 7. Security hardening: revoke Supabase auto-granted privileges (incl. TRUNCATE) from PUBLIC/anon/authenticated
REVOKE ALL ON TABLE public.audit_logs FROM PUBLIC, anon, authenticated;

COMMIT;
```

---

### Stage 2 — Independent Read-Only Post-Migration Verification Queries (MANDATORY GATE BEFORE STAGE 3)
**Dependency:** Stage 1B committed cleanly. **ALL assertions in Queries 2A, 2B, and 2C MUST match expected results before Stage 3 is executed.**

#### Query 2A — Schema, Column Types/Nullability, Enum, FKs, Indexes, RLS & Policy Predicates
```sql
SELECT
  EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = 'audit_logs') AS has_audit_logs,
  (SELECT string_agg(column_name || ':' || data_type || ':null=' || is_nullable, ',' ORDER BY column_name)
   FROM information_schema.columns
   WHERE table_schema = 'public' AND table_name = 'alerts'
     AND column_name IN ('read_at','read_by','acknowledged_at','acknowledged_by','resolved_at','resolved_by','resolution_note')) AS alerts_0006_cols_typed,
  (SELECT string_agg(column_name || ':' || data_type || ':null=' || is_nullable, ',' ORDER BY ordinal_position)
   FROM information_schema.columns
   WHERE table_schema = 'public' AND table_name = 'audit_logs') AS audit_logs_cols_typed,
  (SELECT string_agg(e.enumlabel, ',' ORDER BY e.enumsortorder)
   FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid JOIN pg_namespace n ON n.oid = t.typnamespace
   WHERE n.nspname = 'public' AND t.typname = 'notification_channel') AS notification_channel_values,
  (SELECT pg_get_constraintdef(oid)
   FROM pg_constraint
   WHERE conrelid = 'public.discovered_cameras'::regclass
     AND conname = 'fk_discovered_matched_camera') AS fk_0005_def,
  (SELECT string_agg(conname || ':' || pg_get_constraintdef(oid), ' || ' ORDER BY conname)
   FROM pg_constraint
   WHERE conrelid = 'public.audit_logs'::regclass AND contype = 'f') AS audit_logs_fks,
  (SELECT string_agg(indexname || '=' || indexdef, ' || ' ORDER BY indexname)
   FROM pg_indexes
   WHERE schemaname = 'public'
     AND indexname IN ('alerts_unread_idx','audit_logs_factory_time_idx','audit_logs_resource_idx')) AS new_index_defs,
  (SELECT relrowsecurity FROM pg_class WHERE relname = 'audit_logs' AND relnamespace = 'public'::regnamespace) AS audit_logs_rls_enabled,
  (SELECT relforcerowsecurity FROM pg_class WHERE relname = 'audit_logs' AND relnamespace = 'public'::regnamespace) AS audit_logs_rls_forced,
  (SELECT string_agg(policyname || '|USING:' || qual || '|CHECK:' || with_check, ' || ')
   FROM pg_policies
   WHERE schemaname = 'public' AND tablename = 'audit_logs') AS audit_logs_policies;
```

**Expected Query 2A Results:**
- `has_audit_logs`: `true`
- `alerts_0006_cols_typed`: `acknowledged_at:timestamp with time zone:null=YES,acknowledged_by:uuid:null=YES,read_at:timestamp with time zone:null=YES,read_by:uuid:null=YES,resolution_note:text:null=YES,resolved_at:timestamp with time zone:null=YES,resolved_by:uuid:null=YES`
- `audit_logs_cols_typed`: all 11 columns (`id:uuid:null=NO`, `factory_id:uuid:null=NO`, `actor_user_id:uuid:null=YES`, `actor_role:character varying:null=YES`, `action:character varying:null=NO`, `resource_type:character varying:null=NO`, `resource_id:character varying:null=YES`, `outcome:character varying:null=NO`, `details:jsonb:null=YES`, `ip_address:character varying:null=YES`, `created_at:timestamp with time zone:null=NO`)
- `notification_channel_values`: `dashboard,sms,whatsapp,telegram,email`
- `fk_0005_def`: `FOREIGN KEY (factory_id, matched_camera_id) REFERENCES cameras(factory_id, id) ON DELETE SET NULL (matched_camera_id)`
- `audit_logs_fks`: `factory_id -> factories(id) ON DELETE CASCADE` and `actor_user_id -> users(id) ON DELETE SET NULL`
- `new_index_defs`: all 3 indexes with `DESC` ordering on `alerts_unread_idx` (`WHERE (read_at IS NULL)`) and `audit_logs_factory_time_idx`
- `audit_logs_rls_enabled`: `true`
- `audit_logs_rls_forced`: `true`
- `audit_logs_policies`: `tenant_isolation|USING:(factory_id = app_factory_id())|CHECK:(factory_id = app_factory_id())`

#### Query 2B — Privileges, Absence of `TRUNCATE`/Broad Grants & Zero Owned Sequences
```sql
SELECT
  (SELECT count(*) FROM information_schema.role_table_grants
   WHERE table_schema = 'public' AND table_name = 'audit_logs'
     AND grantee IN ('PUBLIC','anon','authenticated')) AS audit_logs_public_anon_auth_grants,
  (SELECT count(*) FROM information_schema.role_table_grants
   WHERE table_schema = 'public' AND table_name = 'audit_logs'
     AND privilege_type = 'TRUNCATE' AND grantee IN ('PUBLIC','anon','authenticated')) AS audit_logs_exposed_truncate,
  (SELECT string_agg(DISTINCT grantee, ',' ORDER BY grantee)
   FROM information_schema.role_table_grants
   WHERE table_schema = 'public' AND table_name = 'audit_logs') AS audit_logs_remaining_grantees,
  (SELECT count(*) FROM pg_depend d
   JOIN pg_class seq ON seq.oid = d.objid AND seq.relkind = 'S'
   WHERE d.refobjid = 'public.audit_logs'::regclass) AS audit_logs_owned_sequences,
  (SELECT public.app_factory_id()) AS current_app_factory_id,
  (SELECT count(*) FROM public.audit_logs) AS audit_logs_row_count;
```

**Expected Query 2B Results:**
- `audit_logs_public_anon_auth_grants`: `0`
- `audit_logs_exposed_truncate`: `0`
- `audit_logs_remaining_grantees`: `postgres,service_role` (or `postgres` only — zero `anon`, zero `authenticated`, zero `PUBLIC`)
- `audit_logs_owned_sequences`: `0`
- `current_app_factory_id`: `NULL`
- `audit_logs_row_count`: `0`

---

### Stage 3 — Guarded Alembic Baseline Stamp (Execute ONLY After Stage 2 Passes 100%)
**Dependency:** Query 2A and Query 2B returned 100% expected results. Baseline `0000`–`0004` parity was independently proven (`29/29` tables + `sensor_readings_default` + `rls_helper_fns`). This guarded block **refuses to overwrite** any unexpected existing revision row and immediately revokes `PUBLIC, anon, authenticated` privileges on `public.alembic_version`.

```sql
BEGIN;

CREATE TABLE IF NOT EXISTS public.alembic_version (
    version_num varchar(32) NOT NULL,
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

DO $$
DECLARE
    existing_count integer;
    existing_rev   varchar(32);
BEGIN
    SELECT count(*), max(version_num)
      INTO existing_count, existing_rev
      FROM public.alembic_version;

    IF existing_count > 1 THEN
        RAISE EXCEPTION 'Unexpected multiple rows (%) in public.alembic_version — aborting stamp.', existing_count;
    ELSIF existing_count = 1 AND existing_rev NOT IN (
        '0004_ai_rag_and_reconciliation',
        '0005_fix_discovered_camera_fk',
        '0006_alerts_lifecycle_audit'
    ) THEN
        RAISE EXCEPTION 'Unexpected existing alembic revision (%) — refusing to overwrite.', existing_rev;
    END IF;

    IF existing_count = 0 THEN
        INSERT INTO public.alembic_version (version_num) VALUES ('0006_alerts_lifecycle_audit');
    ELSIF existing_rev <> '0006_alerts_lifecycle_audit' THEN
        UPDATE public.alembic_version SET version_num = '0006_alerts_lifecycle_audit';
    END IF;
END $$;

ALTER TABLE public.alembic_version ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.alembic_version FROM PUBLIC, anon, authenticated;

COMMIT;
```

### Final Read-Only Post-Stamp Verification (Step 5 of Release Sequence)
```sql
SELECT
  (SELECT count(*) FROM public.alembic_version) AS alembic_row_count,
  (SELECT version_num FROM public.alembic_version LIMIT 1) AS alembic_version_num,
  (SELECT relrowsecurity FROM pg_class WHERE relname = 'alembic_version' AND relnamespace = 'public'::regnamespace) AS alembic_rls_enabled,
  (SELECT count(*) FROM information_schema.role_table_grants
   WHERE table_schema = 'public' AND table_name = 'alembic_version'
     AND grantee IN ('PUBLIC','anon','authenticated')) AS alembic_exposed_grants,
  (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
   WHERE n.nspname = 'public' AND c.relkind IN ('r','p') AND c.relrowsecurity AND c.relforcerowsecurity) AS total_force_rls_tables;
```

**Expected Post-Stamp Results:**
- `alembic_row_count`: `1`
- `alembic_version_num`: `0006_alerts_lifecycle_audit`
- `alembic_rls_enabled`: `true`
- `alembic_exposed_grants`: `0`
- `total_force_rls_tables`: `24` (`23` prior + `audit_logs`)

---

## 3. Rollback SQL & Explicit Limitations

### Statement-by-Statement Rollback SQL (Emergency Use Only Before Production `audit_logs` Data Dependency)
```sql
BEGIN;

DROP TABLE IF EXISTS public.audit_logs CASCADE;
DROP INDEX IF EXISTS public.alerts_unread_idx;

ALTER TABLE public.alerts
    DROP COLUMN IF EXISTS resolution_note,
    DROP COLUMN IF EXISTS resolved_by,
    DROP COLUMN IF EXISTS resolved_at,
    DROP COLUMN IF EXISTS acknowledged_by,
    DROP COLUMN IF EXISTS acknowledged_at,
    DROP COLUMN IF EXISTS read_by,
    DROP COLUMN IF EXISTS read_at;

ALTER TABLE public.discovered_cameras
    DROP CONSTRAINT IF EXISTS fk_discovered_matched_camera;
ALTER TABLE public.discovered_cameras
    ADD CONSTRAINT fk_discovered_matched_camera
    FOREIGN KEY (factory_id, matched_camera_id)
    REFERENCES public.cameras (factory_id, id)
    ON DELETE SET NULL;

-- Only drop alembic_version because pre-migration snapshot confirmed has_alembic_version = false
DROP TABLE IF EXISTS public.alembic_version;

COMMIT;
```

### Explicit Rollback Limitations
1. **Irreversible Enum Addition:** `ALTER TYPE public.notification_channel ADD VALUE 'email'` **cannot** be rolled back in place in PostgreSQL (PostgreSQL has no `DROP VALUE` for enums). Removing `'email'` would require creating a replacement enum type and rewriting `notification_targets.channel` and `alert_deliveries.channel`. Retaining the unused `'email'` label after a rollback is harmless and does not break Fly.io `v55`.
2. **Data Loss Warning:** Dropping `public.audit_logs` or the 7 `alerts` columns permanently deletes any data written to them after migration. Only roll back if the deployment failed immediately before live audit data accrued.

---

## 4. Security Review Summary (Scoped — No Unrelated Production Changes)

| Security Surface | Status in This Migration | Out-of-Scope Pre-Existing Risk (Track Separately) |
|---|---|---|
| `public.audit_logs` (`PUBLIC`/`anon`/`authenticated` + `TRUNCATE`) | **MITIGATED** — `REVOKE ALL` executed inside Stage 1B transaction; verified `0` grants in Query 2B | Existing 29 `public` tables (e.g., `public.alerts`) currently have Supabase auto-granted `anon`/`authenticated` `TRUNCATE`/DML privileges — do **not** touch during `0005`/`0006`; schedule a dedicated PostgREST/ACL hardening task |
| `public.alembic_version` (`PUBLIC`/`anon`/`authenticated`) | **MITIGATED** — `ENABLE ROW LEVEL SECURITY` + `REVOKE ALL` inside Stage 3 transaction | — |
| `FORCE ROW LEVEL SECURITY` & Tenant Isolation on `audit_logs` | **CONFIGURED** — `ENABLE` + `FORCE RLS` + `tenant_isolation` (`factory_id = public.app_factory_id()`) | Live Fly.io `DATABASE_URL` currently connects as `postgres` (`rolbypassrls = true`), which bypasses DB-level RLS. Provisioning a `NOBYPASSRLS` role (`operix_app`) and granting table DML + updating Fly.io `DATABASE_URL` remains a separate post-release hardening task |
| Sequence Privileges | **N/A (ZERO SEQUENCES)** — `audit_logs` uses `uuid DEFAULT gen_random_uuid()` | — |

---

## 5. Exact 10-Step Production Release Sequence (After Explicit Authorization)

1. **Authorized Stage 1A:** Execute `ALTER TYPE public.notification_channel ADD VALUE IF NOT EXISTS 'email';` (autocommit) in Supabase SQL Editor (`hdcgraztoedwdtcsmoem`).
2. **Authorized Stage 1B:** Execute the atomic Stage 1B `BEGIN ... COMMIT` block (`0005` FK + `0006` `alerts` cols/index + `audit_logs` + `FORCE RLS` + `REVOKE ALL`).
3. **Independent Stage 2 Verification:** Execute Queries 2A & 2B (read-only) and verify **every** expected output matches 100% (`has_audit_logs = true`, 7 `alerts` cols, 11 `audit_logs` cols, `'email'` present, `fk_0005` column-scoped, 3 index definitions, `FORCE RLS = true`, `tenant_isolation` policy exact, `audit_logs_public_anon_auth_grants = 0`, `audit_logs_exposed_truncate = 0`, `audit_logs_owned_sequences = 0`).
4. **Authorized Stage 3:** Execute the guarded `public.alembic_version` stamp block (`0006_alerts_lifecycle_audit` + `ENABLE RLS` + `REVOKE ALL`).
5. **Final Read-Only Database Verification:** Execute the Post-Stamp Verification query (`alembic_row_count = 1`, `alembic_version_num = 0006_alerts_lifecycle_audit`, `alembic_exposed_grants = 0`, `total_force_rls_tables = 24`).
6. **Verify Git Remote HEAD:** Run `git ls-remote origin refs/heads/main` and confirm remote is still `f2f3b9adb2d8aa5d3830d0cc15a9fe90ba287d63` (zero unexpected commits).
7. **Push Existing Verified Commit (No Duplicate Commits):** Run `git push origin main` to push `6b9fc2c30aedb9bada6191a892ede2c08ca55053` and verify remote HEAD matches `6b9fc2c`.
8. **Monitor GitHub Actions:** Confirm `Backend Tests & Syntax Check`, `Frontend Build & Check`, and `Deploy Backend to Fly.io` (`ENABLE_FLY_DEPLOY = true`) all complete green on `6b9fc2c`.
9. **Verify Fly.io Deployment:** Run `flyctl status -a operix-backend` and confirm new machine version is `started` with `1/1` checks passing.
10. **Test Live Backend Health & Essential APIs:**
    - `GET https://operix-backend.fly.dev/health` → HTTP `200`, `status: healthy`, DB `connected`
    - `GET https://operix-backend.fly.dev/health/live` → HTTP `200`, `{"status":"alive"}`
    - `GET https://operix-backend.fly.dev/api/v1/zones` (unauthenticated) → HTTP `401` (confirms route registered & auth-protected, not `404` or `500`)
    - `GET https://operix-backend.fly.dev/api/v1/audit-logs` (unauthenticated) → HTTP `401` (confirms route registered & auth-protected)

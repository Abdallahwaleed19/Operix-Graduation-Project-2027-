# OPERIX — PRODUCTION MIGRATION INDEPENDENT SAFETY REVIEW (`PRODUCTION_MIGRATION_SAFETY_REVIEW.md`)

**Review Date:** 2026-12-21  
**Target Production Project:** Supabase `hdcgraztoedwdtcsmoem` (PostgreSQL `17.12`, server version `170012`)  
**Pending Migrations Reviewed:**
- `0005_fix_discovered_camera_fk` (`backend/migrations/versions/0005_fix_discovered_camera_fk.py`)
- `0006_alerts_lifecycle_audit` (`backend/migrations/versions/0006_alerts_lifecycle_and_audit_logs.py`)
**Current Local Commit:** `6b9fc2c30aedb9bada6191a892ede2c08ca55053`  
**Execution Mode:** **STRICTLY READ-ONLY** (zero SQL mutations, zero Supabase edits, zero GitHub edits, zero push, zero deploy)

---

## Final Verdict

**`REQUIRES SQL CORRECTIONS`**

Live production data and schema compatibility for migrations `0005` and `0006` are **clean** (zero orphan rows, zero conflicting columns/indexes/constraints, PG `17.12` supports column-scoped `ON DELETE SET NULL (matched_camera_id)`, and all `29` baseline `0000`–`0004` tables + helper functions + `sensor_readings_default` are live-confirmed).

However, the **previously generated combined SQL script** (`operix_prod_0005_0006_migration.sql`) **requires two mandatory SQL corrections before owner-authorized execution**:
1. **Alembic Versioning Prematurely Bundled Inside DDL Transaction:** The previous script created and stamped `public.alembic_version = '0006_alerts_lifecycle_audit'` inside the same `BEGIN ... COMMIT` block as the DDL, **before** independent post-migration catalog verification. Stamping must be split into a **separate Stage 3** executed only after Stage 2 read-only verification confirms both `0005` and `0006` succeeded.
2. **Missing Privilege Revocation on New `public.audit_logs` Table (Supabase Auto-Grant Risk):** Live inspection of `information_schema.role_table_grants` on `public.alerts` proved that Supabase's *"Grant API access to new tables automatically"* default privileges grant `SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER` to **`anon` and `authenticated`** on new `public` tables. In PostgreSQL, **Row-Level Security does NOT block `TRUNCATE`**. The `0006` SQL must explicitly execute `REVOKE ALL ON TABLE public.audit_logs FROM PUBLIC, anon, authenticated;` immediately upon creating `public.audit_logs`.

Once those two corrections (provided verbatim in Section 6 below) are adopted, the corrected 3-stage migration SQL is ready for explicit database-owner authorization.

---

## 1. Original Alembic Migration Analysis

### A. Migration `0005_fix_discovered_camera_fk`
- **File:** `backend/migrations/versions/0005_fix_discovered_camera_fk.py` (`down_revision = "0004_ai_rag_and_reconciliation"`)
- **Upgrade Operation:**
  - `ALTER TABLE discovered_cameras DROP CONSTRAINT IF EXISTS fk_discovered_matched_camera;`
  - `ALTER TABLE discovered_cameras ADD CONSTRAINT fk_discovered_matched_camera FOREIGN KEY (factory_id, matched_camera_id) REFERENCES cameras (factory_id, id) ON DELETE SET NULL (matched_camera_id);`
- **Purpose & PG Version Requirement:** Fixes a real bug where deleting a matched `cameras` row attempted to set both `factory_id = NULL` and `matched_camera_id = NULL`, failing on `factory_id NOT NULL`. Column-scoped `ON DELETE SET NULL (column_list)` requires PostgreSQL `>= 15`; live Supabase runs **PostgreSQL `17.12` (`170012`)** — fully supported.
- **Note on ORM Parity:** `backend/app/models/edge.py:107` declares `ondelete="SET NULL"` (SQLAlchemy generic string); the PostgreSQL column-scoped clause is enforced in migrations `0005` and `Operix_Supabase_Setup.sql`.

### B. Migration `0006_alerts_lifecycle_audit`
- **File:** `backend/migrations/versions/0006_alerts_lifecycle_and_audit_logs.py` (`down_revision = "0005_fix_discovered_camera_fk"`)
- **Upgrade Operations:**
  1. **Enum addition:** `ALTER TYPE notification_channel ADD VALUE IF NOT EXISTS 'email'` (matches `NotificationChannel.EMAIL = "email"` in `backend/app/models/enums.py:89`). Executed top-level (outside PL/pgSQL `DO` block).
  2. **Seven nullable columns on `alerts`:**
     - `read_at timestamptz` ↔ `Alert.read_at: Mapped[Optional[datetime]]` (`DateTime(timezone=True)`)
     - `read_by uuid` ↔ `Alert.read_by: Mapped[Optional[uuid.UUID]]` (`UUID(as_uuid=True)`)
     - `acknowledged_at timestamptz` ↔ `Alert.acknowledged_at: Mapped[Optional[datetime]]`
     - `acknowledged_by uuid` ↔ `Alert.acknowledged_by: Mapped[Optional[uuid.UUID]]`
     - `resolved_at timestamptz` ↔ `Alert.resolved_at: Mapped[Optional[datetime]]`
     - `resolved_by uuid` ↔ `Alert.resolved_by: Mapped[Optional[uuid.UUID]]`
     - `resolution_note text` ↔ `Alert.resolution_note: Mapped[Optional[str]]` (`Text`)
     All 7 match `backend/app/models/incidents.py:390-396` **1-to-1**.
  3. **Partial index on `alerts`:** `CREATE INDEX IF NOT EXISTS alerts_unread_idx ON alerts (factory_id, created_at DESC) WHERE read_at IS NULL;` — matches `AlertService.get_unread_count()` and unread filtering.
  4. **New `audit_logs` table:** 11 columns (`id uuid PK DEFAULT gen_random_uuid()`, `factory_id uuid NOT NULL REFERENCES factories(id) ON DELETE CASCADE`, `actor_user_id uuid REFERENCES users(id) ON DELETE SET NULL`, `actor_role varchar(40)`, `action varchar(80) NOT NULL`, `resource_type varchar(60) NOT NULL`, `resource_id varchar(120)`, `outcome varchar(20) NOT NULL DEFAULT 'success'`, `details jsonb`, `ip_address varchar(64)`, `created_at timestamptz NOT NULL DEFAULT now()`). Matches `backend/app/models/audit.py:19-50` **1-to-1**.
  5. **Indexes on `audit_logs`:** `audit_logs_factory_time_idx (factory_id, created_at DESC)` and `audit_logs_resource_idx (factory_id, resource_type, resource_id)` — matches `AuditService.list_logs()`.
  6. **RLS & Policy on `audit_logs`:** `ENABLE ROW LEVEL SECURITY`, `FORCE ROW LEVEL SECURITY`, and idempotent `CREATE POLICY tenant_isolation ON audit_logs USING (factory_id = app_factory_id()) WITH CHECK (factory_id = app_factory_id())`.
  7. **Grants in original `0006`:** Original Alembic file contains **no** explicit `REVOKE`/`GRANT` statements — safe on stock PostgreSQL, but exposed to Supabase's automatic `anon`/`authenticated` default grants in `public`.

---

## 2. Live Production Compatibility Findings (`hdcgraztoedwdtcsmoem`)

Captured via strictly read-only `SELECT` catalog queries on `2026-12-21T06:00:04Z` and archived to `C:\Users\AbdallahWaleed\.gemini\antigravity\brain\94a26736-755d-4347-b494-05984b4e501c\scratch\operix_backup_20261221\hdcgraztoedwdtcsmoem_premigration_snapshot_20261221.json`:

| Production Check | Live Query Result | Compatibility Assessment |
|---|---|---|
| PostgreSQL version | `17.12` (`170012`) | **SAFE** — supports PG 15+ `ON DELETE SET NULL (col)` and `ALTER TYPE ... ADD VALUE IF NOT EXISTS` |
| Baseline `0000`–`0004` tables (`baseline_29_count`) | **`29 / 29` present** | **SAFE** — full `0000`–`0004` schema baseline confirmed live |
| `sensor_readings_default` partition (`0004`) | `true` | **SAFE** |
| Helper functions (`app_factory_id`, `app_user_id`, `authenticate_edge_agent`) | All `3` present in `public` | **SAFE** — `audit_logs` RLS policy can safely reference `public.app_factory_id()` |
| Extensions | `citext:1.6`, `vector:0.8.2` | **SAFE** |
| Existing `discovered_cameras` rows & orphans | `0` rows, `0` orphan rows | **SAFE** — zero rows can fail `ADD CONSTRAINT fk_discovered_matched_camera` |
| Existing FKs on `discovered_cameras` | 4 FKs; `fk_discovered_matched_camera` currently `ON DELETE SET NULL` (no duplicate FK) | **SAFE** — `DROP CONSTRAINT IF EXISTS` + `ADD CONSTRAINT` replaces cleanly |
| Existing `alerts` rows & columns | `0` rows; exact 8 pre-0006 columns (`id`, `factory_id`, `incident_id`, `severity`, `message`, `status`, `created_at`, `dispatched_at`) | **SAFE** — zero column name or type collisions |
| Existing `alerts` indexes | `alerts_factory_id_id_key`, `alerts_incident_idx`, `alerts_pkey`, `alerts_time_idx` | **SAFE** — `alerts_unread_idx` does not collide |
| `notification_channel` enum | `public.notification_channel` = `dashboard,sms,whatsapp,telegram` | **SAFE** — `'email'` cleanly additive |
| Existing `*audit*` tables | `1` (`ai_audit_logs` only; `has_audit_logs = false`) | **SAFE** — zero partial `audit_logs` table |
| Existing `alembic_version` | `has_alembic_version = false` | **NEEDS STAGE-3 STAMP** — only after independent verification |
| Table grants on `public.alerts` | `anon`, `authenticated`, `postgres`, `service_role` all have `DELETE, INSERT, REFERENCES, SELECT, TRIGGER, TRUNCATE, UPDATE` | **SECURITY FINDING** — Supabase auto-grant gives `anon`/`authenticated` `TRUNCATE` & write privileges on new `public` tables unless explicitly revoked! |
| Database runtime role (`role_info`) | `postgres(super=false,bypass=true)` | **SECURITY WARNING** — `postgres` bypasses RLS; dedicated `operix_app` (`NOBYPASSRLS`) not yet provisioned |

---

## 3. Comparison: Original Migrations vs. Previously Generated SQL

| Element | Original `0005` + `0006` | Previous Generated SQL | Discrepancy / Action |
|---|---|---|---|
| `0005` `fk_discovered_matched_camera` | `ON DELETE SET NULL (matched_camera_id)` | Matches exact FK definition (schema-qualified `public.`) | **MATCH** |
| `0006` `'email'` enum value | Top-level `ALTER TYPE notification_channel ADD VALUE IF NOT EXISTS 'email'` | Top-level outside `BEGIN...COMMIT` (`public.notification_channel`) | **MATCH** (safe commit boundary) |
| `0006` 7 `alerts` columns + `alerts_unread_idx` | Exact 7 nullable columns + partial index `WHERE read_at IS NULL` | Matches exact types & partial predicate | **MATCH** |
| `0006` `audit_logs` table + 2 indexes + `FORCE RLS` + `tenant_isolation` | Exact 11 columns, 2 indexes, `ENABLE`/`FORCE RLS`, `tenant_isolation` | Matches exact DDL & policy | **MATCH** |
| `public.audit_logs` privileges (`anon`/`authenticated`) | Not specified (assumes non-Supabase default ACLs) | Not specified | **CORRECTION REQUIRED:** Add `REVOKE ALL ON TABLE public.audit_logs FROM PUBLIC, anon, authenticated;` |
| `public.alembic_version` stamp | Managed by Alembic runner post-upgrade | Bundled inside `BEGIN...COMMIT` prior to independent verification | **CORRECTION REQUIRED:** Split out into Stage 3 after Stage 2 read-only verification |

---

## 4. Security & RLS Analysis

1. **`audit_logs` Privilege Hardening (Required in Stage 1B):** Because Supabase's default ACLs grant `TRUNCATE` and DML on new `public` tables to `anon` and `authenticated`, and **PostgreSQL RLS does NOT restrict `TRUNCATE`**, Stage 1B MUST revoke all privileges from `PUBLIC`, `anon`, and `authenticated` on `public.audit_logs` inside the same creation transaction.
2. **Pre-Existing `public` Tables Grant Warning (Separate Security Task — NOT Modified Here):** Live inspection revealed `anon` and `authenticated` currently hold `TRUNCATE`, `DELETE`, `INSERT`, `UPDATE`, and `SELECT` privileges on `public.alerts` (and likely the other 28 `public` tables created via Supabase SQL Editor). Because Operix uses its own FastAPI backend (not Supabase PostgREST directly), revoking `anon` and `authenticated` privileges across all `public` Operix tables (or disabling PostgREST `public` exposure in Supabase Data API settings) should be scheduled as a dedicated owner-approved security hardening task.
3. **Runtime Role under `FORCE RLS`:**
   - Currently Fly.io connects as `postgres` (`rolbypassrls = true`), so `audit_logs` works immediately after Stage 1B.
   - When migrating Fly.io to a dedicated `NOBYPASSRLS` role (`operix_app`) so `FORCE RLS` actively enforces tenant isolation at the PostgreSQL layer, ensure `GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.audit_logs TO operix_app;` is included. All Operix endpoints writing/reading `audit_logs` (`alerts.py`, `audit_logs.py`, `factories.py`, `zones.py`) already establish `set_tenant_context(db, factory_id=...)` before executing SQL.

---

## 5. Migration Ordering & Alembic Versioning Strategy

1. **Proven Live Baseline:** Live catalog inspection confirmed all `29` tables of `0000`–`0004`, `sensor_readings_default`, `citext` + `vector`, `app_factory_id`, `app_user_id`, and `authenticate_edge_agent` are present. Thus the true live schema baseline is **`0004_ai_rag_and_reconciliation`**.
2. **Strict Execution Order:**
   - **Stage 1A (Autocommit):** Add `'email'` to `public.notification_channel`.
   - **Stage 1B (Atomic Transaction `BEGIN ... COMMIT`):** Apply `0005` (`fk_discovered_matched_camera`) → Apply `0006` (`alerts` columns, `alerts_unread_idx`, `audit_logs`, 2 indexes, `ENABLE`/`FORCE RLS`, `tenant_isolation`, `REVOKE ALL FROM PUBLIC, anon, authenticated`). **Do NOT touch `alembic_version` yet.**
   - **Stage 2 (Independent Read-Only Verification):** Run the read-only catalog verification query and confirm every expected object, constraint, index, policy, and revoked grant is present.
   - **Stage 3 (Separate Alembic Baseline Stamp — ONLY after Stage 2 passes 100%):** Create `public.alembic_version` and insert `'0006_alerts_lifecycle_audit'` so future `alembic upgrade head` runs cleanly without replaying `0000`–`0006`.

---

## 6. Corrected 3-Stage Upgrade SQL & Verification Queries (For Owner Authorization Only)

### Stage 1A — Enum Extension (Run Alone / Autocommit)
```sql
ALTER TYPE public.notification_channel ADD VALUE IF NOT EXISTS 'email';
```

### Stage 1B — Migrations `0005` + `0006` + Privilege Hardening (Atomic Transaction)
```sql
BEGIN;

-- Migration 0005: column-scoped ON DELETE SET NULL (matched_camera_id)
ALTER TABLE public.discovered_cameras
    DROP CONSTRAINT IF EXISTS fk_discovered_matched_camera;
ALTER TABLE public.discovered_cameras
    ADD CONSTRAINT fk_discovered_matched_camera
    FOREIGN KEY (factory_id, matched_camera_id)
    REFERENCES public.cameras (factory_id, id)
    ON DELETE SET NULL (matched_camera_id);

-- Migration 0006: alerts read/unread & lifecycle columns + partial unread index
ALTER TABLE public.alerts
    ADD COLUMN IF NOT EXISTS read_at timestamptz,
    ADD COLUMN IF NOT EXISTS read_by uuid,
    ADD COLUMN IF NOT EXISTS acknowledged_at timestamptz,
    ADD COLUMN IF NOT EXISTS acknowledged_by uuid,
    ADD COLUMN IF NOT EXISTS resolved_at timestamptz,
    ADD COLUMN IF NOT EXISTS resolved_by uuid,
    ADD COLUMN IF NOT EXISTS resolution_note text;

CREATE INDEX IF NOT EXISTS alerts_unread_idx
    ON public.alerts (factory_id, created_at DESC)
    WHERE read_at IS NULL;

-- Migration 0006: general audit_logs table + indexes + FORCE RLS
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

CREATE INDEX IF NOT EXISTS audit_logs_factory_time_idx
    ON public.audit_logs (factory_id, created_at DESC);
CREATE INDEX IF NOT EXISTS audit_logs_resource_idx
    ON public.audit_logs (factory_id, resource_type, resource_id);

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

-- Security correction: prevent Supabase default auto-grants (incl. TRUNCATE) to anon/authenticated
REVOKE ALL ON TABLE public.audit_logs FROM PUBLIC, anon, authenticated;

COMMIT;
```

### Stage 2 — Independent Read-Only Post-Migration Verification (Must Pass 100% Before Stage 3)
```sql
SELECT
  EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = 'audit_logs') AS has_audit_logs,
  (SELECT string_agg(column_name, ',' ORDER BY column_name)
   FROM information_schema.columns
   WHERE table_schema = 'public' AND table_name = 'alerts'
     AND column_name IN ('read_at','read_by','acknowledged_at','acknowledged_by','resolved_at','resolved_by','resolution_note')) AS alerts_0006_cols,
  (SELECT string_agg(e.enumlabel, ',' ORDER BY e.enumsortorder)
   FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid
   WHERE t.typname = 'notification_channel') AS notification_channel_values,
  (SELECT pg_get_constraintdef(oid)
   FROM pg_constraint
   WHERE conrelid = 'public.discovered_cameras'::regclass
     AND conname = 'fk_discovered_matched_camera') AS fk_0005_def,
  (SELECT string_agg(indexname, ',' ORDER BY indexname)
   FROM pg_indexes
   WHERE schemaname = 'public' AND indexname IN ('alerts_unread_idx','audit_logs_factory_time_idx','audit_logs_resource_idx')) AS new_indexes,
  (SELECT relrowsecurity AND relforcerowsecurity
   FROM pg_class WHERE relname = 'audit_logs' AND relnamespace = 'public'::regnamespace) AS audit_logs_force_rls,
  (SELECT count(*) FROM pg_policies
   WHERE schemaname = 'public' AND tablename = 'audit_logs' AND policyname = 'tenant_isolation') AS audit_logs_policy_count,
  (SELECT count(*) FROM information_schema.role_table_grants
   WHERE table_schema = 'public' AND table_name = 'audit_logs' AND grantee IN ('anon','authenticated')) AS audit_logs_exposed_grants;
```
**Expected Stage 2 Output:**
- `has_audit_logs = true`
- `alerts_0006_cols = acknowledged_at,acknowledged_by,read_at,read_by,resolution_note,resolved_at,resolved_by`
- `notification_channel_values = dashboard,sms,whatsapp,telegram,email`
- `fk_0005_def` contains `ON DELETE SET NULL (matched_camera_id)`
- `new_indexes = alerts_unread_idx,audit_logs_factory_time_idx,audit_logs_resource_idx`
- `audit_logs_force_rls = true`
- `audit_logs_policy_count = 1`
- `audit_logs_exposed_grants = 0`

### Stage 3 — Separate Alembic Baseline Stamp (Execute ONLY After Stage 2 Passes 100%)
```sql
BEGIN;
CREATE TABLE IF NOT EXISTS public.alembic_version (
    version_num varchar(32) NOT NULL,
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);
DELETE FROM public.alembic_version;
INSERT INTO public.alembic_version (version_num) VALUES ('0006_alerts_lifecycle_audit');
COMMIT;
```

---

## 7. Rollback & Recovery Limitations

### Reversible Operations (Safe Rollback SQL)
If a rollback is required before new production `audit_logs` data is depended upon:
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
DROP TABLE IF EXISTS public.alembic_version;
COMMIT;
```

### Known Irreversible Operation
- **PostgreSQL Enum Value Addition (`ALTER TYPE public.notification_channel ADD VALUE 'email'`) IS NOT SAFELY REVERSIBLE IN PLACE.** PostgreSQL provides no `DROP VALUE` command for enum types; removing `'email'` would require recreating the enum type and altering dependent columns (`notification_targets.channel`, `alert_deliveries.channel`). Retaining the unused `'email'` label after a rollback is completely benign and non-breaking.

---

## 8. Final Recommendation

1. **Replace** the earlier single-block script with the **corrected 3-stage SQL** in Section 6 (separating `alembic_version` stamping until after Stage 2 verification, and explicitly revoking `PUBLIC, anon, authenticated` grants on `public.audit_logs`).
2. **Wait for explicit database-owner authorization** before executing Stages 1A → 1B → 2 → 3 on `hdcgraztoedwdtcsmoem`.
3. **Only after Stage 2 & Stage 3 succeed**, push commit `6b9fc2c` to `origin main` and verify GitHub Actions + live Fly.io `/health`.
4. **Schedule separate follow-up security hardening** to revoke `anon`/`authenticated` `TRUNCATE`/DML grants on existing `public` tables (or disable PostgREST `public` API exposure) and switch Fly.io `DATABASE_URL` to a `NOBYPASSRLS` role (`operix_app`).

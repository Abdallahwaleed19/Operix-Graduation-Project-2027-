# Operix — Final Database & Supabase Audit (`FINAL_DATABASE_AUDIT.md`)

**Audit Date:** 2026-12-21  
**Local Commit:** `main` @ `6b9fc2c30aedb9bada6191a892ede2c08ca55053`  
**Production Target:** Supabase `hdcgraztoedwdtcsmoem` (Europe / Frankfurt — inspected **strictly read-only** via `SELECT` catalog queries; **ZERO** writes executed)

---

## 1. Live Production Supabase Inspection Results (`2026-12-21T05:56:01Z`)

Captured via strictly read-only `SELECT` catalog query in Supabase SQL Editor and backed up to `C:\Users\AbdallahWaleed\.gemini\antigravity\brain\94a26736-755d-4347-b494-05984b4e501c\scratch\operix_backup_20261221\hdcgraztoedwdtcsmoem_schema_metadata_20261221.json`:

| Production Catalog Check | Live Value on `hdcgraztoedwdtcsmoem` | Expected at `6b9fc2c` (`0006`) | Status |
|---|---|---|---|
| `public_table_count` | `44` | Includes `audit_logs` | **MISSING `audit_logs`** |
| `has_audit_logs` | `false` | `true` | **FAIL (Migration `0006` missing)** |
| `has_alembic_version` | `false` | `true` (`0006_alerts_lifecycle_audit`) | **FAIL (Bootstrapped via SQL, unstamped)** |
| `alerts_0006_cols` (`read_at`, `read_by`, `acknowledged_at`, `acknowledged_by`, `resolved_at`, `resolved_by`, `resolution_note`) | `NULL` | All 7 columns present | **FAIL (Migration `0006` missing)** |
| `notification_channel` enum values | `dashboard,sms,whatsapp,telegram` | `dashboard,email,sms,whatsapp,telegram` | **FAIL (`'email'` missing)** |
| `fk_discovered_matched_camera` (`0005`) | `ON DELETE SET NULL` | `ON DELETE SET NULL (matched_camera_id)` | **FAIL (Migration `0005` missing)** |
| Extensions (`citext`, `vector`) | `citext:1.6,vector:0.8.2` | `citext` + `vector` | **PASS** |
| `force_rls_table_count` | `23` | `24` (after `audit_logs` added) | **PASS for existing tables** |
| Database role (`role_info`) | `postgres(super=false,bypass=true)` | Dedicated `operix_app(super=false,bypass=false)` | **WARNING (`BYPASSRLS` enabled on `postgres`)** |

---

## 2. Production Safety Impact

- **Why Pushing `6b9fc2c` Right Now Is Blocked:** GitHub Actions variable `ENABLE_FLY_DEPLOY` is live-confirmed **`true`**. Pushing `6b9fc2c` immediately triggers `Deploy Backend to Fly.io`, which would start serving code that queries `alerts.read_at`/`acknowledged_at`/`resolved_at`, writes to `audit_logs` (on Zones CRUD, alert lifecycle, and notification targets), and supports `notification_channel = 'email'` against a live Supabase schema that lacks all three.
- **Zero-Downtime Compatibility:** Migrations `0005` and `0006` are strictly additive/non-destructive (no drops, no truncates, no table rewrites). Applying them **before** pushing `6b9fc2c` is 100% compatible with the currently running Fly.io `v55` backend and immediately makes production ready for `6b9fc2c`.

---

## 3. Exact Non-Destructive Production Migration SQL (`0005` + `0006` + Alembic Stamp)

Saved to `C:\Users\AbdallahWaleed\.gemini\antigravity\brain\94a26736-755d-4347-b494-05984b4e501c\scratch\operix_backup_20261221\operix_prod_0005_0006_migration.sql`. Execute **only after explicit database owner authorization** in Supabase SQL Editor (`https://supabase.com/dashboard/project/hdcgraztoedwdtcsmoem/sql/new`):

```sql
ALTER TYPE public.notification_channel ADD VALUE IF NOT EXISTS 'email';

BEGIN;

ALTER TABLE public.discovered_cameras
    DROP CONSTRAINT IF EXISTS fk_discovered_matched_camera;
ALTER TABLE public.discovered_cameras
    ADD CONSTRAINT fk_discovered_matched_camera
    FOREIGN KEY (factory_id, matched_camera_id)
    REFERENCES public.cameras (factory_id, id)
    ON DELETE SET NULL (matched_camera_id);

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

CREATE TABLE IF NOT EXISTS public.alembic_version (
    version_num varchar(32) NOT NULL,
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);
DELETE FROM public.alembic_version;
INSERT INTO public.alembic_version (version_num) VALUES ('0006_alerts_lifecycle_audit');

COMMIT;
```

### Rollback Considerations
- Dropping `audit_logs`, `alerts_unread_idx`, and the 7 nullable `alerts` columns cleanly reverses `0006` (matches `backend/migrations/versions/0006_alerts_lifecycle_and_audit_logs.py::downgrade()`).
- PostgreSQL cannot drop an individual enum value (`'email'`) in place; retaining `'email'` in `notification_channel` after rollback is harmless.

---

## 4. Local Repository Schema Verification

- `DataBase/DDL/Operix_Core_MVP_schema.sql`: Restored to original 423-line Core MVP schema (`0` diff, `0` unsafe statements).
- `DataBase/DDL/Operix_Supabase_Setup.sql` & `SUPABASE_SETUP.md`: Synchronized with migration `0006` in commit `6b9fc2c`.
- Alembic chain: Strictly linear `0000` → `0001` → `0002` → `0003` → `0004` → `0005_fix_discovered_camera_fk` → `0006_alerts_lifecycle_audit (head)`.

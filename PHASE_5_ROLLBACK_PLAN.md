# OPERIX â€” PHASE 5: ROLLBACK & RECOVERY PLAN

**Created:** 2026-12-21 UTC
**Target Database:** Supabase project `hdcgraztoedwdtcsmoem`
**Target Backend:** Fly.io app `operix-backend`
**Pre-Hardening Snapshot:** `scratch/operix_backup_20261221/phase5_prehardening_snapshot.json`

---

## 1. Non-Destructive Rollback Principles

- Phase 5 makes **zero** data mutations, **zero** `DROP TABLE` / `TRUNCATE` statements, and **zero** schema column removals.
- Every change is confined to PostgreSQL roles, `GRANT`/`REVOKE` privileges, `ALTER DEFAULT PRIVILEGES`, child-partition RLS on `sensor_readings_default`, and the Fly.io `DATABASE_URL` secret.
- **No destructive database rollback is ever required.** If application compatibility fails after switching Fly.io to `operix_app`, immediately revert the Fly.io `DATABASE_URL` secret while preserving the hardened database privileges and `anon`/`authenticated` revocations.

---

## 2. Emergency Application Connectivity Rollback (Fly.io)

If `operix-backend` encounters unexpected `permission denied` or `RLS` errors after switching `DATABASE_URL` to `operix_app`:

1. Restore Fly.io `DATABASE_URL` to the authorized `postgres.hdcgraztoedwdtcsmoem` Supavisor URI via Fly.io Dashboard Secrets or `flyctl secrets import -a operix-backend` (never pass credentials in shell history or Git).
2. Verify `GET https://operix-backend.fly.dev/health` returns HTTP `200` and `GET /health/live` returns HTTP `200`.
3. **Keep** the `anon` and `authenticated` table revocations and `sensor_readings_default` RLS enabled â€” reverting `DATABASE_URL` does not require re-exposing public PostgREST access.

---

## 3. Targeted Database Privilege Rollback SQL (If Needed)

### 3A. Disable `operix_app` Login Without Dropping Objects
```sql
ALTER ROLE operix_app NOLOGIN;
```

### 3B. Grant Additional Missing DML Permission to `operix_app` (Forward Fix Preferred)
If a specific endpoint requires an additional DML operation (for example `DELETE` on a table previously granted `SELECT, INSERT, UPDATE`), grant only that specific privilege rather than restoring broad roles:
```sql
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.<table_name> TO operix_app;
```

### 3C. Remove `operix_app` Completely (Only If Requested After Reverting Fly.io)
```sql
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM operix_app;
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM operix_app;
REVOKE ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public FROM operix_app;
REVOKE USAGE ON SCHEMA public FROM operix_app;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'extensions') THEN
        EXECUTE 'REVOKE USAGE ON SCHEMA extensions FROM operix_app';
    END IF;
END $$;
REVOKE CONNECT ON DATABASE postgres FROM operix_app;
DROP ROLE IF EXISTS operix_app;
```

### 3D. Revert `sensor_readings_default` RLS (Only If Partition Routing Requires Investigation)
```sql
DROP POLICY IF EXISTS tenant_isolation ON public.sensor_readings_default;
ALTER TABLE public.sensor_readings_default NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.sensor_readings_default DISABLE ROW LEVEL SECURITY;
```

### 3E. Note on `anon` / `authenticated` Revocations
Re-granting `ALL` (including `TRUNCATE`) to `anon` and `authenticated` on Operix tables is **explicitly discouraged** because Operix does not use Supabase PostgREST for application queries and re-granting would re-expose `users`, `auth_tokens`, and `edge_pairing_requests` to the public API key.

---

## 4. Git Rollback Plan

- Phase 5 creates a **new** focused commit on `main` after `6b9fc2c30aedb9bada6191a892ede2c08ca55053` (never amends `6b9fc2c`, never force-pushes).
- If any code change must be undone after push, use `git revert <phase5_commit_sha>` and push cleanly.

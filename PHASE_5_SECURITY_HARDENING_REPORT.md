# OPERIX â€” PHASE 5: SECURITY HARDENING REPORT

**Completed:** 2026-12-21 UTC
**Database Target:** Supabase `hdcgraztoedwdtcsmoem` (PostgreSQL 17, EU Central Supavisor session pooler)
**Backend Target:** Fly.io `operix-backend` (`fra`)
**Pre-Hardening Snapshot:** `scratch/operix_backup_20261221/phase5_prehardening_snapshot.json`

---

## 1. Hardening Summary

Phase 5 transitioned Operix production from the over-privileged `postgres` role (`rolbypassrls = true`) and auto-exposed Supabase `anon`/`authenticated` table grants to a least-privilege **`operix_app`** runtime role (`NOBYPASSRLS`) with strict table, function, partition, and default-privilege isolation.

---

## 2. Exact `operix_app` Role Attributes (Live-Verified)

| Attribute | Verified Value | Requirement |
|---|---|---|
| `rolname` | `operix_app` | Least-privilege application role |
| `rolcanlogin` | `true` (provisioned via zero-exposure stdin secret flow) | Required for Supavisor pooler authentication |
| `rolsuper` | **`false`** | Must NOT be superuser |
| `rolbypassrls` | **`false`** | **MUST enforce `FORCE ROW LEVEL SECURITY`** |
| `rolcreatedb` | **`false`** | No database creation |
| `rolcreaterole` | **`false`** | No role management |
| `rolreplication` | **`false`** | No replication |
| `rolinherit` | **`false`** | No inherited memberships |
| Role Memberships (`pg_auth_members`) | **`NONE`** | No membership in privileged roles |
| `has_database_privilege('operix_app', 'postgres', 'CONNECT')` | **`true`** | Minimal connect |
| `has_schema_privilege('operix_app', 'public', 'USAGE')` | **`true`** | Minimal schema usage |
| `has_schema_privilege('operix_app', 'public', 'CREATE')` | **`false`** | **No DDL / table creation** |
| `has_schema_privilege('operix_app', 'extensions', 'USAGE')` | **`true`** | Required for `citext` and `vector` types |

---

## 3. Privilege Inventory: Before vs. After

| Security Control | Before Phase 5 | After Phase 5 (Live-Verified) |
|---|---|---|
| Runtime DB Role (`operix-backend`) | `postgres` (`rolbypassrls = true`) | **`operix_app` (`rolbypassrls = false`)** |
| `PUBLIC` / `anon` / `authenticated` table grants in `public` | **420 grants** across 30 tables (incl. `TRUNCATE` on `users`, `auth_tokens`, `edge_pairing_requests`) | **`0`** |
| `operix_app` dangerous table grants (`TRUNCATE`, `REFERENCES`, `TRIGGER`) | N/A (`postgres` had all) | **`0`** |
| `operix_app` access to `alembic_version` | Full (as `postgres`) | **`0` (restricted to migration role `postgres`)** |
| `roles`, `permissions`, `role_permissions` grants for `operix_app` | Full (as `postgres`) | **`SELECT` only** |
| `audit_logs`, `ai_audit_logs` grants for `operix_app` | Full (as `postgres`) | **`SELECT, INSERT` only (append-only)** |
| `factories` grants for `operix_app` | Full (as `postgres`) | **`SELECT, INSERT, UPDATE` only (no `DELETE`)** |
| Operational, Auth, Incident, Edge, AI tables + `sensor_readings*` partitions | Full (as `postgres`) | **`SELECT, INSERT, UPDATE, DELETE` only** |
| `public.authenticate_edge_agent(uuid, varchar)` ACL | `postgres`, **`anon`**, **`authenticated`**, `service_role` | **`postgres`, `service_role`, `operix_app` only** |
| `public.app_factory_id()` & `public.app_user_id()` ACL | `PUBLIC`, `postgres`, `anon`, `authenticated`, `service_role` | **`postgres`, `service_role`, `operix_app` only** |
| `postgres` default privileges in `public` (`pg_default_acl`) | Auto-granted `arwdDxtm`/`X`/`rwU` to `anon`, `authenticated` | **`anon` and `authenticated` revoked** (tables, sequences, functions) |
| `sensor_readings` partitions RLS (`sensor_readings_default` + `2026_11`..`2027_12`) | `sensor_readings_default` had `rls=false, force=false` | **All 16 parent + child partitions have `rls=true, force=true` + `tenant_isolation`** |

---

## 4. Application & Tooling Code Hardening Changes

1. **`backend/ai-services/llm_rag_assistant/ingestion/database_loader.py`:**
   - Added `_execute_tenant_query()` so `DatabaseKnowledgeLoader` binds transaction-local `SELECT set_config('app.factory_id', :rls_factory_id, true)` on PostgreSQL connections before querying `safety_rules`, `monitoring_zones`, `incidents`, and `cameras`. Prevents 0-row silent failures under `operix_app` (`NOBYPASSRLS`).
2. **`backend/migrations/env.py`:**
   - Updated `get_sync_database_url()` to prefer `MIGRATION_DATABASE_URL` (the privileged schema/owner role `postgres`) over runtime `DATABASE_URL` (`operix_app`), enforcing clean separation of duties between runtime and schema migrations.
3. **`scripts/verify_supabase_readonly.py`:**
   - Added `SAVEPOINT`-guarded `alembic_version` check (reporting `alembic_version_restricted_for_app_role: true` cleanly when connecting as least-privilege `operix_app`).
   - Added automated `least_privilege` checks verifying `has_public_create == false`, `dangerous_self_grants_count == 0`, and `public_anon_authenticated_table_grants == 0`.
4. **`DataBase/DDL/Operix_Supabase_Setup.sql`:**
   - Appended the canonical passwordless Phase 5 least-privilege role, table/function revocation, default-ACL cleanup, and partition `FORCE RLS` hardening SQL.
5. **`backend/tests/test_phase5_security_hardening.py`:**
   - Added comprehensive Phase 5 security regression suite covering all 14 security verification areas.

---

## 5. Zero-Exposure Credential Management

- The 32-character cryptographic alphanumeric password for `operix_app` was generated purely in memory, transmitted strictly over stdin to `ALTER ROLE operix_app WITH LOGIN PASSWORD ...` and `flyctl secrets import -a operix-backend`, and never written to disk, Git, logs, screenshots, terminal output, or reports.
- Temporary scratch scripts used during provisioning were deleted immediately after execution.

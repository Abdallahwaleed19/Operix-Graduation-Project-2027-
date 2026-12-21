# OPERIX â€” PHASE 5: SECURITY DISCOVERY REPORT

**Generated:** 2026-12-21 UTC
**Repository:** `https://github.com/Abdallahwaleed19/Operix-Graduation-Project-2027-.git`
**Branch:** `main`
**Verified Local HEAD:** `6b9fc2c30aedb9bada6191a892ede2c08ca55053`
**Verified `origin/main`:** `6b9fc2c30aedb9bada6191a892ede2c08ca55053` (synchronized, zero unexpected remote commits)
**Production Backend:** Fly.io app `operix-backend`, region `fra`, deployed version `v56`
**Production Database:** Supabase project `hdcgraztoedwdtcsmoem` (PostgreSQL 17, EU Central Supavisor session pooler `aws-0-eu-central-1.pooler.supabase.com:5432`)
**Pre-Hardening Snapshot:** Saved locally to scratch backup (`phase5_prehardening_snapshot.json`)

---

## 1. Executive Discovery Summary

Strictly read-only catalog queries against production Supabase `hdcgraztoedwdtcsmoem` and a full audit of backend SQLAlchemy/FastAPI/AI-service database access confirmed **four critical security findings** that Phase 5 must remediate:

1. **Application connects as `postgres` (`rolbypassrls = true`, `rolcreatedb = true`, `rolcreaterole = true`):**
   - `operix_app` does **not** exist in `pg_roles`.
   - Fly.io `operix-backend` (`v56`) connects via `postgres.hdcgraztoedwdtcsmoem`, which has `rolbypassrls = true`. Consequently, **all 24 `FORCE ROW LEVEL SECURITY` policies are bypassed in production**.
2. **Excessive `anon` and `authenticated` privileges across 30 of 32 public tables:**
   - Due to Supabase's default API auto-grant configuration (`ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public`), every existing public table except `audit_logs` and `alembic_version` grants `DELETE, INSERT, REFERENCES, SELECT, TRIGGER, TRUNCATE, UPDATE` to both `anon` and `authenticated`.
   - Most critically, 7 tables with `rls_enabled = false` â€” including `users` (password hashes), `auth_tokens` (token hashes), `edge_pairing_requests` (issued agent keys), `roles`, `permissions`, `role_permissions`, and `sensor_readings_default` â€” are exposed with full DML and `TRUNCATE` privileges to `anon` and `authenticated`.
3. **Unprotected partition table `sensor_readings_default`:**
   - While parent table `sensor_readings` has `RLS=true, FORCE RLS=true` with `tenant_isolation`, its child default partition `sensor_readings_default` has `RLS=false, FORCE RLS=false`, creating a direct-partition query bypass path.
4. **Function ACL exposure & AI-service RLS compatibility gap:**
   - `public.authenticate_edge_agent(uuid, varchar)` (`SECURITY DEFINER`, owned by `postgres`) is currently executable by `anon` and `authenticated` (`anon=X/postgres; authenticated=X/postgres`).
   - `backend/ai-services/llm_rag_assistant/ingestion/database_loader.py` (`DatabaseKnowledgeLoader`) queries `safety_rules`, `monitoring_zones`, `cameras`, `departments`, `incidents`, and `unobserved_gaps` directly via `self.engine.connect()` without setting `set_config('app.factory_id', :factory_id, true)`, which would silently return 0 rows once `operix_app` (`NOBYPASSRLS`) is enforced.

---

## 2. Live Role & Connection Inventory (Before Hardening)

| Role | `rolcanlogin` | `rolsuper` | `rolbypassrls` | `rolcreatedb` | `rolcreaterole` | Notes |
|---|---|---|---|---|---|---|
| `postgres` | `true` | `false` | **`true`** | `true` | `true` | Current Fly.io app role & table owner (migration role) |
| `service_role` | `false` | `false` | `true` | `false` | `false` | Supabase internal admin role |
| `authenticator` | `true` | `false` | `false` | `false` | `false` | Supabase PostgREST authenticator |
| `anon` | `false` | `false` | `false` | `false` | `false` | Public PostgREST role â€” currently over-privileged on 30 tables |
| `authenticated` | `false` | `false` | `false` | `false` | `false` | Supabase Auth role â€” currently over-privileged on 30 tables |
| `operix_app` | *(missing)* | â€” | â€” | â€” | â€” | Not provisioned yet |

---

## 3. Complete Public Table, Ownership, RLS, and Grant Inventory (32 Tables)

All 32 public tables are owned by `postgres`. Zero public sequences exist (`pg_sequences` in `public` returned `NONE`; all primary keys use `uuid` with `gen_random_uuid()`).

| # | Table | Owner | RLS | FORCE RLS | Policies | `anon` / `authenticated` Grants (Before) |
|---|---|---|---|---|---|---|
| 1 | `ai_audit_logs` | `postgres` | `true` | `true` | `tenant_isolation` (`factory_id = app_factory_id()`) | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 2 | `ai_conversations` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 3 | `ai_document_chunks` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 4 | `ai_documents` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 5 | `ai_messages` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 6 | `alembic_version` | `postgres` | `true` | `false` | `NONE` | *(revoked)* |
| 7 | `alert_deliveries` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 8 | `alerts` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 9 | `audit_logs` | `postgres` | `true` | `true` | `tenant_isolation` | *(revoked)* |
| 10 | `auth_tokens` | `postgres` | `false` | `false` | `NONE` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 11 | `camera_discovery_sessions` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 12 | `cameras` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 13 | `departments` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 14 | `discovered_cameras` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 15 | `edge_agents` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 16 | `edge_pairing_requests` | `postgres` | `false` | `false` | `NONE` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 17 | `events` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 18 | `evidence_files` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 19 | `factories` | `postgres` | `true` | `true` | `tenant_isolation` (`id = app_factory_id()`) | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 20 | `factory_memberships` | `postgres` | `true` | `true` | `membership_read` (`factory_id = app_factory_id() OR user_id = app_user_id()`); `membership_write` (`factory_id = app_factory_id()`) | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 21 | `incidents` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 22 | `monitoring_zones` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 23 | `notification_targets` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 24 | `permissions` | `postgres` | `false` | `false` | `NONE` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 25 | `role_permissions` | `postgres` | `false` | `false` | `NONE` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 26 | `roles` | `postgres` | `false` | `false` | `NONE` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 27 | `safety_rules` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 28 | `sensor_readings` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 29 | `sensor_readings_default` | `postgres` | `false` | `false` | `NONE` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 30 | `sensors` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 31 | `unobserved_gaps` | `postgres` | `true` | `true` | `tenant_isolation` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |
| 32 | `users` | `postgres` | `false` | `false` | `NONE` | `DELETE,INSERT,REFERENCES,SELECT,TRIGGER,TRUNCATE,UPDATE` |

---

## 4. Functions, Sequences, and Default Privileges (Before Hardening)

### Operix Functions in `public`
- `public.app_factory_id()` â€” owner `postgres`, `SECURITY INVOKER`, ACL: `PUBLIC`, `postgres`, `anon`, `authenticated`, `service_role`.
- `public.app_user_id()` â€” owner `postgres`, `SECURITY INVOKER`, ACL: `PUBLIC`, `postgres`, `anon`, `authenticated`, `service_role`.
- `public.authenticate_edge_agent(p_agent_id uuid, p_key_hash varchar)` â€” owner `postgres`, **`SECURITY DEFINER`** (`SET search_path = pg_catalog, public`), ACL: `postgres`, **`anon`**, **`authenticated`**, `service_role`.

### Sequences in `public`
- None (`0` sequences).

### Default Privileges in `public` (`pg_default_acl`)
- Role `postgres`: grants `arwdDxtm` on tables, `X` on functions, `rwU` on sequences to `anon`, `authenticated`, and `service_role`.
- Role `supabase_admin`: standard Supabase managed defaults (do not alter `supabase_admin` defaults).

---

## 5. Application & Pool Compatibility Audit

| Component | File(s) | RLS / Pool Compatibility Status |
|---|---|---|
| Engine & Pool | `backend/app/core/database.py` | Uses SQLAlchemy sync psycopg v3 pool (`pool_size=5`, `max_overflow=5`, `pool_pre_ping=True`, `pool_recycle=300`, `sslmode=require` on Supabase). `get_db()` always commits or rolls back and closes the session. |
| Tenant Context | `backend/app/core/database.py` (`set_tenant_context`) | Uses `set_config('app.factory_id', :factory_id, true)` and `set_config('app.user_id', :user_id, true)` (`is_local = true` â€” transaction-scoped). PostgreSQL automatically clears transaction-local GUCs on `COMMIT`/`ROLLBACK`, preventing cross-request leakage across pooled connections. Fails closed with `TenantAccessDeniedException` when `DEBUG=false`. |
| Auth Endpoints | `backend/app/api/v1/endpoints/auth.py` | `_resolve_active_membership()` sets `user_id` first (`membership_read`), then sets `factory_id` before querying `factories`. `register()` sets `factory_id` before querying `factories`. `issue_ws_ticket()` sets both `factory_id` and `user_id` in short-lived session and closes before Redis. |
| Edge Agent Auth | `backend/app/api/deps.py` (`require_edge_agent_auth`) | Calls `SELECT public.authenticate_edge_agent(:agent_id, :key_hash)` (`SECURITY DEFINER`), then calls `set_tenant_context(db, factory_id=auth_factory_id)` before reading `edge_agents`. Clears PG tenant context on failure. **Requires `GRANT EXECUTE ON FUNCTION public.authenticate_edge_agent(uuid, varchar) TO operix_app;`.** |
| REST API Routers | `alerts`, `analytics`, `assistant`, `audit_logs`, `devices`, `edge_agents`, `events`, `evidence`, `factories`, `incidents`, `reports`, `roles`, `rules`, `users`, `zones` | Every tenant-scoped endpoint binds `set_tenant_context(db, factory_id=..., user_id=...)` via `_get_scoped_db` / `get_tenant_db` / `get_authenticated_tenant_db` or explicit call. |
| WebSockets | `backend/app/api/v1/endpoints/websockets.py` | Both ticket auth and periodic `_revalidate_membership_loop()` open short-lived `SessionLocal()`, call `set_tenant_context(db, factory_id=..., user_id=...)`, and close cleanly. |
| Background Workers | `notification_delivery_service.py`, `ai_deps.py` (`get_background_session`) | Open independent `SessionLocal()`, call `set_tenant_context(db, factory_id=factory_id)`, commit/rollback, and close cleanly. |
| Health Check | `backend/app/api/v1/endpoints/health.py`, `database.py` | Runs `SELECT 1` via `engine.connect()`. Sanitized host-only URL returned; never exposes credentials. |
| **RAG DB Loader (Gap Found)** | `backend/ai-services/llm_rag_assistant/ingestion/database_loader.py` | **GAP:** Does not call `set_config('app.factory_id', :factory_id, true)` when extracting `safety_rules`, `monitoring_zones`, `incidents`, and `cameras` for a `factory_id`. Must be remediated in Phase 5 so RAG ingestion works under `operix_app` (`NOBYPASSRLS`). |
| **Alembic Migrations (Role Separation)** | `backend/migrations/env.py` | Currently reads only `DATABASE_URL`. Should prefer `MIGRATION_DATABASE_URL` when set (falling back to `DATABASE_URL`) so production migrations explicitly run under the privileged migration role (`postgres`) while runtime uses least-privilege `operix_app`. |

---

## 6. Next Stage Gate

Proceed to **Phase 2 & 3 (Security Design & Rollback Plan)** before executing any production SQL mutation.

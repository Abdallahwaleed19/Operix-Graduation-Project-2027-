# Operix — Phase 4.1D: Database Schema & Alembic Migration Reconciliation Report

**Date:** 2026-12-15  
**Scope:** Full schema audit & Alembic migration reconciliation so any fresh isolated PostgreSQL database can be initialized end-to-end via `alembic upgrade head` while preserving existing `0001`–`0003` history and production Neon safety.  
**Safety Compliance:** Zero production Neon connections, zero production migrations, zero Frontend/EdgeAgent modifications, zero Git commits/pushes.

---

## 1. Schema Comparison Results (Before Reconciliation)

| Artifact | Covered Scope | Gaps Identified Before Phase 4.1D |
|---|---|---|
| **SQLAlchemy `Base.metadata`** (`backend/app/models/`) | All 29 logical tables (`tenant.py`, `operational.py`, `incidents.py`, `edge.py`, `ai.py`) | `models/ai.py` defines ascending index columns vs `DESC` in `Operix_AI_RAG_migration.sql`; `SafetyRule.threshold_value` typed `Optional[float]` vs `Numeric(8,3)`; `AuthToken.token_hash`/`Sensor.device_key_hash`/`EvidenceFile.sha256` use `String(64)` vs `char(64)`. |
| **`DataBase/DDL/Operix_Core_MVP_schema.sql`** | `citext`, 15 ENUMs, 20 Core MVP tables, `app_factory_id()`, `app_user_id()`, `ENABLE + FORCE RLS`, RBAC seed | Was **not** in Alembic; `sensor_readings` only pre-created `2026_11` and `2026_12` partitions (2027+ inserts would fail without a `DEFAULT` or future partition). |
| **`DataBase/DDL/Operix_AI_RAG_migration.sql`** | `vector` extension, `ai.sensitive_data.read` permission, 5 AI/RAG tables + `ENABLE + FORCE RLS` | Was **not** in Alembic; hard-required `vector` extension without fallback when `pgvector` is absent locally. |
| **Existing Alembic (`0001`–`0003`)** | `cameras` edge columns + `edge_agents`, `camera_discovery_sessions`, `discovered_cameras`, `operix_edge_auth`, `authenticate_edge_agent()`, `edge_pairing_requests` | `0001` had `down_revision = None` and assumed `Operix_Core_MVP_schema.sql` had been run manually; `alembic upgrade head` on an empty DB failed at `0001`. |

---

## 2. New & Updated Migration Files

1. **Added: `backend/migrations/versions/0000_core_mvp_baseline.py`** (`revision = "0000_core_mvp_baseline"`, `down_revision = None`)
   - Guarded by `SELECT to_regclass('public.factories')` so it initializes the 20 Core MVP tables, `citext`, 15 ENUMs, `app_factory_id()`, `app_user_id()`, `ENABLE + FORCE ROW LEVEL SECURITY`, and RBAC seed on a fresh DB, and is a safe no-op if `factories` already exists.
   - `downgrade()` drops the 20 Core MVP tables, helper functions, and 15 ENUM types (destructive; intended only for disposable test databases).
2. **Updated: `backend/migrations/versions/0001_smart_camera_edge_ai.py`**
   - Set `down_revision = "0000_core_mvp_baseline"` while keeping `revision = "0001_smart_camera_edge_ai"`, `0002`, and `0003` revision IDs and operations completely intact.
   - Existing production/staging databases at `0003_edge_pairing_requests` upgrade directly to `0004` without re-running `0000`–`0003`.
3. **Added: `backend/migrations/versions/0004_ai_rag_and_reconciliation.py`** (`revision = "0004_ai_rag_and_reconciliation"`, `down_revision = "0003_edge_pairing_requests"`)
   - Checks `pg_available_extensions` for `vector`: enables `CREATE EXTENSION IF NOT EXISTS vector` and uses `vector(1536)` when available, falling back to `jsonb` (matching `VectorOrJSON(1536)` in `app/models/ai.py`) when `pgvector` is not installed.
   - Idempotently seeds `ai.sensitive_data.read` + `factory_admin` grant, creates the 5 AI/RAG tables + indexes, enables `ENABLE + FORCE ROW LEVEL SECURITY` + `tenant_isolation` policies, and adds `sensor_readings_default PARTITION OF sensor_readings DEFAULT`.
   - `downgrade()` drops `sensor_readings_default`, drops the 5 AI tables (`CASCADE`), and deletes the `ai.sensitive_data.read` permission & grant.

---

## 3. Revision Dependency Graph

```text
<base>
  └─> 0000_core_mvp_baseline
        └─> 0001_smart_camera_edge_ai
              └─> 0002_edge_rls_auth_fn
                    └─> 0003_edge_pairing_requests
                          └─> 0004_ai_rag_and_reconciliation (head)
```

---

## 4. Fresh Isolated PostgreSQL 19.0 Validation Results

Validated against an ephemeral **PostgreSQL 19.0** cluster (`127.0.0.1:55432`, database `operix_alembic_fresh`, stopped and removed afterward):

1. **Fresh Initialization via Alembic Only (`alembic upgrade head`):**
   - **PASSED** (`0000 -> 0001 -> 0002 -> 0003 -> 0004`).
   - Created **33** base tables (`29` logical tables + `3` `sensor_readings_*` partitions + `alembic_version`).
2. **Repeatability (Second `alembic upgrade head`):**
   - **PASSED** — exited cleanly with 0 pending migrations (`0004_ai_rag_and_reconciliation (head)`).
3. **RLS & `FORCE ROW LEVEL SECURITY` Inspection (`pg_class` / `pg_policies`):**
   - **PASSED** — all **23** tenant-scoped tables have `relrowsecurity = t` and `relforcerowsecurity = t`, with **24** RLS policies (`tenant_isolation` on 22 tables + `membership_read`/`membership_write` on `factory_memberships`).
   - Global/auth tables (`users`, `auth_tokens`, `roles`, `permissions`, `role_permissions`, `edge_pairing_requests`) intentionally do not carry `factory_id` RLS.
4. **Application Role & `FORCE RLS` Test Suite (`backend/tests/test_postgresql_force_rls.py`):**
   - Role `operix_app` (`NOSUPERUSER NOBYPASSRLS`) tested against the Alembic-initialized database: **4 passed, 0 failed** (`1.55s`).
5. **Downgrade & Re-Upgrade Verification:**
   - `alembic downgrade 0003_edge_pairing_requests` -> **PASSED** (`current` = `0003_edge_pairing_requests`).
   - `alembic upgrade head` -> **PASSED** (`0004` re-applied cleanly).
   - `alembic downgrade base` -> **PASSED** (`remaining_tables_after_base_downgrade = 1`, leaving only `alembic_version`).

---

## 5. Exact Commands Used

```powershell
$env:PATH = "C:\Program Files\PostgreSQL\19\bin;$env:PATH"
$env:PSYCOPG_IMPL = "python"
$env:DATABASE_URL = "postgresql+psycopg://operix_admin@127.0.0.1:55432/operix_alembic_fresh"
Push-Location backend
python -m alembic upgrade head
python -m alembic upgrade head
python -m alembic current
python -m alembic history
Pop-Location

$env:OPERIX_TEST_PG_ADMIN_URL = "postgresql+psycopg://operix_admin@127.0.0.1:55432/operix_alembic_fresh"
$env:OPERIX_TEST_PG_URL = "postgresql+psycopg://operix_app@127.0.0.1:55432/operix_alembic_fresh"
$env:OPERIX_REJECT_PRODUCTION_DB = "1"
python -m pytest backend/tests/test_postgresql_force_rls.py -v

Push-Location backend
python -m alembic downgrade 0003_edge_pairing_requests
python -m alembic upgrade head
python -m alembic downgrade base
Pop-Location
```

---

## 6. Remaining Schema Gaps & Manual Decisions

1. **`pgvector` Extension in Local Windows PostgreSQL 19:** `vector.control` is not installed in the local PostgreSQL 19 binary distribution, so `0004` used the `jsonb` fallback locally. On Neon / production (where `pgvector` is installed), `0004` enables `vector` and uses `vector(1536)`. If semantic vector search is tested locally against PostgreSQL, install the `pgvector` extension on that local server.
2. **Production Neon Rollout:** When ready and explicitly approved, verify `alembic current` on production (`0003_edge_pairing_requests`) before running `alembic upgrade head` to apply `0004_ai_rag_and_reconciliation` (since `0004` uses `IF NOT EXISTS` and `ON CONFLICT DO NOTHING`, it is safe against DBs where `Operix_AI_RAG_migration.sql` was already applied manually).
3. **Destructive Downgrade Warning:** `0000_core_mvp_baseline.downgrade()` drops all Core MVP tables and data; never execute `alembic downgrade base` outside disposable test databases.

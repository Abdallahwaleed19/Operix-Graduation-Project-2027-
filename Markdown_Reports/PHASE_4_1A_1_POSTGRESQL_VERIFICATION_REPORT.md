# Phase 4.1A.1 — PostgreSQL FORCE RLS Verification Report

**Date:** 2026-12-15  
**Scope:** Focused verification of Phase 4.1A PostgreSQL tenant isolation (`FORCE ROW LEVEL SECURITY`) and Event -> Rule -> Incident -> Alert -> AlertDelivery lifecycle against an isolated PostgreSQL 19.0 instance.  
**Safety Compliance:** Zero production Neon database access, zero production migrations, zero Frontend/EdgeAgent edits, zero Git commits/pushes.

---

## 1. PostgreSQL Test Environment Used

- **Engine:** Isolated ephemeral **PostgreSQL 19.0** (`x86_64-windows`, `C:\Program Files\PostgreSQL\19\bin\initdb.exe` / `pg_ctl.exe`) on `127.0.0.1:55432` (stopped and removed after verification).
- **Database:** `operix_rls_test` initialized from:
  1. `DataBase/DDL/Operix_Core_MVP_schema.sql`
  2. `alembic upgrade head` (`0001_smart_camera_edge_ai` -> `0002_edge_rls_auth_fn` -> `0003_edge_pairing_requests`)
- **Application Test Role:** `operix_app` (`LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE`), ensuring PostgreSQL `FORCE ROW LEVEL SECURITY` policies are strictly enforced on all queries and writes.
- **Driver:** `psycopg` pure-Python (`PSYCOPG_IMPL=python`) against `C:\Program Files\PostgreSQL\19\bin\libpq.dll`.

---

## 2. FORCE ROW LEVEL SECURITY Status

**Verified ENABLED (`relrowsecurity = true`, `relforcerowsecurity = true`)** on all checked tenant-scoped tables under non-bypass role `operix_app` (`rolsuper = false`, `rolbypassrls = false`):
- `events`
- `incidents`
- `alerts`
- `alert_deliveries`
- `safety_rules`
- `cameras`
- `edge_agents`

---

## 3. PostgreSQL-Specific Bugs Caught & Fixed During Verification

Running real PostgreSQL 19 with `FORCE ROW LEVEL SECURITY` exposed three production bugs that SQLite tests did not catch:

1. **`backend/app/core/database.py` (`set_tenant_context`):**
   - Previously checked module-level `_is_sqlite` (captured from `.env.test` at import time), causing `set_tenant_context()` to silently no-op even on PostgreSQL sessions when `.env.test` was loaded first.
   - **Fix:** Check the actual session bind (`bind = session.get_bind(); if bind is not None and bind.dialect.name == "sqlite": return`).
2. **Post-Commit Expired ORM Attribute Access Under `FORCE ROW LEVEL SECURITY`:**
   - `db.commit()` ends the transaction (clearing `is_local=true` `app.factory_id`) and expires ORM attributes (`expire_on_commit=True`). Accessing `persisted_event.incident_id` (`backend/app/services/event_service.py`) or `agent.factory_id` (`backend/app/api/v1/endpoints/edge_agents.py`) after `db.commit()` triggered lazy-reload `SELECT`s with `app.factory_id = NULL`, raising `sqlalchemy.orm.exc.ObjectDeletedError`.
   - **Fix:** Capture `linked_incident_id = persisted_event.incident_id` before `db.commit()` in `event_service.py`, and capture `agent_factory_id = agent.factory_id` before `EventService.ingest_event()` in `edge_agents.py`.
3. **Deterministic Duplicate Detection Across Drivers (`backend/app/services/event_service.py`):**
   - `INSERT ... ON CONFLICT (id) DO NOTHING` now uses `.returning(Event.id)` and checks `if inserted_id is None or rowcount == 0:` so both `psycopg3` and `MagicMock` unit tests detect duplicates deterministically.

---

## 4. Test Cases & Results

### Isolated PostgreSQL 19.0 `FORCE RLS` Suite (`backend/tests/test_postgresql_force_rls.py`)
**Result: 4 passed, 0 failed (`1.43s`)**
1. `test_pg_force_rls_enabled_and_non_bypass_role` — **PASSED**: Verified `operix_app` has `rolsuper=false`, `rolbypassrls=false`, and all 7 tables have `relrowsecurity=true` + `relforcerowsecurity=true`.
2. `test_pg_rls_cross_factory_isolation_and_no_context_leak` — **PASSED**:
   - Factory A ingests via `POST /api/v1/edge/agent/events` and retrieves via `GET /api/v1/events` & `GET /api/v1/events/{id}`.
   - Factory B receives empty list / `404` for Factory A's event.
   - Unset tenant context returns `0` rows from `events`.
   - Both `commit()` and `rollback()` clear transaction-local `app.factory_id` (`None`/`""`) with zero context leakage into subsequent transactions.
3. `test_pg_event_lifecycle_incident_alert_dedup_and_fall_states` — **PASSED**:
   - Fall `started` -> duplicate `started` (`duplicate_ignored`) -> `ongoing` -> `ended` all persisted under `FORCE RLS`, linked to **1** `Incident` (`Event.incident_id` set), generating **1** `Alert` (`pending`) and **1** `AlertDelivery` (`queued`).
   - Non-matching confidence (`0.1 < 0.5`) persisted `Event` only (`incident_id=None`, `0` Incidents/Alerts).
4. `test_pg_rollback_and_no_ws_on_failure` — **PASSED**:
   - Simulated failure inside `_process_matched_rule_lifecycle` rolled back all writes (`0` Events, `0` Incidents, `0` Alerts, `0` AlertDeliveries) and emitted `0` WebSocket broadcasts.

### SQLite Backend Regression Suite
**Result: 30 passed, 0 failed (`3.31s`)** across `test_edge_agent_events.py` (10), `test_event_incident_integration.py` (5), `test_events.py` (14), `test_webrtc_streaming.py` (1).

---

## 5. Exact Commands Used

```powershell
# PostgreSQL 19.0 isolated FORCE RLS verification (run against ephemeral cluster on 127.0.0.1:55432)
$env:PATH = "C:\Program Files\PostgreSQL\19\bin;$env:PATH"
$env:PSYCOPG_IMPL = "python"
$env:OPERIX_TEST_PG_ADMIN_URL = "postgresql+psycopg://operix_admin@127.0.0.1:55432/operix_rls_test"
$env:OPERIX_TEST_PG_URL = "postgresql+psycopg://operix_app@127.0.0.1:55432/operix_rls_test"
$env:OPERIX_REJECT_PRODUCTION_DB = "1"
python -m pytest backend/tests/test_postgresql_force_rls.py -v

# SQLite backend regression suite
$env:OPERIX_REJECT_PRODUCTION_DB = "1"
python -m pytest backend/tests/test_edge_agent_events.py backend/tests/test_event_incident_integration.py backend/tests/test_events.py backend/tests/test_webrtc_streaming.py -v
```

---

## 6. Remaining Issues & Risks (Final Audit)

1. **Concurrent Event Ingestion Race on Incident Deduplication:** `_process_matched_rule_lifecycle` queries for an open `Incident` without row-level locking (`SELECT ... FOR UPDATE`) or an advisory lock per `(factory_id, camera_id, event_type)`. Two concurrent requests for the same camera arriving simultaneously before either commits could each create a separate open `Incident` and `Alert`.
2. **Evidence Capture Not Yet Connected:** No `EvidenceFile` records are created during event ingestion; `EdgeAgent` snapshot/clip upload to `POST /api/v1/evidence/upload` remains pending.
3. **Alert Delivery Worker Not Yet Implemented:** `AlertDelivery` rows are queued (`status=queued`), but no background worker dispatches external notifications (SMS/WhatsApp/Telegram) yet.
4. **In-Memory Rate Limiter Scope:** `_EDGE_EVENT_TIMESTAMPS` in `edge_agents.py` is process-local in-memory, not shared across multi-worker deployments.

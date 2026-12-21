# Operix — Phase 4.3B: Complete Alerts REST API Integration Report

**Date:** 2026-12-15  
**Scope:** Phase 4.3B ONLY — Backend Alerts REST API audit & implementation, PostgreSQL `FORCE ROW LEVEL SECURITY` verification, and Frontend `AlertsPage.jsx` integration.  
**Safety Compliance:** No production Neon connections, no production migrations, no Edge Agent/AI/camera pipeline modifications, no Git commits/pushes, and no fabricated schema behavior or mock alerts.

---

## 1. Executive Summary

Phase 4.3B implemented tenant-scoped Alerts REST retrieval endpoints (`GET /api/v1/alerts` and `GET /api/v1/alerts/{alert_id}`), fixed a critical `FORCE ROW LEVEL SECURITY` tenant-context ordering bug in `get_current_user_context`, and integrated the React frontend (`AlertsPage.jsx` and `DataContext.jsx`) with the real backend API and live WebSocket `alert_created` events.

During the Part A schema audit, we verified that the existing `alerts` table and `AlertStatus` PostgreSQL enum only support `'pending'`, `'dispatched'`, and `'failed'` and have no `acknowledged_*` or `resolved_*` columns. Per Phase 4.3B strict rules (*"If the current schema cannot safely support an action, document the missing fields and stop that part instead of silently inventing schema behavior"*), `POST /api/v1/alerts/{alert_id}/acknowledge` and `POST /api/v1/alerts/{alert_id}/resolve` were **intentionally omitted** and documented as schema gaps requiring an explicit Alembic migration in a future phase if alert-level acknowledgement/resolution is desired.

---

## 2. Part A — Existing Schema & Contract Audit

### 2.1 `Alert` and `AlertDelivery` Models
Audited in `backend/app/models/incidents.py` and `backend/app/models/enums.py`:

- **`AlertStatus` (`backend/app/models/enums.py`):**
  - Allowed values: `'pending'`, `'dispatched'`, `'failed'` only.
  - Missing values for ack/resolve: `'acknowledged'`, `'resolved'`.
- **`Alert` (`alerts` table, `backend/app/models/incidents.py`):**
  - Columns: `id` (UUID PK), `factory_id` (UUID FK -> `factories.id`), `incident_id` (UUID FK -> `incidents.id`), `severity` (`SeverityLevel`), `message` (Text), `status` (`AlertStatus`), `created_at` (DateTime), `dispatched_at` (DateTime, nullable).
  - Relationships: `incident` (`Incident`), `deliveries` (`AlertDelivery`).
  - Missing columns for ack/resolve: `acknowledged_by`, `acknowledged_at`, `resolved_by`, `resolved_at`.
- **`AlertDelivery` (`alert_deliveries` table, `backend/app/models/incidents.py`):**
  - Columns: `id` (UUID PK), `factory_id` (UUID FK), `alert_id` (UUID FK -> `alerts.id`), `target_id` (UUID FK -> `notification_targets.id`, nullable), `channel` (`NotificationChannel`), `status` (`DeliveryStatus`), `attempt_count` (int), `last_attempt_at` (DateTime, nullable), `sent_at` (DateTime, nullable), `provider_ref` (str, nullable), `error_detail` (str, nullable), `created_at` (DateTime).

### 2.2 Why `acknowledge` and `resolve` Endpoints Were Omitted
- `AlertStatus` does not contain `'acknowledged'` or `'resolved'`.
- `alerts` has no actor/timestamp columns (`acknowledged_by`, `acknowledged_at`, `resolved_by`, `resolved_at`).
- Inventing a status transition or repurposing `Incident` resolution for `Alert` without schema support would violate the Phase 4.3B contract rules.

---

## 3. Part B — Implemented Alerts REST API

### 3.1 Files Created / Modified
- **`backend/app/schemas/alerts.py`** (created):
  - `AlertDeliveryResponse`
  - `AlertEventSummary`
  - `AlertResponse` (`id`, `factory_id`, `incident_id`, `severity`, `message`, `status`, `created_at`, `dispatched_at`, `deliveries_count`, `camera_id`, `event_id`)
  - `AlertDetailResponse` (extends `AlertResponse` with `incident: Optional[IncidentResponse]`, `events: List[AlertEventSummary]`, `deliveries: List[AlertDeliveryResponse]`)
  - `AlertListResponse` (`items`, `total`, `limit`, `offset`)
- **`backend/app/services/alert_service.py`** (created):
  - `AlertService.list_alerts(...)` — tenant-scoped query ordered newest first (`created_at DESC, id DESC`), supporting `severity`, `status`, `incident_id`, `camera_id` (via `EXISTS` subquery on `events.incident_id == alerts.incident_id`), `from_date`, `to_date`, `limit` (`1..200`, default `50`), `offset` (`>= 0`, default `0`).
  - `AlertService.get_alert_detail(...)` — returns enriched `AlertDetailResponse` including linked `Incident`, linked `Event` summaries, and `AlertDelivery` rows, or raises `ResourceNotFoundException` (`404`) when missing or belonging to another factory.
- **`backend/app/api/v1/endpoints/alerts.py`** (created) & **`backend/app/api/v1/router.py`** (modified):
  - Mounted `router` at `/api/v1/alerts`.
  - Uses `get_current_user_context` and `_get_scoped_db` (`set_tenant_context(db, factory_id=user.factory_id, user_id=user.user_id)`).

### 3.2 Request / Response Examples

#### `GET /api/v1/alerts`
Query parameters: `severity`, `status`, `incident_id`, `camera_id`, `from_date`, `to_date`, `limit` (default `50`), `offset` (default `0`).

Example response (`200 OK`):
```json
{
  "status": "success",
  "data": {
    "items": [
      {
        "id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        "factory_id": "11111111-1111-1111-1111-111111111111",
        "incident_id": "22222222-2222-2222-2222-222222222222",
        "severity": "high",
        "message": "Hardhat violation detected in Zone A",
        "status": "dispatched",
        "created_at": "2026-12-15T20:00:00Z",
        "dispatched_at": "2026-12-15T20:00:01Z",
        "deliveries_count": 1,
        "camera_id": "33333333-3333-3333-3333-333333333333",
        "event_id": "44444444-444-444-4444-444444444444"
      }
    ],
    "total": 1,
    "limit": 50,
    "offset": 0
  },
  "meta": {
    "factory_id": "11111111-1111-1111-1111-111111111111"
  }
}
```

#### `GET /api/v1/alerts/{alert_id}`
Returns `200 OK` with `APIResponse[AlertDetailResponse]` containing `incident`, `events`, and `deliveries`, or `404` when the alert does not exist or belongs to another factory.

---

## 4. Permission & PostgreSQL `FORCE ROW LEVEL SECURITY` Fix (`deps.py`)

- **File modified:** `backend/app/api/deps.py`
- **Issue found during PG19 `FORCE RLS` verification:** In `get_current_user_context`, `verify_user_factory_membership(...)` queried `factory_memberships` **before** `set_tenant_context(...)` was called. Under PostgreSQL `FORCE ROW LEVEL SECURITY` (`membership_read` policy) with `operix_app` (`NOSUPERUSER NOBYPASSRLS`) and `ALLOW_TEST_AUTH_FALLBACK=False`, the membership query returned `None` and falsely raised `403 FORBIDDEN_FACTORY`.
- **Fix applied:** Added `set_tenant_context(db, factory_id=target_factory_id, user_id=user_id)` immediately before `verify_user_factory_membership(...)` inside `get_current_user_context`.

---

## 5. WebSocket & Frontend Integration

### 5.1 WebSocket Consistency
- `alert_created` WebSocket messages and `GET /api/v1/alerts` responses now align cleanly in `Frontend/src/utils/realtimeMerge.js` and `Frontend/src/context/DataContext.jsx` (including `deliveries_count` preservation/merge and deduplication by `id`).

### 5.2 Frontend Changes
- **`Frontend/src/services/alertService.js`** (created) & **`Frontend/src/services/index.js`** (modified): Added `alertService.listAlerts(params)` (`GET /api/v1/alerts`) and `alertService.getAlert(alertId)` (`GET /api/v1/alerts/{alertId}`).
- **`Frontend/src/utils/realtimeMerge.js`** (modified): Updated `mergeRealtimeAlert` to preserve `deliveries_count`.
- **`Frontend/src/context/DataContext.jsx`** (modified): Wired `alerts` state to `alertService.listAlerts({ limit: 50, offset: 0 })` alongside existing factory datasets and live `alert_created` WS merges.
- **`Frontend/src/pages/alerts/AlertsPage.jsx`** (rewritten):
  - Displays real alerts from `GET /api/v1/alerts` with loading, empty, and error states.
  - Supports server-backed filters (`severity`, `status`, `camera_id`) and pagination (`limit=20`, `offset`).
  - Fetches full alert details (`GET /api/v1/alerts/{alert_id}`) including linked incident, events, and `AlertDelivery` records.
  - Shows an honest status notice explaining that alert-level `acknowledge`/`resolve` actions are not exposed because the database schema only supports `pending`, `dispatched`, and `failed` statuses.

---

## 6. Verification Results (All Executed After Final Edits)

### 6.1 PostgreSQL 19.0 `FORCE ROW LEVEL SECURITY` Suite
- **Environment:** Ephemeral PostgreSQL 19.0 cluster (`alembic upgrade head` `0000 -> 0004`, non-superuser role `operix_app` with `NOSUPERUSER NOBYPASSRLS`).
- **Command:** `pytest backend/tests/test_alerts_api_force_rls.py backend/tests/test_postgresql_force_rls.py backend/tests/test_phase_4_2_e2e.py -v`
- **Result:** **8 passed, 2 warnings in 11.21s**
  - `test_alerts_rest_api_force_rls_isolation_and_details` PASSED (verifies Factory A/B isolation, `404` on cross-tenant `GET /api/v1/alerts/{id}`, filters, pagination, and full `AlertDetailResponse` with `deliveries`, `events`, and `incident`)
  - `test_pg_force_rls_enabled_and_non_bypass_role` PASSED
  - `test_pg_rls_cross_factory_isolation_and_no_context_leak` PASSED
  - `test_pg_event_lifecycle_incident_alert_dedup_and_fall_states` PASSED
  - `test_pg_rollback_and_no_ws_on_failure` PASSED
  - `test_tc01_tc04_tc05_ppe_e2e_ws_and_isolation` PASSED
  - `test_tc02_fall_started_ongoing_ended_e2e` PASSED
  - `test_tc03_offline_queue_restart_and_recovery_e2e` PASSED

### 6.2 Backend SQLite Regression Suite
- **Command:** `$env:OPERIX_REJECT_PRODUCTION_DB="1"; python -m pytest backend/tests/test_edge_agent_events.py backend/tests/test_event_incident_integration.py backend/tests/test_events.py backend/tests/test_webrtc_streaming.py -v`
- **Result:** **31 passed, 4 warnings in 2.72s**

### 6.3 Frontend Unit Tests & Production Build
- **Command:** `Push-Location Frontend; node --test tests/phase_4_1c.test.mjs; npm run build; Pop-Location`
- **Unit Tests:** **4 passed, 0 failed** (`tests/phase_4_1c.test.mjs`)
- **Production Build:** `vite build` succeeded (`1673 modules transformed`, built in `6.17s`)

---

## 7. Remaining Limitations & Next Decisions

1. **Alert Acknowledgement / Resolution Schema Gap:** `AlertStatus` (`pending`, `dispatched`, `failed`) and `alerts` table columns (`acknowledged_by`, `acknowledged_at`, `resolved_by`, `resolved_at`) do not currently exist. Adding `POST /api/v1/alerts/{alert_id}/acknowledge` and `POST /api/v1/alerts/{alert_id}/resolve` requires an approved Alembic migration first.
2. **Deployment:** Per Phase 4.3B rules, no changes were committed, pushed, or deployed to Fly.io, Vercel, or Neon.

# Operix — Phase 4.1A: Critical Backend Event Lifecycle & PostgreSQL RLS Fix Report

**Date:** 2026-12-15  
**Scope:** Phase 4.1A Backend fixes only (RLS tenant context, transaction boundaries, and Event -> Rule -> Incident -> Alert -> AlertDelivery lifecycle).  
**Safety Compliance:** Zero Frontend edits, zero Edge Agent edits, zero model weight changes, zero production Neon/Fly.io/Vercel changes, zero migrations executed, zero Git commits/pushes.

---

## 1. Exact Modified Files

1. **`backend/app/api/v1/endpoints/events.py`**
   - Added `set_tenant_context(db, factory_id=factory_id)` at the start of `ingest_single_event` (`POST /api/v1/events/ingest`), `ingest_frame_result` (`POST /api/v1/events/batch`), `list_events` (`GET /api/v1/events`), and `get_event` (`GET /api/v1/events/{event_id}`).
   - Narrowed `list_events` and `get_event` exception handling from broad `except Exception:` to `except (OperationalError, InterfaceError):` so RLS/tenant-context or SQL errors are never silently masked as empty lists or `404`.
2. **`backend/app/services/event_service.py`**
   - **Single-Transaction RLS Design:** Added `set_tenant_context(db, factory_id=factory_id)` at the start of the DB block in `EventService.ingest_event()`, replaced the premature `db.commit()` after `INSERT ... ON CONFLICT (id) DO NOTHING` with `db.flush()`, and kept `db.get(Event, ...)`, `RuleEvaluationService.evaluate_event()`, and `_process_matched_rule_lifecycle()` inside the **same transaction** before one final `db.commit()`.
   - **No Silent Error Swallowing:** Removed the `except Exception` swallow around rule evaluation; any `SQLAlchemyError` or lifecycle failure now triggers `db.rollback()` and re-raises. If `db.get(Event, ...)` returns `None` after flush, raises `RuntimeError` immediately rather than silently skipping rule evaluation.
   - **Complete Event Lifecycle (`_process_matched_rule_lifecycle`):**
     - Reuses `IncidentService.create_incident()` when `matched_count > 0` and no open `Incident` (`state != RESOLVED`) exists for `(factory_id, event_type, camera_id)` within `_INCIDENT_DEDUP_WINDOW_S = 60s`.
     - Links `persisted_event.incident_id` to the new or existing open `Incident` and updates `last_event_at` / escalates `severity`.
     - Handles `started` / `ongoing` / `ended` fall semantics: `"ended"` links to the open `Incident` and updates `last_event_at` without creating duplicate incidents or alerts.
     - When a new `Incident` is created and `should_notify=True`, creates an `Alert` (`status=PENDING`) and queues `AlertDelivery` rows (`status=QUEUED`) for enabled `NotificationTarget`s whose `min_severity` is met (setting `incident.state = ALERT_PENDING` when targets match).
     - Broadcasts `safety_event`, `incident_created`, and `alert_created` via `ws_manager.broadcast_to_factory()` **post-commit**.
     - Does **not** create fake `EvidenceFile` records.
3. **`backend/app/services/rule_evaluation_service.py`**
   - Added `"fall_duration_s"` to `_extract_duration_seconds()` alongside `"duration_s"`, `"duration_seconds"`, and `"duration"`.
4. **`backend/tests/test_edge_agent_events.py`**
   - Expanded tests to verify `Incident`, `Alert`, and `AlertDelivery` creation on matching rules, no `Incident`/`Alert` on non-matching rules, single-incident/single-alert deduplication across fall `started` + `ended`, and `set_tenant_context` invocation in both `EventService.ingest_event` and `GET /api/v1/events`.
5. **`backend/tests/test_event_incident_integration.py`**
   - Added `NotificationTarget.__table__` and `AlertDelivery.__table__` to `setup_integration_tables` and updated `test_websocket_broadcast_contains_rule_incident_and_notify_payload` to assert all 3 post-commit broadcasts (`safety_event`, `incident_created`, `alert_created`).

---

## 2. Transaction & RLS Design Explanation

- PostgreSQL `set_tenant_context(session, factory_id)` executes `SELECT set_config('app.factory_id', :factory_id, true)` (`is_local = true`, transaction-scoped).
- Previously, `EventService.ingest_event()` committed immediately after `INSERT ... ON CONFLICT DO NOTHING`, terminating the transaction and clearing `app.factory_id` before `db.get(Event, ...)` and `RuleEvaluationService.evaluate_event()`.
- Now, `events.py` endpoints establish `set_tenant_context(db, factory_id)` upfront, and `EventService.ingest_event()` re-establishes `set_tenant_context` and holds **Event persistence -> Rule evaluation -> Incident creation/linking -> Alert & AlertDelivery generation** in a single atomic transaction using `db.flush()`, committing once at the end and rolling back all writes on any error.

---

## 3. Test Results

Command executed (isolated SQLite with `OPERIX_REJECT_PRODUCTION_DB=1`):
```powershell
$env:OPERIX_REJECT_PRODUCTION_DB="1"; python -m pytest backend/tests/test_edge_agent_events.py backend/tests/test_event_incident_integration.py backend/tests/test_events.py backend/tests/test_webrtc_streaming.py -v
```
Result: **30 passed, 0 failed** (`3.44s`):
- `backend/tests/test_edge_agent_events.py`: **10/10 passed** (valid PPE event -> Incident + Alert, invalid agent auth `401`, missing/disabled/cross-factory camera `403`, duplicate `event_id` idempotency, fall `started`+`ended` single Incident + Alert + AlertDelivery, non-matching rule creates 0 Incidents/Alerts, `set_tenant_context` verified, rate limit `429`, `/events/ingest` & `/batch` unchanged, DB rollback on error).
- `backend/tests/test_event_incident_integration.py`: **5/5 passed** (rule evaluation integration, duplicate skip, 3-message WS broadcast payload, incident propagation, alert safety without incident).
- `backend/tests/test_events.py`: **14/14 passed**.
- `backend/tests/test_webrtc_streaming.py`: **1/1 passed**.

### PostgreSQL RLS Validation Limitation
- **NOT VERIFIED against live PostgreSQL `FORCE ROW LEVEL SECURITY`:** No local PostgreSQL server (`psql`) is installed and the local Docker Desktop engine is not running (`//./pipe/docker_engine` unavailable). All 30 tests ran on isolated SQLite (`set_tenant_context` is verified via call-site assertions and transaction-boundary inspection, while PostgreSQL `FORCE ROW LEVEL SECURITY` runtime enforcement must still be verified against an isolated PostgreSQL instance).

---

## 4. Remaining Evidence & Pipeline Blockers

1. **Visual Evidence Capture (`EvidenceFile`):** `EventService` intentionally does not create fake `EvidenceFile` records. `EdgeAgent` does not yet capture JPEG snapshots or short clips on violation events and upload them to `POST /api/v1/evidence/upload`.
2. **Notification Dispatch Worker:** `Alert` (`pending`) and `AlertDelivery` (`queued`) records are now persisted, but no background worker dispatches SMS/WhatsApp/Telegram deliveries yet.
3. **PostgreSQL `FORCE ROW LEVEL SECURITY` Verification:** Must be executed against an isolated local/staging PostgreSQL instance with `Operix_Core_MVP_schema.sql` applied.

Phase 4.1A is complete. Awaiting approval before proceeding to Phase 4.1B (EdgeAgent & AI fixes) or Phase 4.2.

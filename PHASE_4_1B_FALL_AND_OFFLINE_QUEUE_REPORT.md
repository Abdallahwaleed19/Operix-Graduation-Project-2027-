# Operix — Phase 4.1B: Fall Ended + Reliable Offline Event Delivery Report

**Date:** 2026-12-15  
**Scope:** Phase 4.1B only — Fall `"ended"` lifecycle end-to-end resolution and SQLite-backed persistent, non-blocking offline event delivery.  
**Safety Compliance:** Zero Frontend edits, zero model weight edits, zero production Neon/Fly.io/Vercel changes, zero production migrations, zero Git commits/pushes.

---

## 1. Files Changed and Added

### Added Files
1. **`EdgeAgent/communication/offline_queue.py`** — `SQLiteOfflineQueue` & `QueuedEventRecord` (WAL-mode SQLite persistent FIFO queue + `dead_letter_events` table).
2. **`EdgeAgent/communication/event_dispatcher.py`** — `AsyncEventDispatcher` (bounded handoff `queue.Queue` + dedicated background delivery thread `edge-event-dispatcher`).
3. **`PHASE_4_1B_FALL_AND_OFFLINE_QUEUE_REPORT.md`** — This report.

### Modified Files
1. **`AI/adapters/fall_adapter.py`** — Added `"fall_ended"` to `_FALL_LABELS`, bypassed `min_confidence` drop for `"ended"` transitions, and ensured `metadata["event_state"] = "ended"` is preserved.
2. **`backend/app/services/event_service.py`** — Updated `_process_matched_rule_lifecycle()` so `event_state == "ended"` for `EventType.FALL` resolves (`IncidentState.RESOLVED`, sets `resolved_at`) ONLY the matching active fall `Incident` for `(factory_id, camera_id)` and stages an `incident_updated` WebSocket broadcast.
3. **`EdgeAgent/communication/backend_client.py`** — Replaced in-memory `deque(maxlen=200)` with `SQLiteOfflineQueue`, added HTTP `429` `Retry-After` parsing + bounded exponential backoff (`2s -> 60s`), moved permanent 4xx errors (`400 <= code < 500 and code != 429`) to `dead_letter_events`, and released all locks before `_post_json` network I/O.
4. **`EdgeAgent/app/config.py`** — Added `offline_queue_db` (`EDGE_OFFLINE_QUEUE_DB`, default `EdgeAgent/.edge_offline_queue.db`) and increased default `max_offline_queue` to `2000`.
5. **`EdgeAgent/app/main.py`** — Wired `queue_db_path=cfg.offline_queue_db` into `BackendClient` and `AsyncEventDispatcher` into `EdgeAIWorker(..., on_events=...)` with clean `event_dispatcher.stop()` + `client.close()` on shutdown.
6. **`.gitignore`** — Added `EdgeAgent/.edge_offline_queue.db*`.
7. **Tests:** `AI/tests/test_multi_model_integration.py`, `EdgeAgent/tests/test_edge_event_delivery.py`, `backend/tests/test_edge_agent_events.py`, `backend/tests/test_postgresql_force_rls.py`.

---

## 2. Exact Fall Lifecycle Behavior (Before vs. After)

- **Before:**
  - `FallDetectionProvider.predict()` emitted `"label": "fall_ended"`, which `FallAdapter` silently dropped because `_FALL_LABELS` only accepted `{"fall", "person_fallen", "man_down"}`.
  - In `EventService._process_matched_rule_lifecycle()`, `event_state == "ended"` only linked `Event.incident_id` and updated `last_event_at`, leaving the active fall `Incident` open indefinitely (`detected`/`alert_pending`).
- **After:**
  - `FallAdapter` accepts `"fall_ended"` (preserving `event_id`, `event_state="ended"`, `fall_duration_s`, `track_id`, timestamps).
  - `EventService._process_matched_rule_lifecycle()` matches ONLY the open `Incident` (`state != RESOLVED`) for `(factory_id, EventType.FALL, camera_id)`:
    - `started`: creates `Incident` (unless one is already open within `60s`) + `Alert` + `AlertDelivery` (if `should_notify=True`).
    - `ongoing`: links to the open `Incident` without creating duplicate incidents/alerts.
    - `ended`: links `Event.incident_id`, updates `last_event_at`, sets `Incident.state = IncidentState.RESOLVED` and `Incident.resolved_at = detected_at`, and emits `incident_updated` post-commit.
    - Missing/already-closed incidents or `ended` events from another camera/factory are safely ignored without creating duplicates or closing unrelated incidents.

---

## 3. Persistent Queue Design & Storage Location

- **Implementation:** `SQLiteOfflineQueue` (`EdgeAgent/communication/offline_queue.py`) using SQLite (`WAL` journal mode, `synchronous=NORMAL`).
- **Default Storage Location:** `EdgeAgent/.edge_offline_queue.db` (configurable via `EDGE_OFFLINE_QUEUE_DB`; defaults to `:memory:` when `queue_db_path=None` in unit tests).
- **Tables:**
  - `queued_events (seq, path, event_id, payload_json, attempts, next_retry_at, last_error, created_at)` — preserves original `event_id` across restarts and retries.
  - `dead_letter_events (seq, path, event_id, payload_json, status_code, error_message, failed_at)` — stores permanent 4xx failures visibly without blocking valid events.

---

## 4. Retry / Backoff Behavior by HTTP Status

| Condition / Status | Behavior |
|---|---|
| **HTTP 2xx** | Item deleted (`ack`) from `queued_events`; backoff reset to `0s`. |
| **HTTP 429 (`Too Many Requests`)** | **Retryable.** Respects `Retry-After` header (clamped `1s..120s`), else exponential backoff `min(60s, 2 * 2^attempts)`. |
| **HTTP 5xx, `URLError`, `TimeoutError`, `OSError`** | **Retryable.** Bounded exponential backoff `2s -> 4s -> 8s -> 16s -> 32s -> 60s`. Preserves original `event_id`. |
| **Permanent 4xx (`400`, `401`, `403`, `404`, `422`)** | Moved to `dead_letter_events`, logged at `ERROR`, `permanent_failures_count` incremented, `last_permanent_error` recorded; **not retried infinitely** and does not block other valid events. |

---

## 5. Queue Overflow Policy

- When `queued_events` count reaches `max_offline_queue` (default `2000`):
  - **No silent dropping/overwriting of existing queued events.**
  - `enqueue()` logs an `ERROR`, increments `overflow_count`, sets `last_error`, and returns `False`, preserving all previously queued events in FIFO order.

---

## 6. Threading & Non-Blocking Design

- `EdgeAIWorker` invokes `AsyncEventDispatcher.enqueue_events(evs)` using non-blocking `queue.Queue(maxsize=500).put_nowait()` (spilling directly to `SQLiteOfflineQueue` if handoff is full).
- Dedicated daemon thread `edge-event-dispatcher` consumes events and calls `BackendClient.submit_cv_event(ev)`.
- `BackendClient.flush_queue()` fetches due items (`next_retry_at <= now`) under `SQLiteOfflineQueue._lock`, **releases the lock before `_post_json`**, and re-acquires only to `ack`, `reschedule`, or `move_to_dead_letter`.
- On graceful shutdown: `EdgeAIWorker.stop()` -> `AsyncEventDispatcher.stop()` drains remaining handoff events to SQLite -> `flush_queue(force=True)` attempts final delivery; any undelivered items remain safely persisted on disk for next startup.

---

## 7. Test Commands & Actual Results

1. **EdgeAgent + AI Suite:**
   ```powershell
   python -m pytest EdgeAgent/tests AI/tests -v
   ```
   - **Result:** **24 passed, 1 skipped, 0 failed** (`0.74s`).
   - Note: `AI/tests/test_multi_model_integration.py::test_fall_provider_per_camera_isolation_and_reset` was skipped in default Python 3.14 because `ultralytics` runs in the isolated `operix-cv-fall`/`operix-cv-ppe` venv.
   - Covered: `FallAdapter` `fall_ended` + `fall_duration_s`, SQLite persistence across restart, recovery flush, HTTP `429` `Retry-After` + `500` backoff, `401`/`403` dead-letter isolation, explicit overflow policy, concurrent producers, graceful shutdown, and non-blocking `EdgeAIWorker` inference.

2. **Backend SQLite Regression & Fall Lifecycle Suite:**
   ```powershell
   $env:OPERIX_REJECT_PRODUCTION_DB="1"; python -m pytest backend/tests/test_edge_agent_events.py backend/tests/test_event_incident_integration.py backend/tests/test_events.py backend/tests/test_webrtc_streaming.py -v
   ```
   - **Result:** **31 passed, 0 failed** (`2.03s`).
   - Covered: `started -> ongoing -> ended`, `started -> ended`, duplicate `started`/`ended`, `ended` after closed, cross-camera/cross-factory isolation, malformed/missing `fall_duration_s`.

3. **PostgreSQL 19.0 `FORCE ROW LEVEL SECURITY` Regression Suite:**
   ```powershell
   $env:PATH = "C:\Program Files\PostgreSQL\19\bin;$env:PATH"
   $env:PSYCOPG_IMPL = "python"
   $env:OPERIX_TEST_PG_ADMIN_URL = "postgresql+psycopg://operix_admin@127.0.0.1:55432/operix_rls_test"
   $env:OPERIX_TEST_PG_URL = "postgresql+psycopg://operix_app@127.0.0.1:55432/operix_rls_test"
   $env:OPERIX_REJECT_PRODUCTION_DB = "1"
   python -m pytest backend/tests/test_postgresql_force_rls.py -v
   ```
   - **Result:** **4 passed, 0 failed** (`1.44s`) against ephemeral PostgreSQL 19.0 (`operix_app` `NOSUPERUSER NOBYPASSRLS`, `FORCE ROW LEVEL SECURITY` active), verifying `IncidentState.RESOLVED` + `resolved_at` after `ended` and full cross-factory RLS isolation.

---

## 8. Known Limitations & Unresolved Risks

1. **Concurrent Open-Incident Race:** Concurrent `started` events for the same `(factory_id, camera_id, event_type)` arriving simultaneously before commit still lack `SELECT ... FOR UPDATE` / advisory locking.
2. **Evidence & Notification Dispatch:** `EdgeAgent` snapshot/clip upload to `/api/v1/evidence/upload` and background `AlertDelivery` workers remain for subsequent phases.
3. **Frontend Live AI & Fall State UI:** `Frontend/` was not modified in Phase 4.1B and still needs Phase 4.2/4.3 updates to render real bounding boxes, `started`/`ended` fall state, and `/alerts` / `/events` views.

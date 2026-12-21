# Operix — Phase 3.0C: Secure Backend Event Integration Report

**Date:** 2026-12-14  
**Scope:** Phase 3.0C only — Secure Edge Agent AI Event Ingestion (`POST /api/v1/edge/agent/events`), Backend `EventService`/`RuleEvaluationService` reuse, and EdgeAgent offline-queued delivery with exponential backoff.  
**Database / Deployment Impact:** Zero schema changes, zero Alembic migrations, zero production Neon/Fly.io/Vercel/Git changes.

---

## 1. Exact Changed & Added Files

### Modified Files
1. **`backend/app/api/v1/endpoints/edge_agents.py`**
   - Added `POST /api/v1/edge/agent/events` (`ingest_edge_agent_event`).
   - Enforces `require_edge_agent_auth` (`X-Agent-Id` + `X-Agent-Key`).
   - Enforces thread-safe per-agent sliding-window rate limiting (`EDGE_EVENT_RATE_LIMIT = 120` requests per `EDGE_EVENT_RATE_WINDOW_S = 60.0` seconds, returning `429 Too Many Requests`).
   - Validates `camera_id` UUID (`422` if invalid) and verifies `Camera.id == camera_uuid`, `Camera.factory_id == agent.factory_id`, and `Camera.is_active == True` (`403 Forbidden` if missing, disabled, or cross-factory).
   - Delegates directly to `EventService.ingest_event(event_in=event_in, factory_id=agent.factory_id, db=db, broadcast=True)` (`201 Created`).
2. **`EdgeAgent/communication/backend_client.py`**
   - Added `threading.Lock` (`_queue_lock`) for thread-safe offline queue access across worker and heartbeat threads.
   - Added exponential retry backoff (`2s -> 4s -> 8s -> ... -> 30s` cap) when `respect_backoff=True`, plus `flush_queue(force: bool = False)`.
   - Added `submit_cv_event(event_payload)` posting to `/api/v1/edge/agent/events` via `post_with_queue(..., respect_backoff=True)`.
   - Preserved legacy `send_heartbeat`, `report_camera_statuses`, `submit_discovery_results`, and `report_stream_statuses` behavior (`respect_backoff=False` by default).
3. **`EdgeAgent/app/main.py`**
   - Wired `EdgeAIWorker(..., on_events=...)` callback to call `client.submit_cv_event(ev)` for every emitted AI event.
   - Added `client.flush_queue(force=True)` in the `finally:` shutdown block.

### Added Files
1. **`PHASE_3_0C_BACKEND_EVENT_INTEGRATION_AUDIT.md`** — Pre-implementation audit of Backend event ingestion, auth, and EdgeAgent delivery contracts.
2. **`backend/tests/test_edge_agent_events.py`** — 8 isolated SQLite integration & security tests for `POST /api/v1/edge/agent/events`.
3. **`EdgeAgent/tests/test_edge_event_delivery.py`** — 4 unit/integration tests for `submit_cv_event`, offline queue, exponential backoff, recovery flush, and non-blocking `EdgeAIWorker` delivery.
4. **`PHASE_3_0C_BACKEND_EVENT_INTEGRATION_REPORT.md`** — This report.

---

## 2. API Contract (`POST /api/v1/edge/agent/events`)

- **Auth Headers:** `X-Agent-Id: <uuid>`, `X-Agent-Key: <agent_secret>`
- **Request Body (`CVEventIngest`):**
  - `event_id` (UUIDv4, idempotency key)
  - `event_type` (`"ppe_violation"`, `"potential_fall"`, etc., mapped via `CV_TO_DB_EVENT_TYPE`)
  - `event_state` (`"started"` | `"ongoing"` | `"ended"`)
  - `module` (e.g. `"ppe_detection"`, `"fall_detection"`)
  - `camera_id` (UUID of camera owned by `agent.factory_id`)
  - `timestamp` (ISO-8601 UTC timestamp)
  - `frame_index`, `frame_size` (`[w, h]`), `bbox` (`[x1, y1, x2, y2]`), `track_id`, `confidence`, `attributes`
- **Response (`201 Created`):** `APIResponse[EventIngestResponse]`
  - `status`: `"success"`
  - `data`: `event_id`, `status` (`"ingested"` or `"duplicate_ignored"`), `event_type`, `broadcast`, `persisted`, `rule_id`, `matched_rules_count`, `should_notify`
- **Error Responses:**
  - `401 Unauthorized` — missing/invalid `X-Agent-Id` or `X-Agent-Key`
  - `403 Forbidden` — non-existent camera, disabled camera (`is_active=False`), or cross-factory camera
  - `422 Unprocessable Entity` — malformed UUID or invalid `CVEventIngest` schema
  - `429 Too Many Requests` — per-agent sliding-window rate limit exceeded

---

## 3. Test & Verification Results

### Backend Tests (Python 3.14.10, `OPERIX_REJECT_PRODUCTION_DB=1`, isolated SQLite)
Command:
```powershell
$env:OPERIX_REJECT_PRODUCTION_DB="1"; python -m pytest backend/tests/test_edge_agent_events.py backend/tests/test_webrtc_streaming.py backend/tests/test_events.py -v
```
Result: **23 passed, 0 failed** (`1.54s`):
- `test_edge_agent_events.py` (**8/8 passed**):
  1. `test_valid_edge_agent_ppe_event_and_rule_evaluation` — `201`, normalized `bbox_*`, `RuleEvaluationService` matched `SafetyRule` (`rule_id`, `matched_rules_count=1`, `should_notify=True`).
  2. `test_invalid_agent_credentials_rejected` — `401` on wrong/missing agent credentials.
  3. `test_unauthorized_disabled_and_cross_factory_camera_rejected` — `403` on missing, disabled, and cross-factory cameras.
  4. `test_duplicate_event_id_is_idempotent` — duplicate `event_id` returns `status="duplicate_ignored"`, `broadcast=False`, single `events` row.
  5. `test_fall_detection_started_and_ended_events` — `potential_fall` `started` and `ended` both stored under `EventType.FALL`.
  6. `test_rate_limit_enforced` — `429` returned after exceeding `EDGE_EVENT_RATE_LIMIT`.
  7. `test_existing_cv_endpoints_unchanged` — `/api/v1/events/ingest` and `/api/v1/events/batch` still require `X-Camera-Key` (`401 MISSING_CAMERA_KEY`).
  8. `test_database_rollback_on_service_error` — zero partial rows left when `EventService.ingest_event` raises.
- `test_webrtc_streaming.py` (**1/1 passed**).
- `test_events.py` (**14/14 passed**).

### EdgeAgent & AI Tests (Python 3.14.10)
Command:
```powershell
python -m pytest EdgeAgent/tests AI/tests -v
```
Result: **21 passed, 1 skipped, 0 failed** (`0.59s`):
- `EdgeAgent/tests/test_edge_agent.py` (**8/8 passed**).
- `EdgeAgent/tests/test_edge_ai_integration.py` (**4/4 passed**).
- `EdgeAgent/tests/test_edge_event_delivery.py` (**4/4 passed**):
  - `test_submit_cv_event_success`
  - `test_offline_queue_exponential_backoff_and_recovery_flush`
  - `test_client_4xx_error_not_queued`
  - `test_ai_worker_delivers_events_via_backend_client_without_blocking`
- `AI/tests/test_ai_pipeline.py` (**3/3 passed**).
- `AI/tests/test_multi_model_integration.py` (**2 passed, 1 skipped** — `test_fall_provider_per_camera_isolation_and_reset` skipped in default Python 3.14 because `ultralytics`/CUDA weights run in the isolated `operix-cv-fall` / `operix-cv-ppe` venvs).

---

## 4. Database Impact & Remaining Notes

- **Database Schema Impact:** None. `events` already supports UUIDv4 `id` idempotency, `factory_id`, `camera_id`, `rule_id`, `event_type`, `detected_at`, `confidence`, `track_ref`, `bbox_*`, and `details` JSONB.
- **Unchanged Components:** `backend/app/api/v1/endpoints/events.py`, `Frontend/`, Neon DB, Alembic migrations, and Git state remain untouched.
- **Ready for Review:** Phase 3.0C is complete and awaiting approval before any commit, push, or deployment.

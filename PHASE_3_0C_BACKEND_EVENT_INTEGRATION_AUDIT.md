# Operix — Phase 3.0C: Backend Event Integration Audit

**Date:** 2026-12-14  
**Scope:** Direct code audit of Backend event ingestion, Edge Agent authentication, `EventService`, `RuleEvaluationService`, `Incident`/`Evidence`/`Alert` models, and `EdgeAgent/communication/backend_client.py`.

---

## 1. Existing Event Ingestion & Auth Findings

- **`POST /api/v1/events/ingest` & `POST /api/v1/events/batch` (`backend/app/api/v1/endpoints/events.py:29-81`):**
  - Protected by `Depends(require_cv_producer_auth)` (`X-Camera-Key` constant-time match against `settings.DEFAULT_CV_API_KEY` + `X-Factory-Id`).
  - Delegates to `EventService.ingest_event()` / `EventService.ingest_batch()`.
  - **Preservation Decision:** Both endpoints and `require_cv_producer_auth` remain completely untouched.
- **Edge Agent Auth (`backend/app/api/deps.py:169-247`):**
  - `require_edge_agent_auth` validates `X-Agent-Id` + `X-Agent-Key` (SHA-256 hashed), executes `public.authenticate_edge_agent` on PostgreSQL (`FORCE RLS`), sets `set_tenant_context(db, factory_id=agent.factory_id)`, and returns the `EdgeAgent` ORM instance.
- **Camera-to-Factory Ownership (`backend/app/models/operational.py`):**
  - `Camera` has `id` (UUID PK) and `factory_id` (UUID FK `factories.id`), plus `is_active: bool`.
  - No database schema change or Alembic migration is required: `events` (`Event` model) already stores `id` (client-supplied UUIDv4), `factory_id`, `camera_id`, `rule_id`, `event_type`, `detected_at`, `confidence`, `track_ref`, `bbox_x/y/w/h`, and `details` (JSONB).
- **`EventService` & `RuleEvaluationService` (`backend/app/services/event_service.py`, `rule_evaluation_service.py`):**
  - `EventService.ingest_event()` maps `CV_TO_DB_EVENT_TYPE` (`ppe_violation`, `potential_fall` → `EventType.FALL`, etc.), normalizes `[x1, y1, x2, y2]` + `frame_size` to `[0..1]`, performs atomic `ON CONFLICT (id) DO NOTHING` idempotency, commits `Event`, runs `RuleEvaluationService.evaluate_event()`, and broadcasts `safety_event` via `ws_manager`.
  - `Incident` and `Alert` models are linked to `Event.incident_id` (not auto-created by `EventService.ingest_event()`); `EvidenceFile` links to `event_id` via `evidence.py`.

---

## 2. Edge Agent `BackendClient` Audit (`EdgeAgent/communication/backend_client.py`)

- `BackendClient` already implements `build_agent_auth_headers()` (`X-Agent-Id`, `X-Agent-Key`) and `post_with_queue()` / `flush_queue()` backed by `collections.deque(maxlen=max_offline_queue)` (default `200`).
- **Concurrency Gap Found:** `_offline_queue` lacked a `threading.Lock`. Because `EdgeAIWorker` runs in its own daemon thread while `main()` runs heartbeat/stream sync in the main thread, concurrent `post_with_queue()` / `flush_queue()` calls must be synchronized with a `threading.Lock`.
- **Rate Limiting & Payload Cap:** `POST /api/v1/edge/agent/events` should enforce per-agent sliding-window rate limiting (`429 Too Many Requests` on flood) and strict camera UUID + factory ownership validation (`403 Forbidden` if camera does not belong to `agent.factory_id` or is disabled).

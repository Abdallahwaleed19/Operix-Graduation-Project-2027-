# Operix — Phase 4.0: Full System End-to-End Integration Audit

**Date:** 2026-12-15  
**Scope:** Read-only, evidence-based audit across Backend, Edge Agent, AI Inference, Frontend, and PostgreSQL Database/Migrations.  
**Safety Compliance:** Zero source code changes, zero database modifications/migrations, zero deployments, zero Git commits/pushes.

---

## 1. Executive Summary & Readiness Verdict

Individual subsystems are implemented and tested in isolation (`Phase 1`–`Phase 3.0C`), **but the full end-to-end automated pipeline from AI detection to Incident/Alert/Frontend Live Display is NOT yet complete**.

### Critical Blockers Preventing Full E2E Flow Today
1. **No Event -> Incident -> Alert -> Notification Pipeline (`Backend`):** `EventService.ingest_event()` + `RuleEvaluationService.evaluate_event()` only persist the `events` row, set `Event.rule_id`, and write `details["rule_evaluation"]`. Nothing automatically creates `Incident`, `Alert`, `AlertDelivery`, or `EvidenceFile` rows.
2. **PostgreSQL RLS Transaction Break Mid-Ingestion (`Backend`):** `set_tenant_context()` sets `app.factory_id` transaction-locally (`is_local=true`). `EventService.ingest_event()` calls `db.commit()` (`event_service.py:139`) right after inserting the event, terminating the transaction. The subsequent `db.get(Event, ...)` (`line 171`) and `RuleEvaluationService.evaluate_event()` (`lines 174-194`) run in a **new transaction with `app.factory_id = NULL`**, causing PostgreSQL `FORCE ROW LEVEL SECURITY` to hide the event and skip rule evaluation silently.
3. **`events.py` Missing `set_tenant_context()` (`Backend`):** `POST /api/v1/events/ingest`, `POST /api/v1/events/batch`, `GET /api/v1/events`, and `GET /api/v1/events/{event_id}` use `Depends(get_db)` without `set_tenant_context()`, causing PostgreSQL RLS to reject writes and return empty `[]` / `404` on reads (`GET /api/v1/events` also lacks JWT user auth).
4. **`FallAdapter` Drops All Fall `"ended"` Events (`AI`):** `FallDetectionProvider.predict()` emits `"label": "fall_ended"` for ended falls, while `FallAdapter._FALL_LABELS` (`AI/adapters/fall_adapter.py:7,28`) only accepts `{"fall", "person_fallen", "man_down"}`, silently discarding every `"ended"` event.
5. **`BackendClient` Drops HTTP `429` Events (`EdgeAgent`):** `BackendClient.post_with_queue()` and `flush_queue()` treat all `400 <= exc.code < 500` responses as permanent client errors and drop them (`backend_client.py:73,101`), so rate-limited `429` responses from `POST /api/v1/edge/agent/events` are permanently lost instead of backed off and retried.
6. **Frontend Does Not Render Real AI Detections, Events Table, or Alerts (`Frontend`):**
   - `LiveMonitoringPage.jsx:148-151` hardcodes a single static overlay box (`left: '22%', top: '28%', width: '120px', height: '95px'`) and reads non-existent `latestEvent.severity`, ignoring `bbox_x/y/w/h` and `started`/`ended` state.
   - `FactoryOverviewPage.jsx:262` passes `detections={[]}` to `CameraFeedCard`.
   - No Events page, no Alerts page, no `/api/v1/alerts` integration (`Navbar` Bell popover shows unresolved `incidents` only), and no `started`/`ended` fall lifecycle handling.

---

## 2. Backend Audit

### 2.1 Edge Agent Event Endpoint (`backend/app/api/v1/endpoints/edge_agents.py:499-547`)
- **`POST /api/v1/edge/agent/events` (`ingest_edge_agent_event`):**
  - **Auth & RLS:** `require_edge_agent_auth` (`backend/app/api/deps.py:169-247`) authenticates `X-Agent-Id` + `X-Agent-Key` via `SECURITY DEFINER` `public.authenticate_edge_agent(:agent_id, :key_hash)` on PostgreSQL and calls `set_tenant_context(db, factory_id=auth_factory_id)`.
  - **Rate Limiting:** In-memory sliding window `_check_edge_event_rate_limit(agent.id)` (`120` requests / `60.0s`, returning `429`). Note: per-process in-memory only (not shared across multiple workers).
  - **Ownership & Validation:** Parses `camera_id` as UUID (`422` if invalid), verifies `Camera.id == camera_uuid` & `Camera.factory_id == agent.factory_id` (`403`), and `Camera.is_active == True` (`403`).
  - **Delegation:** Calls `await EventService.ingest_event(event_in=event_in, factory_id=agent.factory_id, db=db, broadcast=True)`.

### 2.2 `EventService` & `RuleEvaluationService`
- **`EventService.ingest_event()` (`backend/app/services/event_service.py:76-244`):**
  - Maps `event_type` via `CV_TO_DB_EVENT_TYPE` (`ppe_violation` -> `PPE_VIOLATION`, `potential_fall` -> `FALL`, etc.).
  - Normalizes `[x1, y1, x2, y2]` pixels via `normalize_coordinates()` using `frame_size`.
  - Executes `INSERT ... ON CONFLICT (id) DO NOTHING` (`lines 120-138`) and calls `db.commit()` (`line 139`).
  - On duplicate (`rowcount == 0`), returns `EventIngestResponse(status="duplicate_ignored", broadcast=False, persisted=True, rule_id=existing_rule_id, matched_rules_count=0, should_notify=False)`.
  - On new row, fetches `persisted_event = db.get(Event, event_in.event_id)` (`line 171`), calls `RuleEvaluationService.evaluate_event()`, writes `details_payload["rule_evaluation"]`, and commits (`line 194`).
  - **Broadcasts** `{"type": "safety_event", "factory_id": ..., "data": {...}, "sent_at": ...}` via `ws_manager.broadcast_to_factory()`.
- **`RuleEvaluationService.evaluate_event()` (`backend/app/services/rule_evaluation_service.py:67-215`):**
  - Queries enabled `SafetyRule` rows for `(factory_id, event.event_type)` and `Camera.department_id`.
  - Evaluates scope (`sensor`, `zone`, `department`, `global`), `min_confidence`, `min_duration_s`, and `threshold_value`.
  - Sets `event.rule_id = primary_match.rule_id` and calls `db.flush()`.
  - **Gaps:**
    - **RLS Bug (`event_service.py:139, 171-194`):** `db.commit()` at line 139 drops transaction-local `app.factory_id`; `db.get(Event, ...)` returns `None` on PostgreSQL with `FORCE ROW LEVEL SECURITY`, skipping rule evaluation.
    - **Zone Rules Never Match:** `EventService.ingest_event()` never sets `Event.zone_id`, so zone-scoped `SafetyRule`s always fail with `zone_mismatch`.
    - **Duration Key Mismatch:** `_extract_duration_seconds()` checks `("duration_s", "duration_seconds", "duration")`, whereas fall tests/payloads may send `fall_duration_s`.

### 2.3 Incident, Evidence, and Alert Services & Retrieval APIs
- **Incident Creation:** Only manual via `POST /api/v1/incidents` (`incidents.py:99-123` -> `IncidentService.create_incident()`) or AI Assistant action `create_incident` (`ai_action_service.py:243-302`). `Event.incident_id` is never set during event ingestion.
- **Alert & Notification Delivery:** Only created by AI Assistant `alert`/`request_alert` (`ai_action_service.py:339-404`) when an `incident_id` exists. **No `/api/v1/alerts` or `/api/v1/factories/current/notification-targets` REST endpoints exist**, and **nothing creates or dispatches `AlertDelivery` rows**.
- **Evidence Management:** `POST /api/v1/evidence/upload` (`evidence.py:43-91`) requires an existing `(factory_id, event_id)` in `events`. `GET /api/v1/evidence?incident_id=...` joins `evidence_files` to `events` on `e.incident_id = :incident_id` (`repositories.py:113-157`), so it returns `[]` for CV events that lack `incident_id`.
- **Event Retrieval APIs (`backend/app/api/v1/endpoints/events.py:84-156`):** `GET /api/v1/events` and `GET /api/v1/events/{event_id}` use `get_current_factory_id` without JWT auth and without `set_tenant_context()`, causing PostgreSQL RLS to return `[]` / `404`.
- **WS Payload Inconsistency:** `EventService` and `AIActionService` wrap payload under `"data"`, whereas `IncidentService` (`incident_service.py:88-96, 120-127, 154-161`) puts `incident_id`, `state`, `timestamp` at top level.

---

## 3. Edge Agent & AI Pipeline Audit

### 3.1 FFmpeg Lifecycle & Stream Isolation (`EdgeAgent/streaming/whip_publisher.py`, `stream_manager.py`)
- **Single RTSP Connection:** `build_ffmpeg_whip_command()` uses a single `-i <rtsp_url>` (`-rtsp_transport tcp -an`), publishing WHIP (`-f whip`) and optionally piping raw `bgr24` frames (`640x360`, clamped `0.5–30.0` fps) to `pipe:1`.
- **Thread Safety & Pipe Safety:** `ai-pipe-{camera_id}` reads exact `width * height * 3` bytes and discards partial/EOF frames; `whip-err-{camera_id}` drains `stderr` into `deque(maxlen=30)` to prevent deadlock.
- **Per-Camera Isolation & Cleanup:** `StreamManager` tracks active publishers in `self._active` keyed by `str(camera_id)`, stops removed/disabled cameras, restarts on `rtsp_url`/`whip_url` change or token expiry (`<= 45s`), and calls `on_stream_reset(cam_id)`.
- **Gaps:**
  1. `ReconnectManager.record_success()` is never called in `WHIPCameraPublisher`, so backoff stays escalated (up to `30s`) even after long healthy runs.
  2. `StreamManager` calls `reset_camera(cam_id)` on disable/removal rather than `ai_worker.remove_camera(cam_id)`, leaving an empty queue and unused `FallDetectionModule` instance in memory.
  3. `_needs_restart()` does not check if `publish_token` changed independently of `expires_at`/`whip_url`.

### 3.2 `EdgeAIWorker` & Model Providers (`EdgeAgent/cv/ai_worker.py`, `EdgeAgent/app/main.py`, `AI/`)
- **Configuration:** `EDGE_AI_ENABLED` defaults to `"false"` (`EdgeAgentConfig.ai_enabled = False`). When enabled, `main.py:134-174` loads real weights (`best_repacked.pt` at `2.0 fps`, `yolo26n-pose.pt` at `12.0 fps` on `cuda:0`)—both weight files verified present on disk.
- **Backpressure & Cooldown:** `EdgeAIWorker.enqueue_frame()` uses per-camera `Queue(maxsize=4)` with drop-oldest semantics. `SafetyEventProcessor` applies a `10s` cooldown per `(camera_id, event_type)`, **bypassed** for `worker_fall` with `event_state in ("started", "ended")`.
- **Blockers & Gaps:**
  1. **CRITICAL — `FallAdapter` Drops `"fall_ended"` (`AI/adapters/fall_adapter.py:7,28`):** `FallDetectionProvider` emits `"label": "fall_ended"`, which is rejected by `_FALL_LABELS = {"fall", "person_fallen", "man_down"}`. Stateful `"started"` -> `"ended"` fall tracking is broken.
  2. **Synchronous HTTP in AI Thread (`main.py:160-168`):** `client.submit_cv_event(ev)` runs synchronously inside `edge-ai-worker`, stalling all cameras if TCP/HTTP hangs up to `timeout_s=10.0`.
  3. **Relative Default Weight Paths (`config.py:25-26`):** Launching `EdgeAgent` outside repo root fails unless `EDGE_AI_PPE_WEIGHTS`/`EDGE_AI_FALL_WEIGHTS` are set; AI mode requires the `operix-cv-ppe` venv (`torch`, `ultralytics`, `cv2`, `pandas`).
  4. **No Evidence Capture:** `EdgeAgent` sends JSON events only and never captures/uploads snapshots to `/api/v1/evidence/upload`.

### 3.3 `BackendClient`, Offline Queue, Retry & Acknowledgment (`EdgeAgent/communication/backend_client.py`)
- **Auth Headers:** `build_agent_auth_headers()` injects `X-Agent-Id` and `X-Agent-Key`, matching `require_edge_agent_auth`.
- **Queue & Removal Behavior:** `_offline_queue` is a thread-safe (`_queue_lock`) in-memory `deque(maxlen=200)`. Items are popped (`popleft()`) **only** after HTTP 2xx success or `400 <= code < 500`; `5xx`, `URLError`, `TimeoutError`, and `OSError` keep the item at the head and apply exponential backoff (`2.0s -> 30.0s`) when `respect_backoff=True` (`submit_cv_event`). `main.py:193` calls `client.flush_queue(force=True)` on shutdown.
- **Gaps:**
  1. **HTTP `429` Dropped:** `400 <= 429 < 500` causes permanent event loss on rate limiting.
  2. **In-Memory Only:** Process crash/kill or unreachable backend at shutdown permanently loses queued events; >200 queued events drops oldest silently.
  3. **`_queue_lock` Held During Network I/O:** `flush_queue()` holds `_queue_lock` across synchronous `urlopen` calls, blocking other threads calling `submit_cv_event` or `send_heartbeat`.

---

## 4. Frontend Audit

- **Dashboard (`FactoryOverviewPage.jsx`):** Shows KPIs from `/api/v1/analytics/summary`, `IncidentsShiftChart`, top 5 `incidents`, and up to 3 `CameraFeedCard`s with **hardcoded `detections={[]}`** (`line 262`).
- **Live Monitoring (`LiveMonitoringPage.jsx`, `CameraFeedCard.jsx`, `WebRTCPlayer.jsx`):**
  - WHEP playback (`GET /api/v1/devices/cameras/{id}/stream-info` + SDP POST with Bearer token + `2s–30s` reconnect) works for CCTV cameras (`isThermal === false`).
  - **Overlay Gaps:** Reads `events` (`GET /api/v1/events?limit=30`), takes `camEvents[0]` only, ignores `bbox_x/y/w/h` and `event_state`, renders 1 hardcoded box (`22%, 28%, 120px x 95px`), and references non-existent `latestEvent.severity`.
- **Events & Alerts UI:**
  - **No Events page or table** (`DataContext` fetches `GET /api/v1/events?limit=30` only for `LiveMonitoringPage` count + static card badge).
  - **No Alerts page or `/api/v1/alerts` integration** (`Navbar` Bell popover shows unresolved `incidents`; `factoryService.getNotificationTargets()` is stubbed to `[]`).
- **Incidents (`IncidentsPage.jsx`, `incidentService.js`):** Full CRUD/acknowledge/resolve/evidence modal for `incidents`, but `mapBackendIncident` (`incidentService.js:57-58`) hardcodes `zone: 'Monitored Zone'` and `camera: 'Factory Vision'`.
- **WebSocket (`websocketService.js`, `DataContext.jsx`):** Connects to `/ws/v2/events?ticket=...` (fallback `/ws/events`), receives `safety_event` / `incident` / `alert` messages, and triggers a full 10-request `syncServices()` REST re-fetch rather than rendering live detections/toasts directly.

---

## 5. Database & Schema Audit

- **Core Schema (`DataBase/DDL/Operix_Core_MVP_schema.sql` vs `backend/app/models/`):**
  - `events` supports UUIDv4 `id` idempotency (`ON CONFLICT (id) DO NOTHING`), `factory_id`, `camera_id`, `rule_id`, `incident_id`, `zone_id`, `event_type`, `detected_at`, `confidence`, `track_ref`, `bbox_x/y/w/h`, and `details` JSONB.
  - `incidents`, `alerts`, `alert_deliveries`, `notification_targets`, `evidence_files` (composite FK `(factory_id, event_id)` -> `events`) all exist in SQLAlchemy models and core DDL.
- **Alembic Migration Gaps (`backend/migrations/versions/`):**
  - Only `0001_smart_camera_edge_ai.py`, `0002_edge_rls_auth_fn.py`, and `0003_edge_pairing_requests.py` exist in Alembic.
  - The 20 core MVP tables (`Operix_Core_MVP_schema.sql`) and 5 AI/RAG tables (`Operix_AI_RAG_migration.sql`) are **not** in Alembic; `alembic upgrade head` on an empty database will fail at `0001`.
- **DDL / Model Discrepancies:**
  - `SensorReading` (`sensor_readings`) only pre-creates range partitions for `2026-11` and `2026-12` in `Operix_Core_MVP_schema.sql:227-228` (2027 inserts will fail without new partitions).
  - `models/ai.py` defines ascending indexes vs `DESC` indexes in `Operix_AI_RAG_migration.sql`.

---

## 6. Performance & Reliability Assessment

### Verified Measurements (Single-Camera Synthetic / Static Image)
- **Phase 2 (`PHASE_2_AI_INTEGRATION_REPORT.md`):** `NVIDIA T1200 Laptop GPU` (4 GB VRAM), `operix-cv-ppe` (`Python 3.12.13`, `torch 2.6.0+cu124`, `ultralytics 8.4.220`), `ppe_v1` + `fall_v1` loaded concurrently on static `640x480` image (`imgsz=640`, 20 timed iterations):
  - Combined latency: **`30.64 ms/frame`** (`32.64 FPS`), `0` errors.
  - Peak GPU memory: **`110.90 MB` allocated**, **`130.00 MB` reserved**.
- **Phase 3.0B (`PHASE_3_0B_EDGE_AI_INTEGRATION_REPORT.md`):** Isolated single-camera simulation (`640x360` @ `15 fps`, `ppe` `2.0 fps`, `fall` `12.0 fps`, local MediaMTX `v1.9.3`):
  - Single RTSP connection, WHIP active, `129` frames extracted (`(360, 640, 3)` `uint8` BGR), `50` processed, `77` dropped during ~5s CUDA warm-up, **`104.92 MB`** peak allocated VRAM, FFmpeg crash recovery in `2.0s`.

### Unverified / Estimates (Require Measurement in Phase 4)
- **Multi-camera GPU scaling:** Extrapolating from `30.64 ms/frame` (~32.6 FPS single-stream ceiling), 1–2 cameras at `12 fps` Fall + `2 fps` PPE fit within 4 GB VRAM (~130–250 MB model footprint), whereas 3+ concurrent `12 fps` Fall streams on a single T1200 will saturate GPU compute and rely on `Queue(maxsize=4)` drop-oldest backpressure. *Not yet benchmarked.*
- **Real fall video accuracy & physical camera (`192.168.1.8`) live AI throughput:** *Not yet measured.*
- **Rate limit headroom (`120 req/60s` per agent):** Safe for 1–2 cameras with `10s` cooldown, but multi-camera `started`/`ended` fall bursts or queue flushes can trigger `429`.

---

## 7. Recommended Implementation Sequence

1. **Phase 4.1 — Critical Correctness & RLS Fixes (Backend + AI + EdgeAgent):**
   - Fix `EventService.ingest_event()` transaction-local RLS break (`set_tenant_context` before `db.get` / `RuleEvaluationService`, or execute in single transaction before `db.commit()`).
   - Add `set_tenant_context()` (and JWT auth on `GET /api/v1/events*`) in `backend/app/api/v1/endpoints/events.py`.
   - Fix `FallAdapter` to handle `"fall_ended"` predictions (`event_state="ended"`).
   - Fix `BackendClient` to treat HTTP `429` as retryable with backoff, decouple HTTP delivery from `edge-ai-worker` thread (async sender queue), and release `_queue_lock` during network I/O.
   - Call `ReconnectManager.record_success()` in `WHIPCameraPublisher` and `ai_worker.remove_camera()` in `StreamManager`.
2. **Phase 4.2 — Event -> Incident -> Alert -> Evidence Pipeline (Backend):**
   - Add deterministic Incident auto-creation/linking (`Event.incident_id`) and `Alert` persistence when `SafetyRule` matches (`auto_create_incident` / `should_notify`).
   - Add `GET /api/v1/alerts` and `notification-targets` endpoints (matching Frontend contract) and standardize WS event shapes.
   - Add optional snapshot capture on `EdgeAgent` violation events -> `POST /api/v1/evidence/upload`.
3. **Phase 4.3 — Frontend Live AI & Alert Integration:**
   - Render real normalized `bbox_x/y/w/h` boxes on `CameraFeedCard` / `LiveMonitoringPage`, handle `started` vs `ended` fall state, wire `safety_event` WS toasts/banners without full 10-endpoint `syncServices()` storms, and add Events/Alerts views.
4. **Phase 4.4 — Full End-to-End Verification:**
   - Execute `PHASE_4_0_END_TO_END_TEST_PLAN.md` in isolated test environment.

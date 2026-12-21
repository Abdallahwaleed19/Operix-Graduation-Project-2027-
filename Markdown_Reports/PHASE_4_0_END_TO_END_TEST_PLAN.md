# Operix — Phase 4.0: End-to-End Test Plan (Isolated Environment)

**Date:** 2026-12-15  
**Target Pipeline:**  
`Simulated RTSP Stream -> Edge Agent -> AI Engine -> POST /api/v1/edge/agent/events -> EventService -> RuleEvaluationService -> Incident / Alert -> Frontend Display`

---

## 1. Strict Test Guardrails

- **No production resources:** Do NOT connect to Neon PostgreSQL, Fly.io backend, Vercel frontend, or physical camera `192.168.1.8` unless explicitly approved in a separate live test.
- **No schema/migration changes during test run:** Use an isolated local PostgreSQL instance (initialized from `Operix_Core_MVP_schema.sql` + `Operix_AI_RAG_migration.sql` + `alembic upgrade head`) or isolated SQLite test DB (`OPERIX_REJECT_PRODUCTION_DB=1`). Note: full RLS verification **requires local PostgreSQL** (`FORCE ROW LEVEL SECURITY` is inactive on SQLite).
- **Synthetic media only:** Loop local test images/videos via FFmpeg RTSP server into local MediaMTX `v1.9.3`.

---

## 2. Test Prerequisites

| Component | Prerequisite | Notes |
|---|---|---|
| **Database** | Isolated local PostgreSQL 16 (recommended for RLS) or SQLite | Seeded with 2 factories (`f1`, `f2`), 1 test user (`factory_admin`), 1 `EdgeAgent` (`f1`), 3 cameras (`cam1_active` in `f1`, `cam2_active` in `f1`, `cam_f2` in `f2`), and `SafetyRule`s for `ppe_violation` & `fall`. |
| **MediaMTX** | Local `infra/mediamtx/bin/mediamtx.exe` (`v1.9.3`) | Bound to `127.0.0.1:8554` (RTSP test source) & `127.0.0.1:8889` (WHIP/WHEP), `authHTTPAddress` -> local FastAPI. |
| **Synthetic RTSP** | FFmpeg publishing synthetic PPE + Fall frames to local RTSP | Use `example1_worker_blue_hardhat_no_boxes.png` (PPE) and synthetic pose/fall sequence (Fall `started` -> `ended`). |
| **Backend** | Local `uvicorn app.main:app --port 8000` + local Redis | `OPERIX_REJECT_PRODUCTION_DB=1` (if SQLite) or local test Postgres URL. |
| **Edge Agent** | `operix-cv-ppe` venv (`Python 3.12.13`, `CUDA`) | `EDGE_AI_ENABLED=true`, `EDGE_AI_DEVICE=cuda:0` (or `cpu` fallback), pointing to `http://127.0.0.1:8000`. |
| **Frontend** | Local `npm run dev` (`http://127.0.0.1:5173`) | `VITE_API_BASE_URL=http://127.0.0.1:8000`, `VITE_USE_MOCK_DATA=false`. |
| **Code Readiness** | Phase 4.1–4.3 fixes applied | Required for Fall `ended`, PostgreSQL RLS mid-tx `RuleEvaluationService`, auto `Incident`/`Alert`, and real bbox rendering. |

---

## 3. End-to-End Test Matrix

### TC-01: PPE Violation (`ppe_violation`) Full Flow
- **Setup:** Synthetic RTSP stream (`cam1_active`) showing worker without hardhat/vest. Active `SafetyRule` (`event_type=ppe_violation`, `severity=high`, `min_confidence=0.35`).
- **Expected Flow & Assertions:**
  1. Edge Agent reads single RTSP stream -> publishes WHIP to MediaMTX -> pipes `640x360` `bgr24` frames to `EdgeAIWorker`.
  2. `UltralyticsProvider` + `PPEAdapter` emit `ppe_violation` (`event_state="started"`, normalized/pixel `bbox`, `frame_size=[640, 360]`).
  3. `BackendClient.submit_cv_event()` receives HTTP `201` from `POST /api/v1/edge/agent/events`; `_offline_queue` remains empty (`0`).
  4. Backend `EventService` persists `events` row (`event_type="ppe_violation"`, normalized `bbox_x/y/w/h`), `RuleEvaluationService` sets `rule_id` and `details["rule_evaluation"]`, and (post-Phase 4.2) creates `Incident` + `Alert`.
  5. Backend broadcasts `safety_event` over `/ws/v2/events`.
  6. Browser on `/monitoring` plays WHEP video (`readyState >= 2`, `videoWidth > 0`, `currentTime` advancing) and displays PPE detection / incident in UI without console errors.

### TC-02: Fall Detection `started` (`potential_fall`)
- **Setup:** Synthetic pose/fall frame sequence triggering `FallDetectionModule` onset (`event_state="started"`). Active `SafetyRule` (`event_type=fall`, `severity=critical`).
- **Expected Assertions:**
  1. `EdgeAIWorker._filter_events()` bypasses `10s` cooldown for `event_state="started"`.
  2. `POST /api/v1/edge/agent/events` returns `201`; `events` row stored with `EventType.FALL` and `details["event_state"] == "started"`.
  3. `RuleEvaluationService` matches `fall` rule (`rule_id` populated, `should_notify=True`) and triggers `Incident`/`Alert` (post-Phase 4.2).
  4. Frontend reflects active fall alert/incident in real time.

### TC-03: Fall Detection `ended` (`potential_fall`)
- **Prerequisite:** Phase 4.1 fix to `AI/adapters/fall_adapter.py` so `"fall_ended"` is not dropped.
- **Setup:** Continue sequence from TC-02 until `FallDetectionModule` emits `event_state="ended"`.
- **Expected Assertions:**
  1. `FallAdapter` emits `NormalizedDetection` with `metadata["event_state"] == "ended"`.
  2. `EdgeAIWorker` bypasses cooldown and delivers `"ended"` event with a distinct `event_id` and `fall_duration_s` / `duration_s`.
  3. Backend persists second `events` row (`details["event_state"] == "ended"`); Frontend clears active fall overlay (post-Phase 4.3).

### TC-04: Duplicate Event Idempotency
- **Setup:** Replay the exact JSON payload (same `event_id` UUID) from TC-01 to `POST /api/v1/edge/agent/events` twice.
- **Expected Assertions:**
  1. Both requests return HTTP `201` (or `200`), second response has `status="duplicate_ignored"` and `broadcast=False`.
  2. `SELECT count(*) FROM events WHERE id = :event_id` equals `1`.
  3. No duplicate `Incident`, `Alert`, or WebSocket broadcast is emitted.

### TC-05: Backend Unavailable & Recovery (Offline Queue + Backoff)
- **Setup:** Edge Agent running with active synthetic stream generating events. Stop local FastAPI backend for `15s`, then restart it.
- **Expected Assertions:**
  1. During outage, `WHIPCameraPublisher` continues streaming to MediaMTX unaffected, and `EdgeAIWorker` does not crash or deadlock.
  2. `BackendClient.submit_cv_event()` queues events in `_offline_queue` and logs exponential backoff (`2s -> 4s -> 8s -> ...`).
  3. When backend restarts, `flush_queue()` delivers all queued events in FIFO order with original `event_id`s, `queued_count` returns to `0`, and events appear in DB/Frontend.
  4. On `Ctrl+C` graceful shutdown during outage/recovery, `flush_queue(force=True)` attempts final flush cleanly.

### TC-06: Unauthorized / Disabled / Cross-Factory Camera Rejection
- **Setup:** Attempt `POST /api/v1/edge/agent/events` using `f1` Edge Agent credentials for:
  - (a) `cam_f2` (belongs to Factory `f2`)
  - (b) Disabled camera (`is_active=False`) in `f1`
  - (c) Non-existent camera UUID
  - (d) Invalid `X-Agent-Key`
- **Expected Assertions:**
  1. (a), (b), (c) return HTTP `403 Forbidden`; (d) returns HTTP `401 Unauthorized`.
  2. Zero rows inserted in `events`, `incidents`, or `alerts` for Factory `f1` or `f2`.
  3. `BackendClient` does **not** endlessly re-queue `401`/`403` responses.

### TC-07: Multiple Cameras Concurrently (Isolation & Reconnect)
- **Setup:** Run `cam1_active` (PPE test stream) and `cam2_active` (Fall/blank test stream) simultaneously on the same Edge Agent (`EDGE_AI_ENABLED=true`).
- **Expected Assertions:**
  1. Both cameras publish to distinct MediaMTX paths (`factory_{f1}/cam_{cam1}` and `factory_{f1}/cam_{cam2}`).
  2. Events emitted for `cam1_active` carry `camera_id == cam1_active` only; `cam2_active` events never leak `cam1_active` track IDs or fall states.
  3. Kill synthetic RTSP source for `cam1_active` -> `WHIPCameraPublisher` triggers `on_stream_reset(cam1_active)` and reconnects when source returns, while `cam2_active` continues uninterrupted.
  4. Disable `cam1_active` via API -> `StreamManager` stops `cam1_active` publisher and resets its AI state; `cam2_active` remains live.
  5. Record GPU VRAM (`torch.cuda.max_memory_allocated()`) and per-camera effective AI FPS.

---

## 4. Exit Criteria

Phase 4 E2E validation is considered **PASSED** only when:
1. **TC-01 through TC-07** all pass against **local PostgreSQL** (verifying `FORCE ROW LEVEL SECURITY` in addition to SQLite unit tests).
2. Browser Playwright/manual verification confirms decoded WHEP video frames (`videoWidth > 0`, `readyState >= 2`, advancing `currentTime`) AND real-time AI event/incident reflection in the UI.
3. Zero leaked RTSP credentials or agent keys in backend logs, Edge Agent logs, or browser network/console output.

# Operix — Phase 3.0A: Edge-AI Integration Design

**Date:** 2026-12-14  
**Prerequisite Audit:** [PHASE_3_0A_EDGE_AGENT_AUDIT.md](./PHASE_3_0A_EDGE_AGENT_AUDIT.md)  
**Design Goal:** Connect `EdgeAgent/` to the integrated `AI/` engine (`best_repacked.pt` + `yolo26n-pose.pt`) with **zero additional RTSP connections**, strict per-camera state isolation, preserved authentication, and clean non-blocking operation.

---

## 1. Proposed Data Flow (Single RTSP Connection per Camera)

```mermaid
flowchart LR
    Cam["IP Camera (RTSP :554)"] -->|"Single RTSP TCP Connection"| FF["FFmpeg inside WHIPCameraPublisher"]
    FF -->|"Output 1: -c:v copy / WHIP"| MTX["MediaMTX (WebRTC Live View)"]
    FF -->|"Output 2: -vf fps=N,scale=W:H -f rawvideo bgr24 pipe:1"| Reader["Frame Pipe Reader Thread"]
    Reader -->|"Drop-Oldest Queue(maxsize=4)"| Worker["AI Inference Worker Thread"]
    Worker -->|"InferenceEngine.run_frame(cam_id, frame)"| AI["PPE (2-5 FPS) + Fall (10-15 FPS)"]
    AI -->|"SafetyEventProcessor + to_cv_event_ingest()"| Client["BackendClient (Offline Deque + Edge Auth)"]
    Client -->|"POST /api/v1/edge/agent/events (proposed) or /events/batch"| API["FastAPI EventService"]
```

---

## 2. Zero-Duplicate-RTSP Frame Sharing Design

- **Mechanism (`EdgeAgent/streaming/whip_publisher.py`):**
  - When `on_frame` callback is provided to `WHIPCameraPublisher`, `build_ffmpeg_whip_command()` adds a second output to the **same** FFmpeg process:
    `-map 0:v:0 -an -vf fps=<ai_sample_fps>,scale=<ai_width>:<ai_height> -f rawvideo -pix_fmt bgr24 pipe:1`
  - `stdout=subprocess.PIPE` (instead of `DEVNULL`); a dedicated reader thread reads exact `ai_width * ai_height * 3` byte chunks, wraps them into a `np.ndarray(shape=(H, W, 3), dtype=np.uint8)` (matching `validate_frame()`), and invokes `on_frame(camera_id, frame)`.
  - **Non-Blocking Guarantee:** `on_frame` pushes into a bounded `Queue(maxsize=4)` using drop-oldest backpressure (reusing the pattern in `AI/video/rtsp_ingestion.py`), ensuring slow inference never blocks `pipe:1` or stalls WebRTC WHIP publishing.
  - **Backward Compatibility:** If `ENABLE_AI_INFERENCE` is `false` (`on_frame=None`), `WHIPCameraPublisher` keeps `stdout=DEVNULL` and identical behavior.

---

## 3. Lifecycle, Per-Camera State & Stream-Loss Reset

- **`EdgeAgent/cv/ai_worker.py` (New Lightweight Coordinator):**
  - Owns one shared `ModelManager` + `InferenceEngine` + `SafetyEventProcessor` (for stateless PPE events; stateful `started`/`ended` Fall events bypass cooldown suppression so recovery `ended` is never dropped).
  - Runs a single GPU inference thread draining bounded per-camera frame queues round-robin.
  - **Stream-Loss Reset:** `WHIPCameraPublisher._run_loop()` invokes `on_stream_reset(camera_id)` whenever FFmpeg exits/restarts or stops; `ai_worker` calls `engine.reset_camera(camera_id)` so `FallDetectionProvider` resets that camera's temporal `PersonState` without affecting other cameras or unloading GPU weights.
- **Sync with `StreamManager` (`EdgeAgent/app/main.py`):**
  - `StreamManager` already reconciles `desired` streams every `15s` (`camera_id`, `rtsp_url`). Passing `on_frame` and `on_stream_reset` callbacks from `EdgeAgent/app/main.py` keeps camera additions, removals, and RTSP URL changes synchronized automatically.

---

## 4. Realistic FPS Scheduling & Hardware Budget (`NVIDIA T1200`, 4 GB VRAM)

- **Measured Single-Camera Combined Throughput (Phase 2.0):** `32.64 FPS` (`~30.6 ms/frame`), `110.9 MB` allocated / `130 MB` reserved VRAM.
- **Recommended Edge Sampling & Per-Model Throttling:**
  - FFmpeg `pipe:1` sample rate: `15 fps` at `640x360` or `640x480` (low memory footprint: `640*480*3 = 0.9 MB/frame`).
  - Fall Detection (`target_fps=12.0`–`15.0`): satisfies the `>= ~8 fps` temporal requirement (`docs/CAMERA_TESTING.md`).
  - PPE Detection (`target_fps=2.0`): sufficient for helmet/vest compliance checks while cutting GPU load by >85%.
  - **Multi-Camera Headroom:** At `12 fps` Fall (`~16 ms`) + `2 fps` PPE (`~16 ms`), 1 camera uses `~224 ms/sec` (`22.4%` GPU time), allowing **2–3 concurrent cameras** comfortably on a single `NVIDIA T1200` laptop GPU.

---

## 5. Authentication & Backend Contract Alignment

- **Preserving Security (Do NOT weaken `/api/v1/events/ingest`):**
  - Keep `require_cv_producer_auth` (`X-Camera-Key`) unchanged on `/api/v1/events/ingest` and `/batch`.
  - **Recommended Backend Addition (in Phase 3.0B, if approved):** Add `POST /api/v1/edge/agent/events` on `backend/app/api/v1/endpoints/edge_agents.py` protected by `require_edge_agent_auth` (`X-Agent-Id` + `X-Agent-Key` + `FORCE RLS`), verifying `camera.factory_id == agent.factory_id` and delegating directly to `EventService.ingest_event()`.
  - `BackendClient.submit_cv_event(payload)` reuses `post_with_queue()` (bounded offline `deque(maxlen=200)`).

---

## 6. Exact Files Planned for Future Implementation (Phase 3.0B — Not Modified Yet)

| File | Action | Purpose |
|---|---|---|
| `EdgeAgent/cv/ai_worker.py` | **Create** | Manages `ModelManager`, `InferenceEngine`, per-camera drop-oldest queues, `SafetyEventProcessor`, and `BackendClient` submission. |
| `EdgeAgent/streaming/whip_publisher.py` | **Modify** | Optional second FFmpeg `rawvideo bgr24 pipe:1` output + reader thread + `on_stream_reset` callback. |
| `EdgeAgent/streaming/stream_manager.py` | **Modify** | Pass `on_frame` / `on_stream_reset` callbacks into `WHIPCameraPublisher` and call `on_stream_reset` on disable/stop. |
| `EdgeAgent/communication/backend_client.py` | **Modify** | Add `submit_cv_event(payload)` using `post_with_queue()`. |
| `EdgeAgent/app/config.py` & `EdgeAgent/app/main.py` | **Modify** | Optional `EDGE_AI_ENABLED` (default `false` until configured), weights paths, device (`cuda:0`), and `AIWorker` lifecycle wiring. |
| `backend/app/api/v1/endpoints/edge_agents.py` | **Modify (Backend)** | Add `POST /api/v1/edge/agent/events` (`require_edge_agent_auth` -> `EventService.ingest_event()`). |

---

## 7. Test Strategy & Implementation Sequence

1. **Sequence:** (a) Add `POST /api/v1/edge/agent/events` backend endpoint + pytest; (b) Implement `EdgeAgent/cv/ai_worker.py` + `BackendClient.submit_cv_event()`; (c) Add optional `pipe:1` frame tap + `on_stream_reset` in `WHIPCameraPublisher`/`StreamManager`; (d) Wire opt-in `EDGE_AI_ENABLED` into `EdgeAgent/app/main.py`; (e) Run isolated E2E test (synthetic RTSP → WHIP + AI → MediaMTX + FastAPI `EventService`).
2. **Acceptance Tests:**
   - Unit tests: `EdgeAgent/tests/` verifying FFmpeg single-RTSP dual-output command, drop-oldest queue under load, `on_stream_reset` calling `engine.reset_camera()`, and `EDGE_AI_ENABLED=false` backward compatibility.
   - Backend tests: `POST /api/v1/edge/agent/events` rejects cross-factory camera IDs (`403/404`), accepts `CVEventIngest` from `to_cv_event_ingest()`, normalizes `bbox`, and enforces idempotency.
   - E2E hardware/local test: Single FFmpeg process simultaneously publishing WHIP to MediaMTX and feeding `AIWorker` on `NVIDIA T1200` without dropping WebRTC playback.

# Operix — Phase 3.0A: Edge Agent Architecture & Integration Audit

**Date:** 2026-12-14  
**Scope:** Strictly read-only audit of `EdgeAgent/` and `AI/` integration points. Zero source code, database, config, weight, or Git modifications were made.

---

## 1. Edge Agent Architecture & Lifecycle (`EdgeAgent/`)

- **Entry Point (`EdgeAgent/app/main.py` & `EdgeAgent/start_agent.ps1`):**
  - `start_agent.ps1` loads `EdgeAgent/.env`, sets `PYTHONPATH` to repo root, and launches `python -m EdgeAgent.app.main`.
  - `main()` loads `EdgeAgentConfig.from_env()` (`EdgeAgent/app/config.py`). If `agent_id` or `agent_key` is missing, `auto_pair(cfg)` requests a `pairing_code` (`POST /api/v1/edge/agent/pairing/request`), polls `/api/v1/edge/agent/pairing/poll`, and persists credentials to `EdgeAgent/.agent_credentials.json` (`credentials_store.py`).
  - Main loop runs `run_once(cfg, client, stream_manager)` every `heartbeat_interval_s` (`15.0s`), calling `stream_manager.stop_all()` on `SIGINT`/`SIGTERM`.
- **Heartbeat & Discovery (`EdgeAgent/communication/heartbeat.py`, `EdgeAgent/discovery/`):**
  - `poll_heartbeat()` posts `POST /api/v1/edge/agent/heartbeat` and receives `pending_commands`.
  - On `discover_cameras`, `scan_network()` runs WS-Discovery (`239.255.255.250:3702`), bounded TCP/554 port scan, and `arp -a` MAC resolution, sanitizes credentials (`sanitize_camera_report()`), and posts results to `/api/v1/edge/agent/discovery/{session_id}/results`.

---

## 2. RTSP Ingestion, Stream Lifecycle & Frame Reading

- **Desired Streams Sync (`EdgeAgent/app/main.py:60-62`, `EdgeAgent/streaming/stream_manager.py`):**
  - On every `run_once()`, `client.get_desired_streams()` calls `GET /api/v1/edge/agent/streams/desired`, returning active factory cameras (`camera_id`, `rtsp_url`, `whip_url`, `publish_token`, `expires_at`).
  - `StreamManager.sync_streams(desired)` tracks active publishers in `self._active: Dict[str, _ManagedPublisher]` keyed by `camera_id`:
    1. Stops publishers for removed/disabled cameras (`managed.publisher.stop()`).
    2. Restarts publishers if `rtsp_url` or `whip_url` changed, or `expires_at - now <= 45.0s`.
    3. Probes RTSP codec via `probe_rtsp_stream()` (`ffprobe_helper.py`), then starts `WHIPCameraPublisher`.
- **Current Frame/Video Reading (`EdgeAgent/streaming/whip_publisher.py`):**
  - `WHIPCameraPublisher.start()` spawns one daemon `threading.Thread` (`whip-{camera_id}`) per camera.
  - `_run_loop()` launches an external `ffmpeg` subprocess (`subprocess.Popen`) reading `-rtsp_transport tcp -i <rtsp_url>` and publishing via `-f whip <whip_url>` (`-c:v copy` for compatible H.264, or `libx264` baseline `1500k` transcode).
  - **Critical Finding:** `stdout` is currently `subprocess.DEVNULL` (`whip_publisher.py:121`). Decoded frames are **not** exposed to Python.
  - **Existing AI RTSP Worker (`AI/video/rtsp_ingestion.py`):** `RTSPCameraWorker` opens `cv2.VideoCapture(self.rtsp_url)`. Using `RTSPCameraWorker` directly alongside `WHIPCameraPublisher` would open **a second RTSP connection** to the IP camera, violating the single-RTSP-connection requirement.

---

## 3. Reconnection, Threading & Error Handling

- **Threading Model:** Single main loop thread (`15s` heartbeat/stream sync) + 1 daemon thread + 1 `ffmpeg` subprocess per active camera (`whip-{camera_id}`). No `asyncio` or multiprocessing is used in `EdgeAgent`.
- **Reconnection (`EdgeAgent/monitoring/reconnect_manager.py`):** `WHIPCameraPublisher._run_loop()` uses `ReconnectManager(base_delay_s=2.0, max_delay_s=30.0)` to restart `ffmpeg` with exponential backoff on exit or `OSError`, redacting RTSP credentials (`redact_url()`).
- **Offline Queue (`EdgeAgent/communication/backend_client.py`):** `BackendClient.post_with_queue()` uses a bounded `collections.deque(maxlen=200)` to buffer `5xx` / network errors and flush on the next POST (drops `4xx`).

---

## 4. Authentication & Security Posture

- **Edge Agent Auth (`EdgeAgent/communication/authentication.py`):** Sends `X-Agent-Id` and `X-Agent-Key` on all `/api/v1/edge/agent/*` endpoints; verified on PostgreSQL via `SECURITY DEFINER` `public.authenticate_edge_agent` + `FORCE ROW LEVEL SECURITY`.
- **Camera Credentials:** `rtsp_url` (including camera credentials) is returned **only** by `GET /api/v1/edge/agent/streams/desired` (Edge Agent auth), never to React, and scrubbed via `redact_url()` / `CredentialRedactingFilter` in logs.
- **Event Ingestion Auth Mismatch:**
  - `POST /api/v1/events/ingest` and `/batch` (`backend/app/api/v1/endpoints/events.py`) require `X-Camera-Key` (`require_cv_producer_auth`), **not** `X-Agent-Id`/`X-Agent-Key`.
  - `POST /api/v1/devices/cameras/{camera_id}/detections` requires a human JWT (`safety_supervisor`+).

---

## 5. Contract Mismatches & Architectural Risks

| # | Mismatch / Risk | Evidence | Impact |
|---|---|---|---|
| 1 | **No shared frame output from FFmpeg WHIP** | `whip_publisher.py:121` (`stdout=DEVNULL`) vs `AI/video/rtsp_ingestion.py` (`cv2.VideoCapture`) | Naive integration would open 2 RTSP connections per camera. |
| 2 | **Event Ingestion Auth Mismatch** | `BackendClient` (`X-Agent-Id`/`X-Agent-Key`) vs `/events/ingest` (`X-Camera-Key`) | EdgeAgent cannot post CV events to `/events/batch` without either `X-Camera-Key` or a dedicated Edge-authenticated endpoint. |
| 3 | **Stream-Loss Hook Missing for Fall State Reset** | `WHIPCameraPublisher._run_loop()` logs & restarts internally without notifying `StreamManager`/AI | Temporal `FallDetectionModule` state (`_t0`, `PersonState`) would hold stale timestamps across camera drops unless `on_stream_reset(camera_id)` triggers `engine.reset_camera(camera_id)`. |
| 4 | **Python Environment Split** | Global Python `3.14` vs `%LOCALAPPDATA%\Operix\venvs\operix-cv-ppe` (`3.12.13` + CUDA `torch`) | Running AI inside EdgeAgent requires launching EdgeAgent with the Python `3.12` CV venv (or isolating AI inference in a worker subprocess). |
| 5 | **FPS / CPU-GPU Budget Across Multiple Cameras** | Combined PPE+Fall GPU = `32.64 FPS` (`~30.6 ms/frame`) on T1200 (`4 GB` VRAM) | Unthrottled 15–30 FPS on 3+ cameras would saturate a single T1200; requires per-model `target_fps` (e.g., Fall `10–15 fps`, PPE `2–5 fps`) and drop-oldest queues. |

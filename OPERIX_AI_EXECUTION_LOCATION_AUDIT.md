# OPERIX — AI MODEL EXECUTION LOCATION AUDIT

**Audit Date:** 2026-12-21
**Audit Mode:** Strictly READ-ONLY (no source code, configuration, weight, dependency, Git, or database mutations performed)
**Repository Audited:** `Operix` (`main` branch)

---

## 1. Executive Conclusion

- **For Live Camera Computer Vision Detections (PPE & Fall Detection):** **100% LOCAL inside the Windows Edge Agent process** (`python -m EdgeAgent.app.main`).
- **For the Complete Operix Platform (CV + AI Assistant):** **HYBRID Architecture**
  1. **Real-Time Computer Vision (PPE + Fall Detection):** Executes **locally on the Windows Edge Agent machine** using local PyTorch + Ultralytics YOLO weights (`weights/best_v2.pt` and `Computer Vision/member_2_fall_detection/yolo26n-pose.pt`) on **CPU** (`torch 2.13.0+cpu`, `EDGE_AI_DEVICE=cpu`).
  2. **Fly.io Backend (`operix-backend`, 1 shared CPU, 512 MB RAM):** Executes **ZERO computer-vision inference**. Its Docker image contains **no** `torch`, **no** `ultralytics`, **no** `opencv`, and **no** `.pt` model weights. It acts strictly as an event/overlay ingestion API, deterministic safety-rule evaluator, PostgreSQL persistence layer, WebSocket broadcaster, and RAG orchestrator.
  3. **AI Safety Assistant (LLM & Embeddings):** Executes on an **External Cloud AI API** (OpenAI or Groq over HTTPS, orchestrated by `backend/ai-services/llm_rag_assistant/` running inside Fly.io) and is **never** invoked during live camera frame processing.
  4. **MediaMTX Streaming Server (`https://13-61-7-51.sslip.io`):** Pure WebRTC WHIP/WHEP media relay — executes **no** AI inference.

---

## 2. Evidence-Backed Execution Location for Every Model

### Summary Matrix

| Model / Service | Provider & Adapter | Execution Process & Module | Actual Execution Machine | Model Weights & Storage | Bundled / Downloaded / External | Active Device (Observed) | Invoked During Live Stream? | How Results Reach Backend |
|---|---|---|---|---|---|---|---|---|
| **PPE Detection (`ppe_v1`)** | `UltralyticsProvider` + `PPEAdapter` | `EdgeAgent.app.main` → `EdgeAIWorker` → `InferenceEngine` → `UltralyticsProvider.predict()` | **Local Windows Machine** (`DESKTOP-3B6599E`, Edge Agent venv) | `weights/best_v2.pt` (`18.31 MB`, Git-tracked local file; classes: `Hardhat_Worn`, `Hardhat_Not_Worn`, `Safety_Vest_Worn`, `Safety_Vest_Not_Worn`) | **Locally stored / Git-tracked** | **CPU** (`EDGE_AI_DEVICE=cpu`, `torch 2.13.0+cpu`, `cuda_available=False`, `imgsz=512`, `6.0 FPS`) | **YES** (confirmed in code and live daemon log) | 1. Live green/red boxes → HTTPS `POST /api/v1/edge/agent/detections` (`LiveOverlayPublisher`)<br>2. Confirmed violations → HTTPS `POST /api/v1/edge/agent/events` (`AsyncEventDispatcher` → `BackendClient`) |
| **Fall Detection (`fall_v1`)** | `FallDetectionProvider` + `FallAdapter` + `FallDetectionModule` (`frozen_v1`) | `EdgeAgent.app.main` → `EdgeAIWorker` → `FallDetectionProvider.predict()` → `FallDetectionModule.process_frame()` → `PoseEstimator.infer()` | **Local Windows Machine** (`DESKTOP-3B6599E`, Edge Agent venv) | `Computer Vision/member_2_fall_detection/yolo26n-pose.pt` (`7.51 MB`, Git-tracked local file) + `configs/frozen_v1.yaml` | **Locally stored / Git-tracked** (`load_pose_model()` also supports Ultralytics auto-download if missing, not used in `FallDetectionProvider` which fails explicitly if path is missing) | **CPU** (`EDGE_AI_DEVICE=cpu`, `torch 2.13.0+cpu`, `cuda_available=False`, `imgsz=416`, `8.0 FPS`) | **YES** (confirmed in code and live daemon log) | 1. Live posture/fall boxes → HTTPS `POST /api/v1/edge/agent/detections`<br>2. Confirmed `started`/`ended` fall events → HTTPS `POST /api/v1/edge/agent/events` |
| **Person Tracking (`person_tracking`)** | `PersonTrackingProvider` + `PersonTrackingAdapter` | Registered in `AI/inference/model_registry.py` (`PROVIDER_REGISTRY["person_tracking"]`), **NOT instantiated in `EdgeAgent/app/main.py`** | **Not executing** (designed for Local Edge Agent) | Expected `yolo26n.pt` (referenced in `AI/providers/person_tracking_provider.py:57,78`); **file does NOT exist in repository** (`member_1_person_tracking/` has code/configs only) | **Missing locally** (not bundled, not downloaded) | N/A | **NO** | N/A (would use `EdgeAIWorker` → `/api/v1/edge/agent/events` if added to `ai_configs`) |
| **Fire & Generic Safety Violation (`fire`, `safety_violation`)** | `FireAdapter`, `SafetyViolationAdapter` (no dedicated weights/provider) | Registered in `ADAPTER_REGISTRY` (`AI/inference/model_registry.py:30-31`) only | **Not executing** | None present in repository | Not bundled | N/A | **NO** | N/A |
| **Mock Provider (`mock`)** | `MockSafetyProvider` | Unit/integration tests only (`AI/providers/mock_provider.py`) | Test runners only | None | N/A | N/A | **NO** | N/A |
| **LLM & Embeddings (AI Safety Assistant)** | `OpenAILLMProvider` / `GroqLLMProvider` / `OllamaLLMProvider` + `EmbeddingProvider` | Orchestrated in **Fly.io Backend** (`backend/ai-services/llm_rag_assistant/providers/llm_provider.py`, `embedding_provider.py`), invoked via `/api/v1/assistant/*` | **External Cloud API** (`api.openai.com` or `api.groq.com` via `httpx`, configured by `LLM_PROVIDER` & `EMBEDDING_PROVIDER` in `backend/fly.toml:21-22` & Fly secrets) | Hosted remotely by external LLM/embedding provider; local NumPy vector store (`VECTOR_STORE_TYPE="numpy_local"`) | **External cloud API** | External cloud provider hardware | **NO** (user-triggered chat only) | Directly inside Fly.io FastAPI request/response cycle |

### Direct Code & Runtime Proof per Component

#### A. Local Windows Edge Agent (Confirmed Active CV Execution)
1. **Startup Entry Point:**
   - `EdgeAgent/start_agent.ps1:8-15,19-20,33` loads `EdgeAgent/.env` into the Windows process environment, sets `PYTHONPATH` to repo root, selects `EdgeAgent\.venv\Scripts\python.exe`, and executes `& $pythonExe -m EdgeAgent.app.main`.
2. **Active Local Environment & Hardware Verified (Read-Only):**
   - Runtime inspected via `EdgeAgent\.venv\Scripts\python.exe`:
     - OS: `Windows-11-10.0.26200-SP0`, `12` logical CPUs (`Intel64 Family 6 Model 165 Stepping 2`).
     - Local GPU detected by `nvidia-smi`: `Quadro P620, 4096 MiB`.
     - Installed Python ML stack in `EdgeAgent\.venv`: `torch 2.13.0+cpu` (`torch.cuda.is_available() == False`), `ultralytics 8.4.251`, `cv2 5.0.0`.
   - Active non-secret configuration in `EdgeAgent/.env`:
     - `EDGE_AI_ENABLED=true`
     - `EDGE_AI_DEVICE=cpu`
     - `EDGE_AI_FPS=10.0`, `EDGE_AI_WIDTH=640`, `EDGE_AI_HEIGHT=360`
     - `EDGE_AI_PPE_WEIGHTS=weights/best_v2.pt` (`EDGE_AI_PPE_FPS=6.0`, `EDGE_AI_PPE_IMGSZ=512`)
     - `EDGE_AI_FALL_WEIGHTS=Computer Vision/member_2_fall_detection/yolo26n-pose.pt` (`EDGE_AI_FALL_FPS=8.0`, `EDGE_AI_FALL_IMGSZ=416`)
     - `EDGE_AI_LIVE_OVERLAY=true`, `EDGE_AI_EVENT_COOLDOWN_S=8.0`
3. **Actual Model Loading Calls:**
   - `EdgeAgent/app/main.py:147-196` constructs exactly two `ModelConfig` objects (`model_id="ppe_v1"`, `provider="ultralytics"` and `model_id="fall_v1"`, `provider="fall_detection"`), creates `EdgeAIWorker`, and calls `ai_worker.start()`.
   - `EdgeAgent/cv/ai_worker.py:67-68` loops over `self._model_configs` and calls `self.model_manager.register_and_load(cfg)`.
   - `AI/inference/model_manager.py:30-68` looks up the provider/adapter in `PROVIDER_REGISTRY` / `ADAPTER_REGISTRY` (`AI/inference/model_registry.py:19-32`) and executes `provider.load(load_cfg)` at line `47`.
   - **PPE Weight Load:** `AI/providers/ultralytics_provider.py:26-44` verifies `Path(weights_path).exists()` and calls `self._model = YOLO(weights_path)` at line `44`.
   - **Fall Pose Weight Load:** `AI/providers/fall_detection_provider.py:45-66` verifies `Path(self._weights_path).exists()` and calls `self._shared_model = YOLO(self._weights_path)` at line `62`, then binds `FallDetectionModule` (`Computer Vision/member_2_fall_detection/src/fall_detection_module.py:73-100`).
4. **Actual Inference Execution Calls:**
   - **PPE Inference:** `AI/providers/ultralytics_provider.py:46-57` invokes `results = self._model(frame, conf=..., iou=..., imgsz=..., verbose=False, device=...)` at line `57`.
   - **Fall Pose Inference:** `AI/providers/fall_detection_provider.py:88-93` invokes `mod.process_frame(frame, camera_id=camera_id)` → `Computer Vision/member_2_fall_detection/src/fall_detection_module.py:139` invokes `self._estimator.infer(frame)` → `Computer Vision/member_2_fall_detection/src/pose_estimator.py:124` invokes `results = self.model.predict(frame, **kwargs)`.
5. **Live Daemon Log Confirmation:**
   - Active Windows Edge Agent log confirms:
     `EdgeAIWorker started with 2 loaded model(s)`
     `OptiWork Edge Agent started (backend=https://operix-backend.fly.dev, agent_id=<redacted>, ai_enabled=True)`

#### B. Fly.io Backend (Confirmed ZERO Computer Vision Execution)
1. **Source Code Inspection (`backend/app/`):**
   - Recursive search across `backend/app/**/*.py` for `ultralytics`, `import torch`, `import cv2`, `YOLO(`, `InferenceEngine`, `ModelManager`, `FallDetectionProvider`, and `UltralyticsProvider` returned **0 matches**.
   - `backend/app/main.py:28-98` lifespan starts logging, DB connectivity check, and Redis pool only — **no** CV model loading and **no** video frame processing threads/workers.
   - `backend/app/api/v1/router.py:27-51` registers REST/WS endpoints only; `events.py` (`POST /api/v1/events/ingest`, `POST /api/v1/events/batch`) and `edge_agents.py` (`POST /api/v1/edge/agent/events`, `POST /api/v1/edge/agent/detections`) **only receive already-computed JSON detections/events** — they never accept or decode video frames.
2. **Fly.io Container & VM Constraints (`backend/Dockerfile`, `backend/fly.toml`, `backend/requirements.txt`):**
   - `backend/Dockerfile:4-34` builds on `python:3.12-slim` and installs only `backend/requirements.txt`, `backend/ai-services/requirements.txt`, and `backend/ai-services/llm_rag_assistant/requirements.txt` (FastAPI, SQLAlchemy, psycopg, httpx, bcrypt, redis, numpy, pypdf, pymupdf, openpyxl, reportlab, openai). **None** of `torch`, `ultralytics`, `opencv-python`, or `ffmpeg` are installed.
   - `backend/Dockerfile:32-34` copies only `app/`, `ai-services/`, and `run.py` — neither `weights/`, `AI/`, nor `Computer Vision/` is even copied into the Fly.io container image.
   - `backend/fly.toml:46-49` provisions `memory = "512mb"`, `cpu_kind = "shared"`, `cpus = 1` (no GPU; insufficient RAM to even load PyTorch + YOLO models).

---

## 3. End-to-End Code Path Trace (RTSP Frame → Frontend Bounding Boxes)

Below is one complete, verified execution trace across both the **persistent safety-event path** (database + alerts) and the **low-latency live overlay path** (instant green/red boxes):

### Step 1: RTSP Frame Acquisition (Local Windows Edge Agent)
- `EdgeAgent/app/main.py:210` starts `StreamManager` with `on_frame=ai_worker.enqueue_frame`.
- `EdgeAgent/streaming/stream_manager.py:265-282` spawns `WHIPCameraPublisher` per active camera returned by `GET /api/v1/edge/agent/streams/desired`.
- `EdgeAgent/streaming/whip_publisher.py:25-86` (`build_ffmpeg_whip_command`) builds a **single dual-output FFmpeg command** reading `rtsp://<camera-ip>:554/stream2` over TCP with `-fflags nobuffer -flags low_delay`:
  - Output 1 (lines `54-75`): publishes H.264 video via WHIP to MediaMTX (`https://13-61-7-51.sslip.io/.../whip`) for browser playback.
  - Output 2 (lines `76-85`): scales to `640x360` at `ai_fps` (`10.0 FPS`) and writes raw `bgr24` video frames to `pipe:1` (`stdout`).
- `EdgeAgent/streaming/whip_publisher.py:170-189` (`_drain_stdout_frames`) reads exact `640 * 360 * 3 = 691,200`-byte frames from FFmpeg `stdout`, reshapes into a NumPy `(360, 640, 3)` `uint8` BGR array (line `183`), and invokes `self.on_frame(self.camera_id, frame)` (line `187`).

### Step 2: Frame Queueing & Multi-Model Orchestration (Local Windows Edge Agent)
- `EdgeAgent/cv/ai_worker.py:107-124` (`EdgeAIWorker.enqueue_frame`) pushes the frame into a per-camera bounded queue (`max_queue_size=1` in `EdgeAgent/app/main.py:194`, drop-oldest so inference always runs on the newest frame) and wakes the worker thread `edge-ai-worker`.
- `EdgeAgent/cv/ai_worker.py:157-180` (`EdgeAIWorker.process_once`) pops the latest frame and calls `self.orchestrator.process_frame(env.camera_id, env.frame)` (line `168`).
- `AI/inference/orchestrator.py:132-153` (`InferenceOrchestrator.process_frame`) invokes `self.engine.run_frame(...)` and aggregates results via `ResultAggregator.aggregate(...)`.

### Step 3: Local Neural Network Inference & Adaptation (Local Windows Edge Agent)
- `AI/inference/inference_engine.py:19-98` (`InferenceEngine.run_frame`) iterates over loaded models respecting each model's `target_fps` throttle:
  1. **`ppe_v1`:** calls `UltralyticsProvider.predict(frame, camera_id)` (`AI/providers/ultralytics_provider.py:46-75`, YOLO call at line `57`) → passes raw predictions (`Hardhat_Worn`, `Hardhat_Not_Worn`, `Safety_Vest_Worn`, `Safety_Vest_Not_Worn`) to `PPEAdapter.adapt()` (`AI/adapters/ppe_adapter.py:24-55`), which emits violation `NormalizedDetection` objects while preserving raw predictions in `batch.raw_by_model["ppe_v1"]` (`AI/inference/inference_engine.py:74-78`).
  2. **`fall_v1`:** calls `FallDetectionProvider.predict(frame, camera_id)` (`AI/providers/fall_detection_provider.py:88-128`) → `FallDetectionModule.process_frame()` (`fall_detection_module.py:124-148`) → `PoseEstimator.infer()` (`pose_estimator.py:112-130`, YOLO pose call at line `124`) → `FallDetector.update()` (`fall_detector.py:60-102`) → emits both confirmed fall events (`fall` / `fall_ended`) and per-frame `person_pose` observations (`fall_detection_provider.py:111-127`). `FallAdapter.adapt()` (`AI/adapters/fall_adapter.py:16-53`) keeps only confirmed fall lifecycle events for persistence while `raw_by_model["fall_v1"]` feeds the live overlay.

### Step 4: Outbound HTTPS Transmission to Fly.io Backend
- **Path A — Instant Live Overlay (Green Compliant / Red Violation & Fall, Non-Persistent):**
  - `EdgeAgent/cv/ai_worker.py:172-199` (`_publish_overlay`) feeds `raw_by_model` into `LiveOverlayComposer.ingest()` & `.compose()` (`EdgeAgent/cv/live_overlay.py:117-276`), fusing `person_pose` + PPE classes into normalized `[0..1]` boxes (`status`: `"ok"`, `"violation"`, `"fall"`, `"neutral"`).
  - `EdgeAgent/communication/live_overlay_publisher.py:64-149` (`LiveOverlayPublisher`) sends the latest frame per camera over a persistent keep-alive HTTPS connection to `POST https://operix-backend.fly.dev/api/v1/edge/agent/detections` with `X-Agent-Id` / `X-Agent-Key` headers.
- **Path B — Persisted Safety Violations (Events, Incidents, Alerts):**
  - `EdgeAgent/cv/ai_worker.py:147-155,174-179` filters `agg.detections` through `SafetyEventProcessor` (`AI/pipeline/event_processor.py`, 8s cooldown for PPE; stateful fall `started`/`ended` bypasses stateless cooldown), converts to `CVEventIngest` JSON via `NormalizedDetection.to_cv_event_ingest()` (`AI/inference/detection_schema.py:71-136`), and invokes `_deliver_ai_events`.
  - `EdgeAgent/communication/event_dispatcher.py:29-51` (`AsyncEventDispatcher`) → `EdgeAgent/communication/backend_client.py:302-307` (`BackendClient.submit_cv_event`) sends `POST https://operix-backend.fly.dev/api/v1/edge/agent/events` with SQLite durable offline queue retry (`EdgeAgent/.edge_offline_queue.db`).

### Step 5: Backend Validation, Database Persistence & WebSocket Broadcast (Fly.io + Supabase)
- **Live Overlay Endpoint:** `backend/app/api/v1/endpoints/edge_agents.py:595-645` (`broadcast_edge_agent_detections`) authenticates the Edge Agent (`require_edge_agent_auth`), verifies camera belongs to the agent's factory and is active, performs **zero database writes**, and broadcasts `{"type": "live_detections", "factory_id": ..., "data": {...}}` via `ws_manager.broadcast_to_factory(...)` (`backend/app/core/websocket.py:260-296`).
- **Safety Event Endpoint:** `backend/app/api/v1/endpoints/edge_agents.py:537-592` (`ingest_edge_agent_event`) authenticates the Edge Agent, validates tenant camera ownership, and calls `EventService.ingest_event(...)` (`backend/app/services/event_service.py:175-310`), which:
  1. Establishes RLS tenant context and inserts the `Event` row into **Supabase PostgreSQL** (`hdcgraztoedwdtcsmoem`, role `operix_app` with `NOBYPASSRLS`).
  2. Runs deterministic `RuleEvaluationService.evaluate_event()` against active `SafetyRule` rows.
  3. Creates/updates `Incident`, `Alert`, and `AlertDelivery` rows in Supabase PostgreSQL and commits the transaction.
  4. Broadcasts `safety_event`, `incident_created`/`updated`, and `alert_created` JSON messages via `ws_manager.broadcast_to_factory(...)`.

### Step 6: Frontend Video Playback & Real-Time Bounding Box Rendering (Browser / Vercel)
- **Video Stream:** `Frontend/src/components/common/WebRTCPlayer.jsx:54-115` fetches short-lived stream credentials from `cameraService.getStreamInfo(cameraId)` and establishes a WebRTC WHEP peer connection directly to MediaMTX (`https://13-61-7-51.sslip.io/.../whep`).
- **WebSocket Reception:** `Frontend/src/services/websocketService.js:141-147` connects to Fly.io `/ws/v2/events?ticket=...`; `Frontend/src/context/DataContext.jsx:169-189` receives both `live_detections` (stored in `liveDetectionsByCamera`) and `safety_event` (merged into `events`).
- **Overlay Rendering:** `Frontend/src/pages/monitoring/LiveMonitoringPage.jsx:171-173` and `Frontend/src/pages/dashboard/FactoryOverviewPage.jsx:264-275` call `buildLiveOverlayDetections(...)` (`Frontend/src/utils/detectionGeometry.js:158-218`), mapping `ok` → green (`success`), `violation` → red (`danger`), `fall` → pulsing red (`danger fall-alert`), and rendering boxes over the `<video>` element in `Frontend/src/components/common/CameraFeedCard.jsx:123-152` using `mapNormalizedBboxToViewport()`.

---

## 4. Local Machine Requirements

Because **all live Computer Vision inference and RTSP-to-WHIP transcoding execute on the Edge Agent machine**, the local machine hosting `EdgeAgent` bears the full compute workload:

| Workload | Current Observed Cost (1 Camera @ 640x360) | Notes |
|---|---|---|
| FFmpeg HEVC decode + H.264 `ultrafast` transcode + `bgr24` pipe | Moderate CPU (1–2 cores) | Required because camera stream2 is HEVC (`hevc`), not H.264 passthrough |
| PPE YOLO (`weights/best_v2.pt`, 9.43M params, `imgsz=512`, `6 FPS`) | ~`77 ms` per frame on 12-thread CPU (~46% of 1 inference thread) | Runs sequentially with fall model inside single `edge-ai-worker` thread (`EdgeAgent/cv/ai_worker.py:74`) |
| Fall Pose YOLO (`yolo26n-pose.pt`, `imgsz=416`, `8 FPS`) | ~`62 ms` per frame on CPU (~50% of 1 inference thread) | Combined sequential latency ~139 ms when both fire on the same frame |
| **RAM** | ~1.2–1.8 GB for Edge Agent Python + PyTorch + Ultralytics + FFmpeg | Fits comfortably on an 8 GB+ Windows PC |
| **GPU Status (Important Finding)** | Machine has an **NVIDIA Quadro P620 (4 GB VRAM)**, **NOT currently utilized** | `EdgeAgent\.venv` has `torch 2.13.0+cpu` and `EDGE_AI_DEVICE=cpu`; switching to CUDA PyTorch + `EDGE_AI_DEVICE=cuda:0` would reduce inference latency by ~3–5x and allow 3–6 cameras on the same PC |

- **Critical operational dependency:** If the local Windows laptop/PC running `EdgeAgent` is powered off, asleep, or disconnected from the camera LAN, **both** live video streaming and **all** Computer Vision AI detections stop immediately, even though Fly.io and Vercel remain online.

---

## 5. Does Fly.io Need Model Weights or CV Inference Dependencies?

**No.** Under the current architecture:
- Fly.io (`operix-backend`, 1 shared CPU / 512 MB RAM) **does not need** `.pt` model weights, `torch`, `ultralytics`, `opencv-python`, or `ffmpeg`.
- In fact, adding PyTorch + Ultralytics + YOLO weights to `backend/Dockerfile` would **break the current 512 MB Fly.io VM** (PyTorch + two YOLO models exceed 512 MB RAM before serving a single request) and provides zero benefit because RTSP cameras sit on private LANs unreachable from Fly.io.
- Fly.io **only** needs its existing lightweight dependencies (`fastapi`, `sqlalchemy`, `psycopg`, `redis`, `httpx`, `openai`, `numpy`, `pypdf`, `pymupdf`, `openpyxl`, `reportlab`) plus valid cloud LLM/Embedding API keys in Fly.io Secrets for the AI Assistant.

---

## 6. Is a Separate GPU / AI Hosting Service Necessary?

- **For Graduation Project Demo & Single-Site Factory Deployment (1–4 cameras): NO.**
  - Running CV on the on-premise Windows Edge Agent (especially if enabled on the local NVIDIA Quadro P620 GPU or an edge GPU box like an NVIDIA Jetson Orin Nano / small workstation) is **strictly superior** to cloud GPU inference because:
    1. Cameras use private LAN RTSP streams (`192.168.x.x` / `10.x.x.x`) — running inference locally avoids uploading raw high-bitrate video to a cloud GPU before detecting hazards.
    2. Lower end-to-end detection latency (no video round-trip before inference).
    3. Zero recurring cloud GPU hosting cost (cloud GPUs typically cost \$150–\$500+/month for 24/7 uptime).
- **When a Separate GPU Inference Service WOULD Be Needed:**
  - Only if Operix must run **24/7 centrally** across **many cameras (8+ streams per site)** where sites have **no local GPU** at the factory (only low-power RTSP forwarders), OR if adding heavy models (multi-model 6–9 models simultaneously, VLM video analysis, or self-hosted Ollama LLMs instead of OpenAI/Groq).

---

## 7. Recommended Production Deployment Architecture

Keep the **Edge-AI + Cloud Control Plane** hybrid architecture (standard industry design for industrial vision platforms):

1. **On-Premise Factory Edge Node (Windows Workstation / Linux Edge Box with GPU):**
   - Runs `EdgeAgent` as a managed OS service (auto-restart on boot/crash).
   - Executes **all CV models locally** (`ppe_v1`, `fall_v1`, and future `person_tracking` once `yolo26n.pt` is supplied) on local GPU (`cuda:0`) instead of CPU.
   - Publishes compressed H.264 streams to MediaMTX (WHIP) and sends lightweight JSON overlays + confirmed safety events to the Cloud Backend.
2. **Cloud Control Plane (Fly.io — `operix-backend`):**
   - Stays lightweight (no CV weights, no GPU).
   - Handles auth/RBAC, multi-tenant RLS persistence to Supabase PostgreSQL, deterministic rule evaluation, incident/alert/notification lifecycle, WebSocket fan-out, and RAG/LLM orchestration.
3. **Database & Media Plane:**
   - **Supabase PostgreSQL (`hdcgraztoedwdtcsmoem`):** Persistent tenant-isolated operational data (`operix_app` with `NOBYPASSRLS` + `FORCE RLS`).
   - **MediaMTX + TURN VPS (`13-61-7-51.sslip.io`):** WebRTC WHIP/WHEP video relay.
   - **External LLM/Embedding API (OpenAI / Groq):** On-demand AI Safety Assistant responses.
   - **Vercel (`operix-graduation-project-2027.vercel.app`):** Static React/Vite SPA frontend.

---

## 8. Missing Evidence & Unresolved Questions

1. **Live Fly.io Runtime Secrets (Not Directly Inspected):**
   - `backend/fly.toml:21-22` sets `LLM_PROVIDER = "openai"` and `EMBEDDING_PROVIDER = "openai"`, which can be overridden by Fly.io Secrets (e.g., to `groq` or another provider). Production Fly.io secret values were intentionally not queried or exposed under read-only/security rules.
2. **Untested GPU Execution on the Local NVIDIA Quadro P620:**
   - `nvidia-smi` confirms a `Quadro P620 (4096 MiB)` is present, but `EdgeAgent\.venv` currently has CPU-only PyTorch (`2.13.0+cpu`). CUDA compatibility with the installed NVIDIA driver + Python 3.13 + Ultralytics 8.4.251 has not yet been tested.
3. **`person_tracking` Model (`member_1_person_tracking`) Not Wired or Weighted:**
   - `PersonTrackingProvider` is implemented and registered in `AI/inference/model_registry.py:23`, and `member_1_person_tracking/src/person_tracking.py` exists, but `yolo26n.pt` is missing on disk and `EdgeAgent/app/main.py` does not include a `person_tracking` `ModelConfig`.
4. **Live Camera Offline During Audit Snapshot:**
   - During the exact minute of this read-only audit, the live Edge Agent daemon (`EdgeAgent.app.main`) had loaded both models (`EdgeAIWorker started with 2 loaded model(s)`) and was actively scanning for camera MAC `44:87:63:26:4B:F7`, while the physical camera was not powered/connected to the current `192.168.1.0/24` LAN. Live inference execution was previously observed in the same daemon codepath (`AI events generated for camera=63d5a05b-... types=['ppe_violation']` and `['potential_fall']`).
5. **`EdgeAgent/requirements.txt` Incomplete for AI Mode:**
   - `EdgeAgent/requirements.txt` currently lists only `pytest>=8.0.0` (with commented optional packages) and does not declare `ultralytics`, `torch`, `numpy`, `opencv-python`, `pandas`, `pyyaml`, or `psutil`, which are installed out-of-band in `EdgeAgent\.venv` and system site-packages. Reproducing the Edge Agent on a fresh Windows machine will require pinning these AI dependencies explicitly.

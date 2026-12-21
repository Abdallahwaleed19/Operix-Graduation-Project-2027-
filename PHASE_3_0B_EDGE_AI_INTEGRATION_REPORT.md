# Operix — Phase 3.0B: Edge Agent + AI Integration Report

**Date:** 2026-12-14  
**Scope:** Connected `EdgeAgent` camera frame pipeline to the integrated `AI/` Inference Engine (`best_repacked.pt` + `yolo26n-pose.pt`) using a **single RTSP connection per camera** via FFmpeg `pipe:1` dual output. Zero Backend, Frontend, PostgreSQL, Neon, Alembic, or Git changes were made.

---

## 1. Exact Modified & Added Files

| File | Change Type | Summary |
|---|---|---|
| `EdgeAgent/streaming/whip_publisher.py` | Modified | Added optional second FFmpeg output (`-vf fps=...,scale=... -f rawvideo -pix_fmt bgr24 pipe:1`) on the same RTSP input, dedicated `stdout` frame reader (discarding incomplete EOF frames), dedicated `stderr` drainer thread, and `on_stream_reset(camera_id)` callback on FFmpeg exit/crash. |
| `EdgeAgent/streaming/stream_manager.py` | Modified | Forwarded `on_frame`, `on_stream_reset`, `ai_fps`, `ai_width`, `ai_height` to `WHIPCameraPublisher` and invoked `on_stream_reset(cam_id)` on camera disable/removal and `stop_all()`. |
| `EdgeAgent/cv/__init__.py` | **New** | EdgeAgent CV worker package marker. |
| `EdgeAgent/cv/ai_worker.py` | **New** | `EdgeAIWorker` managing per-camera bounded `Queue(maxsize=4)` with drop-oldest backpressure, round-robin execution via `ModelManager` / `InferenceEngine`, per-camera isolation, `SafetyEventProcessor` cooldown, `to_cv_event_ingest()`, `reset_camera()`, and clean `stop()`. |
| `EdgeAgent/app/config.py` | Modified | Added opt-in AI env configuration (`EDGE_AI_ENABLED` default `false`, `EDGE_AI_DEVICE`, `EDGE_AI_FPS`, `EDGE_AI_WIDTH`, `EDGE_AI_HEIGHT`, `EDGE_AI_PPE_WEIGHTS`, `EDGE_AI_FALL_WEIGHTS`, `EDGE_AI_PPE_FPS`, `EDGE_AI_FALL_FPS`). |
| `EdgeAgent/app/main.py` | Modified | Wired optional `EdgeAIWorker` lifecycle (`start()` / `stop()`) into `StreamManager` callbacks when `cfg.ai_enabled` is `True`. |
| `EdgeAgent/tests/test_edge_ai_integration.py` | **New** | Unit & integration tests for single-RTSP dual-output FFmpeg command, incomplete frame discard, `Queue(maxsize=4)` drop-oldest, per-camera isolation/reset, and `StreamManager` reset forwarding. |

---

## 2. Test Results

| Suite | Environment | Result | Notes |
|---|---|---|---|
| `pytest EdgeAgent/tests AI/tests -v` | `operix-cv-ppe` (`Python 3.12.13`, `torch 2.6.0+cu124`, `ultralytics 8.4.220`) | **18 passed in 0.86s** | All 8 existing EdgeAgent tests + 4 new Edge-AI integration tests + 6 AI tests passed. |
| `pytest EdgeAgent/tests AI/tests -v` | Default `Python 3.14.10` | **17 passed, 1 skipped** *(verified below)* | `test_fall_provider_per_camera_isolation_and_reset` skipped when `pandas` is absent. |

---

## 3. Live Simulated Pipeline & GPU Measurements *(Simulation — Not Physical Camera)*

**Test Setup (Isolated Simulation):** Local MediaMTX `v1.9.3` (`127.0.0.1:28554` / `28889`), FFmpeg synthetic RTSP source looping `results/prediction_examples/example1_worker_blue_hardhat_no_boxes.png` (`640x360`, `15 fps`), single `WHIPCameraPublisher` publishing WHIP to `http://127.0.0.1:28889/simout/whip` + `pipe:1` BGR24 frames into `EdgeAIWorker` running both `best_repacked.pt` (`target_fps=2.0`) and `yolo26n-pose.pt` (`target_fps=12.0`) on `NVIDIA T1200 Laptop GPU`:

- **Single RTSP Connection Verified:** `SIMCAM_READERS: 1` (zero duplicate RTSP connections).
- **WHIP Publishing Unaffected:** `SIMOUT_READY: True` simultaneously while AI inference ran.
- **Frame Extraction & Integrity:** `FRAMES_EXTRACTED: 129`, shape `(360, 640, 3)` `uint8` BGR.
- **Bounded Queue & Throughput:** `AI_FRAMES_PROCESSED: 50`, `DROPPED: 77` (drop-oldest cleanly absorbed the initial ~5s PyTorch CUDA warm-up without stalling WHIP or FFmpeg).
- **GPU Peak Allocated Memory:** `104.92 MB`.
- **Crash & Reset Recovery:** Killing the FFmpeg process triggered `RESETS_AFTER_CRASH: ['sim-cam-1']` (`engine.reset_camera('sim-cam-1')`), and `WHIPCameraPublisher` reconnected in `2.0s`.
- **Shutdown:** `pub.stop()` + `ai_worker.stop()` exited cleanly (`CLEAN_SHUTDOWN_OK`).

---

## 4. Known Limitations & Blockers Before Phase 3.0C

1. **Backend Event Ingestion Endpoint (Phase 3.0C):** `EdgeAIWorker` formats `CVEventIngest` payloads locally via `on_events`, but does **not** yet POST them to the Backend (per Phase 3.0B restriction; `POST /api/v1/edge/agent/events` is planned for Phase 3.0C).
2. **Real Hardware & Fall Video:** Simulated with a looped static image (`example1_worker_blue_hardhat_no_boxes.png`); physical camera (`192.168.1.8`) and real fall-footage testing remain pending.
3. **Runtime Python Venv:** Enabling `EDGE_AI_ENABLED=true` requires running `EdgeAgent` with `%LOCALAPPDATA%\Operix\venvs\operix-cv-ppe\Scripts\python.exe` (which has `torch+cu124`, `ultralytics`, `cv2`, `pandas`).

---

**Stopping here per Phase 3.0B rules. Waiting for explicit approval before Phase 3.0C (Backend event ingestion integration).**

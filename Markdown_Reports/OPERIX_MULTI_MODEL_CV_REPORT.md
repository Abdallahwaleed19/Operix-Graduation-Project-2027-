# Operix Multi-Model Computer Vision Architecture & Integration Report

**Date:** 2026-12-21  
**Stage:** Stage 4 (Phase F — Scalable Multi-Model CV Architecture)  

---

## 1. Executive Summary

Upgraded `AI/` to a scalable, config-driven multi-model CV inference architecture supporting 2–9+ concurrent safety models on a **single decoded FFmpeg/RTSP frame per camera** without duplicating camera RTSP connections or tightly coupling model code into `EdgeAgent/` or `backend/`.

---

## 2. Architecture Components Implemented

| Component | File | Responsibilities |
| :--- | :--- | :--- |
| Config & Metadata | [`AI/inference/model_config.py`](AI/inference/model_config.py) | Added `allow_missing_weights` & `metadata` per model |
| Unified Schema | [`AI/inference/detection_schema.py`](AI/inference/detection_schema.py) | Added `model_id`, `model_version`, `frame_reference`; mapped `restricted_zone_exit`; propagates fields into `to_cv_event_ingest()` |
| Backend Schema | [`backend/app/schemas/events.py`](backend/app/schemas/events.py) | Added optional `model_id`, `model_version`, `frame_reference` fields on `CVEventIngest` |
| Config-Driven Registry | [`AI/inference/model_registry.py`](AI/inference/model_registry.py) | Dynamic `ModelRegistry` with `register_provider()`, `register_adapter()`, `load_from_dicts()`, `load_from_json()`, and per-camera `get_enabled_model_ids()` |
| Lifecycle Manager | [`AI/inference/model_manager.py`](AI/inference/model_manager.py) | Per-model `unload(model_id)`, `unload_all()`, `health_check()`, CUDA cache cleanup (`torch.cuda.empty_cache()`), graceful optional missing-weight skipping |
| Inference Engine | [`AI/inference/inference_engine.py`](AI/inference/inference_engine.py) | Per-camera FPS throttling, exception isolation, stamps `model_id`, `model_version`, `frame_reference` |
| Orchestrator & Aggregator | [`AI/inference/orchestrator.py`](AI/inference/orchestrator.py) | Per-camera model routing (`InferenceOrchestrator`), duplicate suppression, highest severity computation, and unified `AggregatedInferenceResult` (`ResultAggregator`) |
| Person Tracking Provider | [`AI/providers/person_tracking_provider.py`](AI/providers/person_tracking_provider.py) | Wraps `member_1_person_tracking/src/person_tracking.py` (`PersonTrackingModule`) with isolated per-camera ByteTrack + zone state |
| Person Tracking Adapter | [`AI/adapters/person_tracking_adapter.py`](AI/adapters/person_tracking_adapter.py) | Normalizes `restricted_zone_entry`, `restricted_zone_exit`, `person`, and zone dwell/reason metadata |
| Edge AI Worker | [`EdgeAgent/cv/ai_worker.py`](EdgeAgent/cv/ai_worker.py) | Routes camera frames through `InferenceOrchestrator.process_frame()` |

---

## 3. Inventory of Local CV Modules & Weights (Verified on Disk)

| Module | Repo Path | Expected Weights | Local Weight Status |
| :--- | :--- | :--- | :--- |
| PPE Detection | `Computer Vision/operix-ppe-detection/` | `Computer Vision/operix-ppe-detection/models/best_repacked.pt` | **Present** (19,170,881 bytes, untracked) |
| Fall Detection | `Computer Vision/member_2_fall_detection/` | `Computer Vision/member_2_fall_detection/yolo26n-pose.pt` | **Present** (7,878,574 bytes, tracked) |
| Fallback / Legacy PPE Weights | `weights/best_v2.pt` | `weights/best_v2.pt` | **Present** (19,199,066 bytes, tracked) |
| Person Tracking | `member_1_person_tracking/` | `yolo26n.pt` | **Missing locally** (gracefully skippable with `allow_missing_weights=True`) |

---

## 4. Verification Results

- **`python -m pytest AI\tests -v`** (system Python 3.14.10):
  - **9 passed, 2 skipped** (`test_fall_provider_per_camera_isolation_and_reset` and `test_person_tracking_provider_zones_entry_exit_and_reset` skipped cleanly via `pytest.importorskip("numpy"/"cv2"/"pandas")`).
  - Verified 6-model config loading, per-camera routing, `CVEventIngest` contract validation, `allow_missing_weights=True`, per-model `unload()`, `health_check()`, and `ResultAggregator` deduplication.
- **Standalone CV virtual environments (`%LOCALAPPDATA%\Operix\venvs\operix-cv-ppe` & `operix-cv-fall`):**
  - Execution attempt blocked in this session by Windows **Application Control policy** on binaries under `%LOCALAPPDATA%\Operix\venvs\`. Real GPU runtime validation inside those venvs was therefore **not re-executed** in Stage 4 (refer to `PHASE_1_CV_RUNTIME_VALIDATION_REPORT.md` for prior standalone GPU runs).
- **`EdgeAgent/tests` (`python -m pytest EdgeAgent\tests -v`):**
  - **24 passed** including dual-camera MediaMTX + FFmpeg WHIP + `EdgeAIWorker` live pipeline test (`test_phase_4_3a_rtsp_whip_whep_ai_and_reconnect`).

---

## 5. Onboarding Checklist for Missing External GitHub CV Repositories (and Models 4–9)

The prompt referenced two additional external GitHub CV repositories. **Neither URL nor source/weight files exist in this repository**, so they are **NOT integrated** and no fake adapters were created. When delivered, onboard each model in **4 steps without modifying `EdgeAgent/` or `backend/`**:

1. **Place & Check Dependencies:**
   - Place model package under `Computer Vision/<model_slug>/`.
   - Ensure weights are stored outside Git history (`*.pt`, `*.onnx`, `*.engine` stay `.gitignore`-excluded unless LFS-tracked) and verified on disk.
   - Check Ultralytics / PyTorch / OpenCV version compatibility; if versions conflict with `EdgeAgent`, isolate behind a local subprocess/gRPC worker provider.
2. **Implement Provider & Adapter (`AI/providers/` + `AI/adapters/`):**
   - Subclass `BaseModelProvider` (`load()`, `predict()`, `health_check()`, `reset_camera()`, `unload()`), isolating any stateful trackers or frame buffers by `camera_id`.
   - Subclass `BaseSafetyAdapter` (`adapt()`), normalizing domain outputs into `NormalizedDetection` (`event_type` mapped in `CV_TO_DB_EVENT_TYPE` inside `backend/app/schemas/events.py`).
3. **Register in `ModelRegistry` & Config:**
   - Register in `PROVIDER_REGISTRY` / `ADAPTER_REGISTRY` (or `registry.register_provider(...)` / `registry.register_adapter(...)`).
   - Add an entry in the JSON/dict model configuration with `model_id`, `task`, `provider`, `version`, `weights_path`, `target_fps`, `confidence_threshold`, `allow_missing_weights`, and optional `cameras`.
4. **Verify Against Operix Test Harness:**
   - Add unit tests in `AI/tests/` validating:
     - Per-camera state isolation and `reset_camera()`.
     - Missing-weights error / graceful fallback (`allow_missing_weights=True`).
     - `agg.to_cv_events()` validation against `backend.app.schemas.events.CVEventIngest`.
     - Combined GPU VRAM headroom on target hardware (e.g., 4 GB GTX/T-series VRAM budget: monitor `torch.cuda.memory_allocated()` and tune `target_fps` per model).

# Operix — Phase 2.0A & 2.0B: AI Integration Audit & Design

**Date:** 2026-12-14  
**Scope:** Architecture audit of `AI/` (`Phase 2.0A`) and concrete multi-model integration design (`Phase 2.0B`) for **Model 1 (PPE `best_repacked.pt`)** and **Model 2 (Fall Detection `yolo26n-pose.pt`)**.

---

## 1. Phase 2.0A — Existing `AI/` Architecture Audit

### Core Modules Inspected
- **`AI/inference/base_model.py`:** Defines `BaseModelProvider` (`load(config)`, `predict(frame, camera_id)`, `health_check()`, `unload()`) and `BaseSafetyAdapter` (`adapt(raw_predictions, camera_id, model_name, model_version, is_mock)`).
- **`AI/inference/model_config.py`:** `ModelConfig(model_id, task, provider, version, weights_path, confidence_threshold, enabled, extra)`.
- **`AI/inference/model_registry.py`:** `PROVIDER_REGISTRY` (`"mock"`, `"ultralytics"`) and `ADAPTER_REGISTRY` (`"ppe"`, `"person_tracking"`, `"fall"`, `"fire"`, `"safety_violation"`).
- **`AI/inference/model_manager.py`:** `ModelManager` registers/loads providers & adapters, tracks `ModelHealthStatus`, and unloads all providers.
- **`AI/inference/inference_engine.py`:** `InferenceEngine.run_frame(camera_id, frame)` runs all loaded models sequentially with per-model exception isolation and latency/health tracking.
- **`AI/inference/inference_scheduler.py` & `AI/video/rtsp_ingestion.py`:** `MultiCameraIngestionManager` + `RTSPCameraWorker` (`Queue(maxsize=8)` drop-oldest, `target_fps`, reconnect backoff) + `InferenceScheduler.step_camera(camera_id)`.
- **`AI/inference/detection_schema.py` & `AI/pipeline/event_processor.py`:** `NormalizedDetection`, `InferenceBatchResult`, and `SafetyEventProcessor` (cooldown deduplication).

### Identified Mismatches (Before Implementation)
1. **PPE Label Mismatch (`AI/adapters/ppe_adapter.py` vs `best_repacked.pt`):**
   - `best_repacked.pt` outputs `Hardhat_Worn`, `Hardhat_Not_Worn`, `Safety_Vest_Worn`, `Safety_Vest_Not_Worn`.
   - Existing `PPEAdapter` only matched `no_helmet`, `no_vest`, `no_gloves`, `no_goggles`, `ppe_violation`.
2. **GPU & Inference Param Pass-through (`AI/providers/ultralytics_provider.py`):**
   - `UltralyticsProvider.load()` ignored `device`, `conf`, `iou`, and `imgsz`; `predict()` always ran default Ultralytics device/thresholds.
3. **Stateful Temporal Fall Detection (`FallDetectionModule` vs `BaseModelProvider`):**
   - `FallDetectionModule` holds per-person temporal state (`PersonState`), frame counter, and timestamp baseline `_t0`. Sharing one instance across multiple cameras would corrupt temporal state.
   - `FallDetectionModule` emits `FrameResult` (`started`/`ended` `potential_fall` events), not raw YOLO boxes.
4. **Stream-Loss Reset & Per-Camera Model Control:**
   - Neither `BaseModelProvider`, `ModelManager`, nor `InferenceEngine` supported `reset_camera(camera_id)`, per-camera `enabled_models` filtering, or per-model `target_fps` throttling.
5. **Backend Event Contract (`CVEventIngest`):**
   - `NormalizedDetection.to_event_payload()` nests `bbox` inside `payload` and omits `frame_size`, `event_id`, and `CV_TO_DB_EVENT_TYPE` mapping (`ppe_missing_helmet` → `ppe_violation`, `worker_fall` → `potential_fall`).

---

## 2. Phase 2.0B — Integration Design (Reusing `AI/`)

1. **Model Registration & Loading:**
   - Reuse `PROVIDER_REGISTRY` and `ADAPTER_REGISTRY` in `AI/inference/model_registry.py` and `ModelManager`.
   - Enhance `UltralyticsProvider` to accept `device`, `conf`, `iou`, `imgsz` (for PPE `best_repacked.pt` and future YOLO detectors).
   - Add `FallDetectionProvider(BaseModelProvider)` registered as `"fall_detection"` in `PROVIDER_REGISTRY`.
2. **GPU Device Allocation & Shared Weights:**
   - `ModelConfig` gains optional `device` (e.g. `"cuda:0"` / `"cpu"`) and `target_fps` (`Optional[float]`).
   - `FallDetectionProvider` loads `YOLO(weights_path)` **once** onto the target device (`~70 MB` VRAM) and injects `model=self._pose_model` into per-camera `FallDetectionModule` instances (zero duplicate model weights in VRAM across cameras).
3. **Per-Camera State Isolation & Stream-Loss Reset:**
   - `FallDetectionProvider` maintains `self._modules: Dict[str, FallDetectionModule]` keyed by `camera_id` under a `threading.Lock`.
   - Add optional `reset_camera(camera_id)` hook on `BaseModelProvider`, `ModelManager`, and `InferenceEngine` so EdgeAgent stream disconnects reset only the affected camera's temporal history.
4. **Frame Scheduling & FPS Control:**
   - `InferenceEngine.run_frame(camera_id, frame, enabled_models=None, now_monotonic=None)` skips disabled models for that camera and throttles models whose `target_fps` interval hasn't elapsed (e.g., Fall Detection at `15 fps`, PPE at `2–5 fps`), without blocking other models.
5. **Output Normalization & Backend Contract:**
   - `PPEAdapter` maps both legacy labels (`no_helmet`, `no_vest`) and `best_repacked.pt` violation labels (`hardhat_not_worn` → `ppe_missing_helmet`, `safety_vest_not_worn` → `ppe_missing_vest`), ignoring compliant `*_Worn` classes.
   - `FallAdapter` preserves `event_state` (`started`/`ended`), `event_id`, `track_id`, `frame_size`, and rich `metadata`.
   - `NormalizedDetection.to_cv_event_ingest(frame_size=...)` produces exact `CVEventIngest`-compatible dicts (`ppe_violation` / `potential_fall`), ready for EdgeAgent/Backend integration in Phase 3.

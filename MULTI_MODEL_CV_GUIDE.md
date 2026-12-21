# Operix Multi-Model Computer Vision Guide

## Architecture (`AI/`)

`AI/` decouples computer vision inference from both `EdgeAgent/` frame acquisition and `backend/` event persistence:

1. **`ModelConfig` & `ModelRegistry` (`AI/inference/model_config.py`, `model_registry.py`):**
   - Built-in providers: `"mock"`, `"ultralytics"`, `"fall_detection"`, `"person_tracking"`.
   - Built-in adapters: `"ppe"`, `"person_tracking"`, `"fall"`, `"fire"`, `"safety_violation"`.
   - Supports config-driven loading via `ModelRegistry.load_from_dicts()` / `load_from_json()`, `cameras` allow-list routing, `target_fps`, `allow_missing_weights`, and runtime `register_provider()` / `register_adapter()`.
2. **`ModelManager` (`AI/inference/model_manager.py`):**
   - Manages provider/adapter lifecycle, `unload(model_id)` + `unload_all()`, `_cleanup_cuda_cache()` (`torch.cuda.empty_cache()`), `health_check()`, and graceful skipping when `ignore_missing_weights=True` or `cfg.allow_missing_weights=True`.
3. **`InferenceEngine` (`AI/inference/inference_engine.py`):**
   - Executes enabled models on one shared frame per camera with per-camera/per-model FPS throttling, isolated try/except boundaries, and `reset_camera(camera_id)` cleanup on stream disconnect.
4. **`InferenceOrchestrator` & `ResultAggregator` (`AI/inference/orchestrator.py`):**
   - Routes per-camera enabled models (`registry.get_enabled_model_ids(camera_id)`), aggregates `NormalizedDetection` objects, suppresses spatial/track duplicates, computes `highest_severity`, and exports `CVEventIngest` payloads with `model_id`, `model_version`, and `frame_reference`.
   - [`AI/inference/__init__.py`](AI/inference/__init__.py) uses lazy `__getattr__` exports to prevent circular imports when domain adapters import `BaseSafetyAdapter` first.

---

## Local Model & Weight Inventory

| Model Key / Folder | Task | Class / Entry Point | Weights Path | Local Status |
| :--- | :--- | :--- | :--- | :--- |
| PPE Detection (`Computer Vision/operix-ppe-detection/`) | `ppe` | `UltralyticsProvider` + `PPEAdapter` | `Computer Vision/operix-ppe-detection/models/best_repacked.pt` | **Present** (`19,170,881 B`; also `weights/best_v2.pt` `19,199,066 B`) |
| Fall Detection (`Computer Vision/member_2_fall_detection/`) | `fall` | `FallDetectionProvider` + `FallAdapter` | `Computer Vision/member_2_fall_detection/yolo26n-pose.pt` | **Present** (`7,878,574 B`) |
| Person Tracking (`member_1_person_tracking/`) | `person_tracking` | `PersonTrackingProvider` (`src/person_tracking.py`) + `PersonTrackingAdapter` | `yolo26n.pt` (default path inside module) | **Code integrated; weight missing locally** (`allow_missing_weights=True` skips safely) |

> **Runtime Note on Local CV Venvs:** Standalone GPU benchmarks for PPE (48.43 FPS) and Fall Detection (48.22 FPS; combined 32.64 FPS on NVIDIA T1200) were recorded in prior Phase 1.6A/1.6B/2.0 reports under `%LOCALAPPDATA%\Operix\venvs\operix-cv-*`. In the current session, executing binaries inside `%LOCALAPPDATA%\Operix\venvs\` was blocked by Windows Application Control policy, and system Python 3.14 omits `numpy`, `cv2`, and `pandas`, so GPU runtime execution was not re-run in Stage 4/6 (see `OPERIX_MULTI_MODEL_CV_REPORT.md`).

---

## Onboarding Additional Models (Missing 2 GitHub Repos + Future Models)

Two additional CV model repositories referenced externally have neither URLs nor files in this workspace and are **not integrated**. When supplied, onboard them in 4 steps without rewriting `EdgeAgent/` or `backend/`:
1. Place code under `Computer Vision/<model_name>/` and verify weights outside Git tracking (`*.pt`/`*.onnx`/`*.engine` ignored by `.gitignore`).
2. Wrap inference in a `BaseModelProvider` subclass (`load()`, `predict()`, `health_check()`, `reset_camera()`, `unload()`) and a `BaseSafetyAdapter` subclass (`adapt()`).
3. Register both classes in `ModelRegistry` (or `PROVIDER_REGISTRY` / `ADAPTER_REGISTRY`) and add a model entry to config with `target_fps` and `allow_missing_weights`.
4. Add unit/isolation tests under `AI/tests/` and validate combined GPU VRAM budget alongside existing models.

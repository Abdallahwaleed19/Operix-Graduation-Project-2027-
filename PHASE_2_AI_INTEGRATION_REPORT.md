# Operix — Phase 2.0: AI Integration Report

**Date:** 2026-12-14  
**Audit & Design Doc:** [PHASE_2_AI_INTEGRATION_AUDIT.md](./PHASE_2_AI_INTEGRATION_AUDIT.md)  
**Scope:** Reused existing `AI/inference/`, `AI/providers/`, and `AI/adapters/` to integrate **PPE (`best_repacked.pt`)** and **Fall Detection (`yolo26n-pose.pt`)** without duplicating registries/managers/engines, without modifying original model repos/weights, and without touching Backend, Frontend, EdgeAgent, DB, or Git.

---

## 1. Exact Modified & Added Files (`AI/` Only)

| File | Change Type | Summary |
|---|---|---|
| `AI/inference/base_model.py` | Modified | Added `reset_camera(camera_id: str) -> None` hook on `BaseModelProvider`. |
| `AI/inference/model_config.py` | Modified | Added `device: Optional[str] = None` and `target_fps: Optional[float] = None` to `ModelConfig`. |
| `AI/inference/detection_schema.py` | Modified | Added `NormalizedDetection.to_cv_event_ingest(frame_size=..., module=...)` mapping to backend `CVEventIngest`. |
| `AI/inference/model_registry.py` | Modified | Registered `"fall_detection": FallDetectionProvider` in `PROVIDER_REGISTRY`. |
| `AI/inference/model_manager.py` | Modified | Forwarded `cfg.device` to `provider.load(...)`; added `ModelManager.reset_camera(camera_id)`. |
| `AI/inference/inference_engine.py` | Modified | Added `enabled_models` per-camera filter, per-model `target_fps` throttling, and `reset_camera(camera_id)`. |
| `AI/providers/ultralytics_provider.py` | Modified | Added `device`, `conf`, `iou`, `imgsz` support in `load()`/`predict()` and `device` in `health_check()`. |
| `AI/providers/fall_detection_provider.py` | **New** | `FallDetectionProvider` sharing one loaded `YOLO` pose model across per-`camera_id` `FallDetectionModule` instances with `threading.Lock` and `reset_camera()`. |
| `AI/adapters/ppe_adapter.py` | Modified | Added `hardhat_not_worn` (`ppe_missing_helmet`) and `safety_vest_not_worn` (`ppe_missing_vest`) mappings while keeping existing labels intact. |
| `AI/adapters/fall_adapter.py` | Modified | Preserved `metadata` (`event_id`, `event_state`, `frame_size`, `reason`, `duration_s`) on `NormalizedDetection`. |
| `AI/tests/test_multi_model_integration.py` | **New** | Unit & integration tests for `PPEAdapter` (`best_repacked.pt` labels), `to_cv_event_ingest()`, FPS throttling, per-camera `FallDetectionProvider` isolation, `reset_camera()`, and `unload_all()`. |

---

## 2. Test Results

| Test Suite / Check | Environment | Result | Notes |
|---|---|---|---|
| `python -m pytest AI/tests -v` | Default Python `3.14.10` | **5 passed, 1 skipped in 0.57s** | `test_fall_provider_per_camera_isolation_and_reset` skipped in 3.14 due to missing `pandas`. |
| `pytest AI/tests -v` | `operix-cv-ppe` (`Python 3.12.13`, `torch 2.6.0+cu124`, `ultralytics 8.4.220`) | **6 passed in 0.55s** | All unit, contract, FPS throttling, and per-camera isolation/reset tests passed. |

---

## 3. Combined GPU Inference Benchmark (`NVIDIA T1200 Laptop GPU`)

Executed in `operix-cv-ppe` (`Python 3.12.13`, `torch 2.6.0+cu124`, `ultralytics 8.4.220`) with **both** `ppe_v1` (`best_repacked.pt`) and `fall_v1` (`yolo26n-pose.pt`) loaded simultaneously in a single `ModelManager` + `InferenceEngine` on `results/prediction_examples/example1_worker_blue_hardhat_no_boxes.png` (`640x480`/`imgsz=640`, 3 warm-up frames, 20 timed iterations):

- **Combined Average Latency:** **`30.64 ms/frame`**
- **Combined Throughput:** **`32.64 FPS`** (`ppe_v1`: `16.0 ms`, `fall_v1`: `16.0 ms`, `error_count: 0` on both)
- **Peak GPU Allocated Memory:** **`110.90 MB`**
- **Peak GPU Reserved Memory:** **`130.00 MB`** (out of `4096 MB` VRAM)
- **Reset & Shutdown:** `engine.reset_camera('cam-combined')` and `mgr.unload_all()` completed cleanly (`UNLOAD_OK: True`).
- **Contract Output:** `NormalizedDetection.to_cv_event_ingest(frame_size=[501, 367])` verified valid `CVEventIngest` JSON (`event_type: "ppe_violation"`, `event_state: "started"`, pixel `bbox`).
- **Honest Scope Note:** Fall detection *accuracy* (`potential_fall` precision/recall) was **not** evaluated because no fall-detection video exists in the repository; the benchmark verified combined GPU execution, VRAM budget, throughput, and contract wiring.

---

## 4. Next Phase Readiness

- **Phase 2.0 is complete.** Both models run concurrently inside `AI/inference/` on a single `NVIDIA T1200` GPU at **`32.64 FPS`** using only **`110.90 MB`** allocated VRAM, with per-camera state isolation and stream-loss reset ready.
- **Ready for Phase 3 (Edge Agent & Backend Integration)** upon explicit approval.

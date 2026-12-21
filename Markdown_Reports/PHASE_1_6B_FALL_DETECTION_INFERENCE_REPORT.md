# Operix — Phase 1.6B: Fall Detection Standalone Inference & GPU Benchmark Report

**Date:** 2026-12-14  
**Environment:** `C:\Users\DELL\AppData\Local\Operix\venvs\operix-cv-fall` (`Python 3.12.13`, `torch 2.6.0+cu124`, `torchvision 0.21.0+cu124`, `ultralytics 8.4.173`, `lap 0.5.14`)  
**GPU:** `NVIDIA T1200 Laptop GPU` (4096 MiB VRAM, CUDA Driver `13.3`, PyTorch CUDA `12.4`)  
**Scope:** Strictly read-only checkpoint verification, entry-point inspection, CUDA loading, and CPU/GPU throughput benchmarking. Zero source files, weights, databases, or Git state were modified.

---

## 1. Entry Points & Download Behavior Inspection

- **Main Inference Entry Point:** `Computer Vision/member_2_fall_detection/src/fall_detection_module.py`
  - Class: `FallDetectionModule(config: dict)` (subclasses `CVModule`)
  - Methods: `process_frame(frame, timestamp=None, camera_id=None, context=None, frame_index=None) -> FrameResult`, `reset() -> None`, `info() -> dict`
  - Model Loader (`FallDetectionModule._load_model`, lines 103–110): Requires an explicit local `weights_path` (`FileNotFoundError` if absent; does **not** auto-download).
- **Helper Loader (`load_pose_model` in `src/pose_estimator.py`, lines 44–63):**
  - Checks `weights_dir / "yolo26n-pose.pt"`. If missing, runs `os.chdir(weights_dir); YOLO("yolo26n-pose.pt")`, which **does** attempt an automatic Ultralytics download. *(Note: Not triggered in this audit because the checkpoint was already present locally).*

---

## 2. Checkpoint Availability & Verification

- **Exact Local Path:** `Computer Vision/member_2_fall_detection/yolo26n-pose.pt`
- **File Size:** `7,878,574` bytes (~7.51 MiB)
- **Model Load Time:** `160.43 ms`
- **Architecture & Keypoints:**
  - `YOLO_TASK`: `pose`
  - `NAMES`: `{0: 'person'}`
  - `KPT_SHAPE`: `[17, 3]` (17 COCO keypoints with `(x, y, confidence)`)
  - `FallDetectionModule.info()`: `module="fall_detection"`, `rule_version="frozen_v1:bcac06292f08"`, `temporary_matcher=True`

---

## 3. Fall-Detection Media Availability & Inference Status

- **Sample Images / Videos Found:** **None.** Repository scan of `Computer Vision/member_2_fall_detection/` (and the wider repo) found **zero** fall-detection sample images or `.mp4`/`.avi`/`.mov` videos.
- **Actual Fall-Event Inference:** **Skipped (Not Executed).** Per audit rules, unrelated images were not used as proof of fall-detection accuracy; real `potential_fall` (`started`/`ended`) event triggering on video sequences remains **untested locally**.
- **Video Test Status:** **Skipped** (no video files in repository).

---

## 4. CUDA, GPU Memory & CPU vs GPU Throughput Benchmark

Measured via `FallDetectionModule.process_frame()` on a `640x480` `uint8` BGR frame (`imgsz=640`, `conf=0.25`, after warm-up) strictly to verify GPU execution, VRAM usage, and frame-rate headroom against the `~8–15 fps` temporal requirement (`docs/CAMERA_TESTING.md`):

| Device | Iterations | Avg Latency (ms/frame) | Throughput (FPS) | Meets `>= 15 fps` Target? |
|---|---|---|---|---|
| **GPU (`NVIDIA T1200 Laptop GPU`)** | 20 | **`20.74 ms`** | **`48.22 FPS`** | **Yes (3.2x headroom)** |
| **CPU** | 10 | **`73.53 ms`** | **`13.60 FPS`** | **Borderline (< 15 fps)** |

- **GPU Peak Allocated Memory:** `60.97 MB`
- **GPU Peak Reserved Memory:** `70.00 MB`
- **CUDA / OOM Errors:** None (`0` errors).

*(Combined Peak VRAM of Model 1 PPE `99.72 MB` + Model 2 Fall `60.97 MB` = `~160.7 MB` allocated / `~190 MB` reserved out of `4096 MB` on `NVIDIA T1200`).*

---

## 5. Compatibility Findings with Operix AI & Backend

- **Backend `CVFrameResultIngest` Compatibility:** **Natively compatible.** `FrameResult.to_dict()` emits `schema_version="1.0"`, `module="fall_detection"`, `camera_id`, `frame_index`, `timestamp`, `frame_size=[w, h]`, `detections`, and `events` (`event_type="potential_fall"`, `event_state="started"|"ended"`), which aligns directly with `backend/app/schemas/events.py` (`CVFrameResultIngest` / `CVEventIngest`).
- **`AI/inference/` Integration Note:** `FallDetectionModule` maintains per-camera temporal state (`_estimator`, `_detector` `PersonState` history), whereas `AI/inference/base_model.py` currently assumes stateless per-frame calls. Phase 2 integration must instantiate or scope `FallDetectionModule` state **per `camera_id`** and invoke `reset()` on stream interruptions.

---

## 6. Blockers & Exact Next Action Required

- **Remaining Blocker for Live Fall Accuracy Testing:** No sample fall-detection `.mp4` video or image sequence is present in the repository.
- **Next Action:**
  1. *(Optional)* Provide a short sample fall-detection `.mp4` video (or test against live RTSP camera `192.168.1.8`) to validate `potential_fall` `started`/`ended` event generation end-to-end.
  2. Approve **Phase 2 (Multi-Model Integration)** to wrap both `PPEAdapter` and `FallDetectionModule` into `AI/adapters/` + `EdgeAgent` and wire `POST /api/v1/edge/agent/events`.

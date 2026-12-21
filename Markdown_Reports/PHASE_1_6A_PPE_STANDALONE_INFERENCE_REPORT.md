# Operix — Phase 1.6A: PPE Standalone Inference & GPU Benchmark Report

**Date:** 2026-12-14  
**Environment:** `C:\Users\DELL\AppData\Local\Operix\venvs\operix-cv-ppe` (`Python 3.12.13`, `torch 2.6.0+cu124`, `torchvision 0.21.0+cu124`, `ultralytics 8.4.220`)  
**GPU:** `NVIDIA T1200 Laptop GPU` (4096 MiB VRAM, CUDA Driver `13.3`, PyTorch CUDA `12.4`)  
**Scope:** Strictly read-only standalone inference, CPU/GPU benchmarking, and `PPEAdapter` compatibility validation. Annotated outputs were saved outside the repository (`%LOCALAPPDATA%\Operix\ppe_eval_outputs\`). Zero source code, checkpoints, database, or Git state were modified.

---

## 1. Checkpoint Verification

- **Actual File Path:** `Computer Vision/operix-ppe-detection/models/best_repacked.pt` *(note: filename on disk is `best_repacked.pt`, not `best_v2_repacked.pt`)*.
- **File Size:** `19,170,881` bytes (~18.28 MiB).
- **CUDA Availability:** `True` (`NVIDIA T1200 Laptop GPU`).
- **Verified Classes (`model.names`):**
  `{0: 'Hardhat_Worn', 1: 'Hardhat_Not_Worn', 2: 'Safety_Vest_Worn', 3: 'Safety_Vest_Not_Worn'}`.

---

## 2. Image Inference Results (GPU `cuda:0`)

Test images located in `results/prediction_examples/`. Annotated outputs saved to `%LOCALAPPDATA%\Operix\ppe_eval_outputs\`.

| Test Image | Cold/Single Call Latency | Detected Classes, Confidence & Pixel BBox (`xyxy`) |
|---|---|---|
| `example1_worker_blue_hardhat_no_boxes.png` | `5355.03 ms` *(includes first-call CUDA init)* | `Hardhat_Worn` (`0.8777`, `[262.6, 49.0, 333.6, 131.9]`), `Safety_Vest_Not_Worn` (`0.4156`, `[54.3, 75.4, 253.2, 317.7]`) |
| `example2_indoor_two_not_worn_detections.png` | `55.54 ms` | `Safety_Vest_Not_Worn` (`0.8619`, `[2.1, 329.3, 286.7, 519.0]`), `Hardhat_Not_Worn` (`0.7802`, `[14.2, 85.6, 206.3, 181.8]`) |
| `example3_race_car_no_boxes.png` *(negative control)* | `64.87 ms` | `[]` (0 false positives) |

---

## 3. Video Inference Results

- **Status:** **Skipped (No suitable video media in repository).**
- **Details:** Repository scan for `*.mp4`, `*.avi`, `*.mov` returned zero video files. No synthetic or unrelated video was substituted.

---

## 4. GPU vs CPU Benchmark Comparison

Measured on `results/prediction_examples/example1_worker_blue_hardhat_no_boxes.png` (`imgsz=640`, `conf=0.25`, `iou=0.5`, after 3 warm-up runs on GPU and 1 warm-up run on CPU):

| Device | Iterations | Avg Latency (ms/frame) | Throughput (FPS) | Speedup vs CPU |
|---|---|---|---|---|
| **GPU (`NVIDIA T1200 Laptop GPU`)** | 20 | **`20.65 ms`** | **`48.43 FPS`** | **6.03x** |
| **CPU** | 10 | **`124.50 ms`** | **`8.03 FPS`** | 1.00x |

---

## 5. GPU Memory Usage & Errors

- **Peak CUDA Allocated Memory (`torch.cuda.max_memory_allocated`):** `99.72 MB`
- **Peak CUDA Reserved Memory (`torch.cuda.max_memory_reserved`):** `120.00 MB`
- **CUDA / OOM Errors:** None (`0` errors).

---

## 6. `PPEAdapter` & `YoloDetector` Compatibility

Tested `Computer Vision/operix-ppe-detection/operix/ppe_adapter.py` directly against `best_repacked.pt` with zero code modifications:
- **`YoloDetector(weights=..., conf=0.25, iou=0.5, imgsz=640, device=0)`:** Loaded `best_repacked.pt` cleanly and passed the strict `model.names == CLASS_NAMES` check.
- **`PPEAdapter(detector).process(img_bgr, workers=[{"bbox": [0.0, 0.0, 501.0, 367.0], "confidence": 0.99, "track_id": 1}], camera_id="cam-eval")`:**
  - `status`: `"ok"`
  - `contract_version`: `"operix.ppe.v1"`
  - `inference_ms`: `238.06`
  - `workers[0]`: `helmet={"status": "worn", "confidence": 0.8777, ...}`, `vest={"status": "not_worn", "confidence": 0.4156, ...}`, `violations=["VEST_NOT_WORN"]`, `ppe_compliant=false`, `unassigned_detections=[]`.
- **Person Association Requirement:** `PPEAdapter` requires upstream `workers` bounding boxes (`[{"bbox": [x1, y1, x2, y2], ...}]`) to associate detections to workers; when `workers=[]`, detections appear in `unassigned_detections`.

---

## 7. Remaining Blockers & Recommendation for Next Phase

- **Remaining Blockers for Phase 1.6:**
  1. No PPE test `.mp4` video exists in the repo for Model 1 video FPS validation.
  2. Model 2 (`FallDetectionModule`) standalone inference still awaits `yolo26n-pose.pt` provisioning (Phase 1.6B).
- **Recommendation:**
  1. Proceed to **Phase 1.6B** (Fall Detection weight provisioning & standalone GPU/CPU validation) or provide a sample factory PPE `.mp4` video if video-level PPE benchmarking is desired.
  2. In **Phase 2 (Integration)**, wrap `YoloDetector` + `PPEAdapter` via `AI/adapters/`, feeding `workers` from a lightweight Person Detector/Tracker (or full-frame fallback) and mapping `violations` to `CVFrameResultIngest`.

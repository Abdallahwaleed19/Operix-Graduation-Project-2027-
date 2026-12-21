# Operix — Phase 1.5: CV Runtime Environment Setup & GPU Validation Report

**Date:** 2026-12-14  
**Branch:** `main` (`218d822`)  
**Scope:** Isolated Python 3.12 virtual environment creation, CUDA PyTorch dependency installation, GPU tensor validation, module import checks, and existing unit test execution for both CV models. Zero application source code, model implementation, database, Git, or global Python files were modified.

---

## 1. Python Installations Discovered

- **Global System Python (unchanged):** `Python 3.14.10` (`C:\Users\DELL\AppData\Local\Programs\Python\Python314\python.exe`) — **not used** per Phase 1.5 rules.
- **Pre-existing `uv`-managed Pythons:** `cpython-3.14.0`, `cpython-3.11.15`.
- **Newly Provisioned Isolated Python (`uv`):** `CPython 3.12.13` (`C:\Users\DELL\AppData\Roaming\uv\python\cpython-3.12.13-windows-x86_64-none\python.exe`), installed outside the repository without modifying global Python.

---

## 2. Virtual Environments Created

| Environment Name | Location | Python Version | Purpose |
|---|---|---|---|
| `operix-cv-ppe` | `C:\Users\DELL\AppData\Local\Operix\venvs\operix-cv-ppe` | `3.12.13` | Model 1 (`Computer Vision/operix-ppe-detection/`) |
| `operix-cv-fall` | `C:\Users\DELL\AppData\Local\Operix\venvs\operix-cv-fall` | `3.12.13` | Model 2 (`Computer Vision/member_2_fall_detection/`) |

---

## 3. Exact Installed Package Versions

| Package | `operix-cv-ppe` | `operix-cv-fall` |
|---|---|---|
| `torch` | `2.6.0+cu124` | `2.6.0+cu124` |
| `torchvision` | `0.21.0+cu124` | `0.21.0+cu124` |
| `ultralytics` | `8.4.220` | `8.4.173` |
| `lap` | — | `0.5.14` |
| `opencv-python` / `opencv-python-headless` | `5.1.0.95` | `5.1.0.95` |
| `numpy` | `2.5.4` | `2.5.4` |
| `pandas` | `3.1.2` | `3.1.2` |
| `pillow` | `13.0.0` | `13.0.0` |
| `pyyaml` | `6.0.4` | `6.0.4` |
| `jsonschema` | `4.26.0` | — |
| `tqdm` | — | `4.66.5` |
| `pytest` | `9.2.0` | `9.2.0` |

---

## 4. GPU Validation Results (Both Environments)

Hardware: **NVIDIA T1200 Laptop GPU** (4096 MiB VRAM, Driver `610.60`, CUDA Driver `13.3`).

| Check | `operix-cv-ppe` | `operix-cv-fall` |
|---|---|---|
| `torch.cuda.is_available()` | `True` | `True` |
| `torch.version.cuda` | `12.4` | `12.4` |
| `torch.cuda.get_device_name(0)` | `NVIDIA T1200 Laptop GPU` | `NVIDIA T1200 Laptop GPU` |
| `torch.cuda.mem_get_info()` (free) | `3257.3 MB` | `3257.3 MB` |
| Small CUDA tensor matmul (`(64, 64) @ (64, 64)`) | **Executed (`CUDA_OP_OK: True`)** | **Executed (`CUDA_OP_OK: True`)** |

---

## 5. Dependency Compatibility & Shared Runtime Feasibility

- **Successfully Installed & Imported:**
  - `operix-cv-ppe`: `from operix.ppe_adapter import PPEAdapter, YoloDetector` → `PPE_IMPORT_OK`
  - `operix-cv-fall`: `from src.fall_detection_module import FallDetectionModule` → `FALL_IMPORT_OK`
- **Common Runtime Feasibility (Future Phase 2+):**
  - Both environments already share identical **Python (`3.12.13`)**, **PyTorch (`2.6.0+cu124`)**, **TorchVision (`0.21.0+cu124`)**, **NumPy (`2.5.4`)**, **Pandas (`3.1.2`)**, and **OpenCV (`5.1.0.95`)** builds.
  - The **only version split** is `ultralytics` (`8.4.220` for PPE vs `8.4.173` pinned for Fall Detection). Model 2's `requirements.txt` notes `8.4.216` as a tested fallback, so unifying onto a single `ultralytics >= 8.4.216` (or `8.4.220`) environment appears **feasible**, subject to testing `FallDetectionModule` against `yolo26n-pose.pt` under `8.4.220` once weights are provisioned.

---

## 6. PPE Test Results (`operix-cv-ppe`)

- **Command:** `pytest "Computer Vision/operix-ppe-detection/tests/test_adapter.py" -v`
- **Result:** **11 passed in 0.66s** (0 failures, 0 skipped, 0 collection errors).
- **Scope Note:** `test_adapter.py` uses a stub detector to validate `PPEAdapter` association logic and `operix.ppe.v1` JSON schema compliance.

---

## 7. Fall Detection Test Results (`operix-cv-fall`)

- **Command:** `pytest "Computer Vision/member_2_fall_detection/tests" -q`
- **Result:** **110 passed in 23.63s** (0 failures, 0 skipped, 0 collection errors across all 13 test files).
- **Scope Note:** Offline tests validate `FallDetectionModule` contract compliance, temporal state machine, keypoint extraction, and schema compatibility using scripted/synthetic model outputs.

---

## 8. Remaining Blockers & Readiness Status

- **Successfully Installed:** All dependencies in `operix-cv-ppe` and `operix-cv-fall`.
- **Successfully Imported:** `PPEAdapter`, `YoloDetector`, `FallDetectionModule`.
- **Successfully Executed on GPU:** CUDA tensor operations verified on `NVIDIA T1200 Laptop GPU` in both environments.
- **Successfully Tested:** `11/11` PPE adapter tests and `110/110` Fall Detection unit/integration tests.
- **Blocked Due to Missing Weights (NOT Ready for Live Standalone Inference Yet):**
  1. `Computer Vision/operix-ppe-detection/models/best.pt` is absent (expected `~19.17 MB` from `PPE_Handover` Drive folder via `scripts/import_handover.py`).
  2. `yolo26n-pose.pt` is absent (expected in `weights/yolo26n-pose.pt` or downloaded when approved).

---

## 9. Recommended Next Action for Phase 2

1. **Provision Weights (with approval):** Import `Computer Vision/operix-ppe-detection/models/best.pt` and download/place `weights/yolo26n-pose.pt` (kept git-ignored).
2. **Standalone GPU Inference Validation:** Run `scripts/infer_image.py` / `PPEAdapter` and `FallDetectionModule` on sample frames/video using `NVIDIA T1200` to measure real FPS and VRAM usage.
3. **Begin Phase 2 Integration:** Implement `AI/adapters/operix_ppe_adapter.py`, `AI/adapters/operix_fall_adapter.py`, `ResultAggregator`, and EdgeAgent `CVPipelineManager` mapping outputs to `CVFrameResultIngest`.

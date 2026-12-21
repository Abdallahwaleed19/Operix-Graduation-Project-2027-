# Operix — CV Weights Discovery Report

**Audit Date:** 2026-12-14  
**Branch:** `main` (`218d822`)  
**Scope:** Strictly read-only scan across the entire repository for `.pt`, `.pth`, `.onnx`, `.engine`, `.weights`, and `.tflite` files, plus `.gitignore`, Git LFS, and weight import/download scripts. Zero files downloaded, moved, renamed, or modified.

---

## 1. Discovered Weight Files (Full Repository Scan)

Only **one** weight file exists anywhere in the repository:

| Exact Relative Path | File Size | Likely Owner / Folder | Code References | Checkpoint Verification (Read-Only) |
|---|---|---|---|---|
| `weights/best_v2.pt` | `19,199,066` bytes (~18.31 MiB / 19.2 MB) | Root `weights/` (earlier PPE v2 training run) | Referenced in `weights/README.md` (`python scripts/infer.py --weights weights/best_v2.pt --source ...`). **Not** referenced by `operix-ppe-detection` or `member_2_fall_detection` directly. | **Trained PPE checkpoint** (`yolo11s.pt` base, `date=2026-11-22T04:44:18Z`, `epoch=-1` stripped final export). `YOLO.names`: `{0: 'Hardhat_Worn', 1: 'Hardhat_Not_Worn', 2: 'Safety_Vest_Worn', 3: 'Safety_Vest_Not_Worn'}` — matches `operix-ppe-detection` `CLASS_NAMES`. |

---

## 2. Target Checkpoint Status

| Target Model | Expected Checkpoint Path | Present Locally? | Details |
|---|---|---|---|
| **Model 1 — PPE Detection** (`Computer Vision/operix-ppe-detection/`) | `Computer Vision/operix-ppe-detection/models/best.pt` | **NO (Missing)** | `models/` contains only `README.md`. Documented `best.pt` size in `docs/HANDOVER.md` is `19,166,554` bytes (`best epoch 55`), which differs from `weights/best_v2.pt` (`19,199,066` bytes). |
| **Model 2 — Fall Detection** (`Computer Vision/member_2_fall_detection/`) | `yolo26n-pose.pt` (e.g., `weights/yolo26n-pose.pt`) | **NO (Missing)** | Pretrained Ultralytics COCO 17-keypoint pose model (`POSE_WEIGHTS_NAME = "yolo26n-pose.pt"` in `src/pose_estimator.py`). Not committed to repo. |
| **Other CV Models** (`member_1_person_tracking/`) | `yolo26n.pt` (configured default) | **NO (Missing)** | Pretrained COCO person detection model; not committed to repo. |

---

## 3. `.gitignore`, Git LFS, Import Scripts & README Instructions

- **Git LFS (`.gitattributes`):** **Not configured** (`.gitattributes` does not exist).
- **Root `.gitignore`:** Does **not** ignore `*.pt`, `*.pth`, `*.onnx`, or `weights/`.
- **`Computer Vision/operix-ppe-detection/.gitignore`:** Ignores `models/last.pt` (line 10) and states `# best.pt is tracked on purpose (about 19 MB)` (line 9).
- **Model 1 Import Script (`Computer Vision/operix-ppe-detection/scripts/import_handover.py` & `models/README.md`):**
  - Instructs downloading Google Drive folder `PPE_Handover` and running:
    `python scripts/import_handover.py --handover <folder> --check`
  - Copies `01_model_weights/best.pt` into `models/best.pt` and verifies the 4 exact PPE classes.
- **Model 2 Pose Loader (`Computer Vision/member_2_fall_detection/src/pose_estimator.py`):**
  - `load_pose_model(weights_dir, name="yolo26n-pose.pt")` checks `weights_dir / name` and, if absent, runs `YOLO(name)` inside `weights_dir` so Ultralytics downloads the official pretrained `yolo26n-pose.pt` locally (`Weights are never committed to Git`).

---

## 4. Conclusion

- **Do both required models have their original weights available locally?** **No.**
  1. `Computer Vision/operix-ppe-detection/models/best.pt` is **missing** (though an older compatible 4-class `yolo11s.pt` PPE checkpoint `weights/best_v2.pt` exists at the repository root and matches `CLASS_NAMES`).
  2. `yolo26n-pose.pt` for `Computer Vision/member_2_fall_detection/` is **missing** locally and must be downloaded into a weights directory (e.g. `weights/yolo26n-pose.pt`) when approved.

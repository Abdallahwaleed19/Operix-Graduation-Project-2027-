# Operix - Member 2: Fall Detection

Detects **potential fall events** in video with a pretrained pose model (`yolo26n-pose.pt`) and frozen temporal rules.
It does **not** diagnose health or injury. Part of the Operix Computer Vision team (see the team README for the shared contract).

## Result in one paragraph
Settings were chosen on development subjects 1 to 3 and then **frozen** (`configs/frozen_v1.yaml`, SHA-256 `d7c1a178...e51761`). One-time test on a different person (subject 4, GMDCSA-24):
**12 of 17 falls detected** (recall 0.71, rough 95% interval 0.47 to 0.87), precision 0.80, **3 of 20** daily-activity videos with a false alarm, median alert delay 1.05 s after the annotated start of the fall.
Falls from standing or walking: 5 of 5. Falls on or from the bed: 6 of 11. Details and limits: `docs/FINAL_REPORT.md`, `docs/RESULTS.md`, `docs/LIMITATIONS.md`.

## Use it (Python)
```python
from src.fall_detection_module import FallDetectionModule

module = FallDetectionModule({"weights_path": "weights/yolo26n-pose.pt", "camera_id": "camera_01"})   # frozen settings load automatically
result = module.process_frame(frame_bgr, timestamp, frame_index=i)     # FrameResult: detections (people + fall state) and events
for event in result.events:                                              # "started" / "ended" of a potential_fall, one pair per incident
    print(event.event_state, event.confidence, event.attributes["reason"])
module.reset()                                                           # new video, or after a long camera outage
```
Optional: `context={"persons": [{"bbox": [x1, y1, x2, y2], "track_id": 7}]}` passes Member 1's tracks. The module never talks to a database or web server. Contract notes and the few points that need team agreement: `docs/SCHEMA_COMPAT.md`.

## Folder structure
```
member_2_fall_detection/
  src/        pose_estimator, keypoint_extractor, temporal_analyzer (rules), fall_detector, fall_detection_module (shared interface),
              camera_adapter (live runner), pipeline, metrics, tuning, final_evaluation, shared_compat (temporary copy of the contract)
  configs/    thresholds.yaml (all settings), frozen_v1.yaml (the frozen final settings - never edit)
  scripts/    run_on_camera.py (live camera / simulated stream), evaluate_live_log.py (numbers from a live test)
  notebooks/  01..08 (Colab development steps), Fall_Detection_Demo.ipynb (supervisor demo)
  tests/      110 unit and integration tests
  docs/       FINAL_REPORT.md, RESULTS.md, LIMITATIONS.md, SCHEMA_COMPAT.md, CAMERA_TESTING.md, ENVIRONMENT.md
```

## Run the tests
```bash
pip install -r requirements.txt
python -m pytest tests -q            # expect: 110 passed (no GPU, no model, no dataset needed)
```

## Reproduce the work in Google Colab (GPU runtime)
Put the folder in `My Drive/operix-cv/member_2_fall_detection`, then run the notebooks in order:
`01` environment and dataset - `02` annotations and pose baseline - `03` / `03b` keypoint features and extraction - `04` temporal logic - `05` visualization and variants - `06` diagnosis and dev-only tuning - `07` freeze and the one-time test - `08` module interface. **Notebook 07 can run the final test only once** (a flag file blocks a second run). `Fall_Detection_Demo.ipynb` shows the final module on several videos and on your own video.
Versions: `ultralytics==8.4.173`; Python, PyTorch, NumPy and OpenCV are the Colab defaults (record yours with notebook 01).

## Connect it to the camera
Step-by-step guide for the local Windows machine: **`docs/CAMERA_TESTING.md`**. Short version:
```powershell
$env:OPERIX_RTSP_URL = "rtsp://<camera-ip>:554/md0_0"      # never written in a file
python scripts\run_on_camera.py --check-stream --project-dir <folder of CameraStream> --camera-class camera_stream:CameraStream
python scripts\run_on_camera.py --project-dir <folder of CameraStream> --camera-class camera_stream:CameraStream --show --save-dir out_live
```

## What is NOT in Git (keep on Drive or locally)
Datasets, videos, model weights (`*.pt`), `runs/`, annotated outputs, camera snapshots, `.venv`, secrets and the RTSP URL (see `.gitignore`). `configs/frozen_v1.yaml` **is** committed.

## Git workflow (Windows, PowerShell)
```powershell
git clone <team-repository-url> ; cd <repository>
git checkout -b member2/fall-detection
# copy this folder into the repository root as member_2_fall_detection\
git add member_2_fall_detection
git status                                  # check: no weights, videos, datasets, secrets
git commit -m "Member 2: fall detection module (frozen v1, 110 tests)"
git push -u origin member2/fall-detection
```
Then open a **Pull Request** into `main` on the hosting site (describe: what it does, `python -m pytest member_2_fall_detection/tests -q`, the results above, and the points in `docs/SCHEMA_COMPAT.md` that need agreement), and ask a teammate to review. Before pushing later changes: `git fetch origin ; git merge origin/main`. If Git reports a conflict, open the file, find the markers `<<<<<<<`, `=======`, `>>>>>>>`, keep the right lines together with the other person, remove the markers, `git add <file>`, `git commit`. Do not edit another member's folder or `shared/` without agreement. Large files: use Drive (Git LFS only for a few small, important files, after checking the host's limits).

## Known limits (short)
Indoor home data only (not a factory); falls on or from the bed are the weak spot; walking and exercising can raise false alarms; the test set is small; the person IDs are local unless Member 1's tracker is connected; live camera performance on the target machine is still to be measured (`docs/CAMERA_TESTING.md`).

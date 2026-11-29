# Member 2 - Fall Detection (work in progress)

Pretrained pose estimation (`yolo26n-pose.pt`) + temporal rules. Detects **potential fall events** only.
This module follows the team README (interface, event schema, repo layout). Final README is written at the end.

## Progress
- [x] Checkpoint 1: README inspected, gaps listed
- [x] Checkpoint 2: versions, model and datasets verified
- [x] Checkpoint 3: `notebooks/01_environment_and_dataset.ipynb`, `src/dataset_inspection.py`, `src/project_paths.py`
- [x] Checkpoint 4: `notebooks/02_annotations_and_pose_baseline.ipynb`, `src/annotations.py`, `src/pose_estimator.py`, `src/visualization.py`, `src/video_processor.py`, `src/coco_keypoints.py`
- [x] Checkpoint 5: `notebooks/03_keypoint_extraction.ipynb`, `src/keypoint_extractor.py`, `src/config.py`, `configs/thresholds.yaml`, `docs/LIMITATIONS.md`, `docs/RESULTS.md`
- [~] Checkpoint 5 follow-up: `notebooks/03b_checkpoint5_followup.ipynb` (parser fixes, truncation flag, speed diagnostic, full dev extraction, tracker test v3, feature statistics)
- [x] Checkpoint 5 follow-up: PASSED on Colab (44 tests, all dev videos extracted)
- [x] Checkpoint 6: PASSED on Colab (62 tests): `notebooks/04_temporal_fall_logic.ipynb`, `src/temporal_analyzer.py`, `src/fall_detector.py`, `src/person_association.py`
- [x] Checkpoint 7: PASSED on Colab (73 tests): `notebooks/05_visualization_and_variants.ipynb`, `src/pipeline.py`, `src/dev_replay.py`, overlay in `src/visualization.py`
- [x] Checkpoint 8 part 1: PASSED on Colab (78 tests): `notebooks/06_diagnosis_and_tuning.ipynb`, `src/tuning.py`
- [x] Checkpoint 8 part 2: PASSED on Colab (85 tests). Frozen settings in `configs/frozen_v1.yaml`; one-time test on subject 4: recall 0.706 (12/17), precision 0.80, 3 of 20 daily-activity videos with a false alarm (see `docs/RESULTS.md`)
- [~] Checkpoint 9: `src/fall_detection_module.py`, `src/_shared.py`, `src/shared_compat/`, `notebooks/08_module_interface.ipynb`, `docs/SCHEMA_COMPAT.md` (waiting for the Colab run)
- [ ] Checkpoint 10

## Checkpoint 3: how to run
1. Upload this whole folder to Google Drive at `My Drive/operix-cv/member_2_fall_detection`.
2. Open `notebooks/01_environment_and_dataset.ipynb` in Colab, choose a T4 GPU runtime, run the cells top to bottom.
3. Run the tests (Colab cell or terminal): `python -m pytest member_2_fall_detection/tests -q`

## Real dataset facts (checked on the actual GMDCSA-24 v2.1 download)
- 160 videos, 4 subjects, 21.5 min in total, 1280x720 (142 videos) and 640x480 (18), about 30 fps (28 videos at 15 fps).
- Annotations are per subject: `Subject N/ADL.csv` and `Subject N/Fall.csv`; the `Classes` column holds text such as `Falling (SW)[3.4 to 6]` (seconds).
- Default split: dev = subject_1..3, test = subject_4 (to be confirmed with the split tables from notebook 02).

## Decisions
- Ultralytics pinned to `8.4.173` in `requirements.txt` (fallback `8.4.216`). Python, PyTorch, NumPy and OpenCV are the Colab defaults and are not reinstalled.
- GMDCSA-24 v2.1 (CC BY 4.0) is the first dataset; subjects, not frames, are split into dev and test.

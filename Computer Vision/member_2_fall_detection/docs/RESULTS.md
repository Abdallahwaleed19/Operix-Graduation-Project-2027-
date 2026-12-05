# Results log (Member 2)

Only numbers that were actually reported from runs are listed here. Update this file at each checkpoint.

## Checkpoint 3: environment and dataset (Colab run by the module owner)
- Ultralytics 8.4.173 installed, GPU available, GMDCSA-24 v2.1 zip verified by checksum, 160 videos, 0 unreadable.
- 21.5 minutes of video in total. Resolution: 1280x720 for 142 videos, 640x480 for 18. About 30 fps for most videos (28 videos at 15 fps).
- Colab reported Python 3.13.x in its install log (exact version to be recorded in `ENVIRONMENT.md`).

## Checkpoint 4: annotations and pose baseline
**Annotations (parsed from the per-subject CSV files):**

| Subject | ADL | Fall |
|---|---|---|
| subject_1 | 16 | 16 |
| subject_2 | 23 | 25 |
| subject_3 | 22 | 21 |
| subject_4 | 20 | 17 |
| **Total** | **81** | **79** |

- The paper-based numbers we quoted earlier (81 falls and 79 ADL) are the other way round. The files contain **79 fall videos and 81 ADL videos**.
- 160 of 160 videos have an annotation row. Folder label and CSV kind agree for all of them.
- 2 fall videos have no parsed fall interval and 1 video has a length mismatch above 1.5 s (to be diagnosed).
- 77 fall intervals parsed: length mean 3.84 s, median 3.5 s, min 0.5 s, max 8.0 s.
- Labels used by the annotators: Sitting 76, Walking 55, Standing 54, Falling (SW) 29, Falling (BW) 26, Reading 20, Falling (FW) 20, Sleeping 15, Drinking 12, Exercising 11, Writing 8, Eating 7, Fall (FW) 2, Falling (BW 1.
- Split (by subject): dev = subjects 1 to 3 (61 ADL + 62 fall); test = subject 4 (20 ADL + 17 fall). The test subject is not used for tuning.

**Pose model `yolo26n-pose.pt`:** loaded from Drive, task `pose`, keypoint shape `[17, 3]`.

| Clip | Frames | Frames with a person | Max people in a frame | Offline speed |
|---|---|---|---|---|
| `Subject 1/Fall/01.mp4` | 203 | 129 (63.5%) | 1 | 28.9 fps |
| `Subject 1/ADL/01.mp4` | 245 | 245 (100%) | 2 | 28.3 fps |

Mean keypoint confidence of detected people was 0.96 to 0.99 (fall clip) and 0.89 to 0.98 (ADL clip) for shoulders, hips, knees and ankles. This average only covers frames where a person was detected.

**Finding (see L1 in `LIMITATIONS.md`):** in the fall clip the person is not detected in 36.5% of the frames; the screenshot shows the person lying at the bottom edge, mostly outside the frame. Reported as a camera-coverage limitation, not a model failure.

**Tracker reset test (first version):** IDs were `[1]`, `[1]`, `[1]`, so the test could not tell whether `reset()` works. It is replaced by a two-video test in notebook 03.

## Checkpoint 5: keypoint features (Colab run by the module owner, 12 dev videos)
- **Environment:** 39 unit tests passed on Colab (real pytest, Python 3.13). ByteTrack needed the `lap` package, which Ultralytics installed on the fly; it is now in `requirements.txt`.
- **Annotation oddities (raw text):** `Subject 4/Fall/09`: `Falling (BW)[2.3 6]; Sitting[0 to 2]`. `Subject 4/Fall/15`: `Falling (FW); Sitting[0 to 1.7]`. `Subject 2/ADL/04`: annotated 70 s, real 7.84 s.
- **Single frame inside a fall interval** (`Subject 1/Fall/01.mp4`, t = 3.45 s): 1 person, torso angle 66.9 degrees, aspect ratio 0.93, center from hips, quality good. The skeleton is visibly correct (person sitting on a chair, leaning forward, all keypoint confidences about 0.98 to 1.00).
- **Fall clip `Subject 1/Fall/01`:** 129 rows, 129 of 203 frames with a person; quality good 126, partial 3; `cut_bottom` true in all 129 frames (see L9: it does not mean truncation).
- **ADL clip `Subject 1/ADL/01`:** 259 rows for 245 frames (14 frames with two detected people); quality good 246, partial 13.
- **Start of the fall clip:** standing, torso angle about 2 to 3 degrees, aspect ratio about 0.39, body center at 0.66 of the frame height.
- **Extraction speed:** 12 videos in 6 min 27 s (about 40 s per video, roughly 7 frames/s), slower than the 28 frames/s of notebook 02. Cause not yet explained (GPU state unknown); notebook 03b, step 3 measures it.
- **Coverage (6 fall + 6 ADL dev videos, median):** ADL coverage 1.0; fall coverage 1.0; `cut_bottom` share 0.12 (ADL) and 0.00 (fall). Two of the six fall videos have the person in under 40% of the frames inside the fall interval: `Subject 1/Fall/02` (0.29, overall coverage 0.49) and `Subject 1/Fall/01` (0.36, overall 0.64, unseen tail 2.54 s). The dataset's own descriptions for these two say "Full body not visible".
- **Tracker reset test (version 2):** IDs `[1]`, `[1]`, `[1]`; `reset()` called on 1 tracker. Not conclusive (see L10).
- **Checkpoint 5 check:** 7 of 8 checks PASS; the only FAIL was the tracker test. The follow-up notebook 03b addresses it.

## Checkpoint 5 follow-up (notebook 03b, Colab T4): all 123 dev videos
- **Speed (Tesla T4, 1280x720):** decode 6.6 ms/frame, pose model 12.8 ms/frame (78 frames/s), features 0.1 ms/frame. Full dev extraction at 15 fps sampling: 123 videos in 6.6 min (3.2 s per video, 37.6 frames/s overall). The earlier run took about 40 s per video; its cause was not identified (this session was much faster).
- **Annotation checks after the parser fix:** 2 repaired intervals (`Subject 4/Fall/09` `[2.3 6]` and `Subject 2/Fall/19` `Eating[0.9 4.6]`), 1 fall without interval (`Subject 4/Fall/15`), 1 length mismatch (`Subject 2/ADL/04`, 70 s annotated vs 7.84 s real). 160 of 160 videos annotated; folder label and CSV agree for all.
- **Split:** dev 61 ADL + 62 fall; test 20 ADL + 17 fall (subject 4, untouched).
- **Coverage (dev):** median coverage 1.00 (ADL) and 0.98 (fall). Of 62 fall videos with an interval, **54 are observable** and **8 are not** (list in `LIMITATIONS.md`); the dataset description says "not visible" for 2 of the 8.
- **Tracker (ByteTrack in Ultralytics 8.4.173):** IDs on video A `[1]`; video B after 45 blank frames without reset `[4]` (state persisted); after `reset()` `[1]`. `reset()` called on 1 tracker. Verified.
- **Feature statistics per video (dev, 95th percentile of torso angle and aspect ratio, 99th percentile of downward speed in body-lengths per second):**

| Segment | Torso angle (min / median / max) | Aspect ratio (min / median / max) | Speed p99 (min / median / max) |
|---|---|---|---|
| Daily activity, whole video | 3.9 / 44.7 / 89.4 | 0.41 / 0.86 / 5.12 | 0.09 / 0.50 / 13.5 |
| Fall, before the fall | 1.6 / 10.2 / 85.9 | 0.29 / 0.42 / 2.91 | 0.06 / 0.19 / 3.4 |
| Fall, inside the interval | 36.0 / 83.8 / 89.9 | 1.04 / 2.91 / 5.70 | 0.45 / 1.21 / 7.6 |

  Reading: posture alone overlaps strongly (daily activities include lying), and instantaneous speed is noisy (daily-activity maximum 13.5), so the rules combine a **windowed drop** with **staying low**.
- **Tests on Colab:** 44 passed. **Checkpoint 5: PASSED.**

## Checkpoint 6: temporal fall logic (implementation status)
- New code: `src/temporal_analyzer.py` (per-person state machine), `src/fall_detector.py` (multi-person manager and offline replay), `src/person_association.py` (temporary matching), `configs/thresholds.yaml` sections `detection` and `association`, `tests/test_temporal_logic.py`, `notebooks/04_temporal_fall_logic.ipynb`.
- In the development environment (without a model) 62 unit tests passed. The real behaviour on the dev videos is measured by running notebook 04 on Colab; those numbers are not available yet.

## Checkpoint 6 results (Colab, dev replay of the 123 dev videos, starting thresholds, nothing tuned)
- Replay of all dev videos took 1.3 s. 62 unit tests passed on Colab. **Checkpoint 6: PASSED.**
- **Fall videos:** 62; **detected 35, missed 27**; video recall 0.565; recall on observable falls 0.593.
- **Daily activities:** 61 videos, **0 false-alarm events**, event precision 1.0 (preview; see L14 about how little this proves).
- **Latency from the annotated fall start:** median 1.94 s, 90th percentile 2.5 s.
- **Plot check (`Subject 1/ADL/01`):** sitting to lying on the bed, torso angle 0 to about 85 degrees in about 1.7 s, aspect ratio 0.4 to about 4, drop ratio at most about 0.02: the state stays NORMAL (no event).
- **Sensitivity preview (detected / false alarms):** drop ratio 0.2 with window 0.5 / 0.8 / 1.2 s: 33 / 40 / 41 detected (0 / 0 / 1 false alarms); ratio 0.3: 18 / 30 / 35 (0 false alarms); ratio 0.4: 5 / 16 / 23 (0 false alarms). Confirmation time 0.5 / 1.0 / 1.5 s: 38 / 35 / 34 detected, median latency 1.46 / 1.94 / 2.45 s, 0 false alarms.
- **Missed-fall review (27 videos):** about ten are falls on or from the bed or from sitting on the ground with a drop ratio of only 0.02 to 0.26 but 69 to 97% lying posture (`Subject 2/Fall/03, 08, 11, 14`, `Subject 3/Fall/02, 09, 10, 13, 17`, ...). Several reached `POSSIBLE_FALL` but were not confirmed (`Subject 2/Fall/13, 18, 22, 23, 24, 25`, `Subject 3/Fall/19, 21`), with 19 to 76% lying posture (hypothesis: the descent is counted in the lying share). Five of the unobservable falls (`Subject 1/Fall/01`, `Subject 2/Fall/04`, `Subject 3/Fall/04, 14, 15`) are also among the misses.

## Checkpoint 7 (implementation status)
- New: `src/pipeline.py` (pose, features, fall logic, annotated video, CSV log, JSON events), `src/dev_replay.py` (preview evaluation helpers), overlay in `src/visualization.py`, two optional switches in the logic (`confirm_mode: sliding`, `posture_trigger`), notebook `05_visualization_and_variants.ipynb`.
- 73 unit tests pass in the development environment. The effect of the two switches on the real dev videos is measured in notebook 05 (not available yet).

## Checkpoint 7 results (Colab, notebook 05, dev videos only)
- **73 unit tests passed on Colab. Checkpoint 7: PASSED.**
- **Baseline recall by scenario (35 of 62 detected):** from standing / walking 24 of 36 (0.67); other 5 of 6 (0.83); from sitting 4 of 10 (0.40); on / from the bed 2 of 10 (0.20).
- **Variants (detected of 62 / false-alarm events / daily-activity videos with a false alarm / median latency in s):** baseline 35 / 0 / 0 / 1.94; lower drop (0.2 within 0.8 s) 40 / 0 / 0 / 1.81; sliding confirmation 37 / 1 / 1 / 1.45; sliding + lower drop 43 / 1 / 1 / 1.41; posture trigger only 45 / 13 / 10 / 1.68; posture + sliding + lower drop 49 / 16 / 13 / 1.29; the same + confirm on loss 57 / 19 / 14 / 1.29.
- **Posture-trigger sweep (torso rise 30 / 45 / 60 degrees x window 0.4 / 0.6 / 0.8 s, aspect-ratio rise fixed at 1.0):** 48 to 50 detected with 8 to 21 false alarms, so the torso rise and window barely matter; the aspect-ratio rise was never varied (it is varied in notebook 06).
- **Daily-activity footage:** 9.2 minutes in 61 videos. Rough 95% upper bound of the false-alarm rate: 19.5 per hour (baseline, 0 alarms), 123.7 per hour (posture + sliding + lower drop, 16 alarms), 143.2 per hour (with confirm on loss, 19 alarms).
- **Annotated videos (posture + sliding + lower drop):** `Subject 1/Fall/02` detected at 2.76 s (trigger: posture); `Subject 2/Fall/03` (annotated as falling from 0 s) detected at 0.94 s; **`Subject 2/Fall/22` not detected** (a fall: walking, then falling forward; the state stayed POSSIBLE_FALL for 10 frames and returned to NORMAL; the log had 82 rows for 78 frames, so two people at some frames); **`Subject 1/ADL/01` (sitting then sleeping) produced a false alarm at 2.3 s** (trigger: posture). Offline speed of the full chain: 7 to 28 frames/s.

## Checkpoint 8, part 1 (implementation status)
- New: `src/tuning.py` (grid search with per-subject columns, Pareto front, budget-based pick), `diagnose_video` in `src/dev_replay.py`, notebook `06_diagnosis_and_tuning.ipynb`. 78 unit tests pass in the development environment. The real results need the Colab run.

## Checkpoint 8, part 1 results (Colab, notebook 06, dev subjects only)
- 78 unit tests passed on Colab. **Checkpoint 8 (part 1): PASSED.**
- **Diagnosis of `Subject 2/Fall/22` (baseline settings):** three local ids. Id 1 (the walking person) was in `POSSIBLE_FALL` at about 2.01 s and last seen at 2.35 s; id 2 appeared at 2.15 s already lying (torso 84 degrees, aspect 2.4, `first_armed = False`); id 3 appeared for one frame at 2.28 s. Id 2's torso angle jumps between 84, 72, 53, 71, 47, 84 and 39 degrees while the person lies. Interpretation: several overlapping boxes for one person during the fall, split into different ids by the matcher.
- **False alarms with the Checkpoint 7 combination: 13 of 61 daily-activity videos.** Only 5 are annotated with Sleeping (`Subject 1/ADL/01, 02, 03`, `Subject 2/ADL/03`, `Subject 3/ADL/08`). The others are annotated with Sitting, Walking, Standing or Exercising (`Subject 1/ADL/15, 16`, `Subject 2/ADL/08, 21`, `Subject 3/ADL/04, 05, 06, 19`). `Subject 3/ADL/19` (walking) triggered at 0.86 s.
- **Search of 120 settings (3 min 48 s).** Pareto frontier (torso rise / window / aspect rise / confirm on loss: detected of 62, false-alarm videos of 61, median latency): 70 / 0.45 / 3.0 / on: 51, 1, 1.35 s; **70 / 0.45 / 2.0 / on: 54, 2, 1.35 s**; 70 / 0.30 / 1.0 / on: 56, 5, 1.32 s; 80 / 0.60 / 1.0 / on: 57, 6, 1.34 s; 40 / 0.45 / 1.0 / on: 58, 14, 1.28 s. No setting had zero false-alarm videos. Worst-subject recall of the budget-2 setting: 0.762; worst-subject false-alarm rate 0.062.
- **Person-matcher sensitivity (budget-2 setting):** 54 to 56 detected, 5 to 9 false-alarm events; a more tolerant `center_gate` (1.5) detected 56 but with 9 false-alarm events.

## Checkpoint 8, part 2 (implementation status)
- New: `src/metrics.py` (formal event matching, summary, confusion table, breakdowns), `src/final_evaluation.py` (freeze with checksum, guarded one-time test), two optional switches (`dedupe_iou/containment`, `posture_ignore_edge_cut`), notebook `07_freeze_and_final_test.ipynb`. 85 unit tests pass in the development environment.
- The frozen settings and the test result do not exist yet (Colab run pending). Dev reference numbers with the formal metrics are printed by notebook 07, step 4.

## Checkpoint 8, part 2 results: freeze and the ONE-TIME TEST (Colab, notebook 07)
**Ablation on the dev videos (base = budget-2 setting):** the base setting detected 54 of 62 with 5 false-alarm events (2 daily-activity videos). Merging overlapping boxes of one person (`dedupe_iou` 0.3 or 0.5, or `dedupe_containment` 0.8) gave **55 of 62 with 2 false-alarm events** (still 2 videos); the edge-cut guard alone changed nothing. In `Subject 2/Fall/22` the base setting created 3 local ids and fired a `lost_after_drop` event at 2.35 s; with `dedupe_iou 0.5` only 2 ids are created and the event is a normal `drop_and_stay_low` at 2.48 s.

**Frozen settings (rule fixed in advance):** variant `+ dedupe IoU 0.5`, written to `configs/frozen_v1.yaml`, SHA-256 `d7c1a178a8963ef8438942c9363c06c5744a4646d2bcc4277c24fb0738e51761`, frozen 2026-11-26T08:19:09Z. Main values: sliding confirmation, drop ratio 0.2 within 0.8 s, posture trigger on (torso rise 70 degrees or aspect rise 2.0 within 0.45 s), `confirm_on_loss` on, `dedupe_iou` 0.5, 15 fps sampling.

**Dev reference with the formal metrics (optimistic, tuned on these videos):** TP 55, FN 7, FP 2; precision 0.965; recall 0.887; F1 0.924; latency median 1.35 s, p90 1.84 s; false alarms in daily activities 13.0 per hour (9.2 minutes of footage; 95% upper bound 32.6 per hour); recall 0.87 on the 54 observable falls and 1.0 on the 8 not observable ones.

**FINAL TEST on subject 4 (17 falls, 20 daily-activity videos), frozen settings, run once:**

| Metric | Value | Rough 95% interval (Wilson) |
|---|---|---|
| True positives / false negatives | 12 / 5 | |
| Recall (falls detected) | 0.706 | 0.47 to 0.87 |
| Recall on observable falls | 0.733 (11 of 15) | 0.48 to 0.89 |
| Recall on not observable falls | 0.0 (0 of 1) | |
| False positives | 3 (all in daily-activity videos) | |
| Precision | 0.80 | |
| F1 | 0.75 | |
| Daily-activity videos with a false alarm | 3 of 20 (0.15) | 0.05 to 0.36 |
| False alarms per hour | 55.5 (3.2 minutes of footage), 95% upper bound 111.1 | very uncertain |
| Latency from the annotated fall start | median 1.05 s, 90th percentile 2.22 s (11 falls with a known onset); no early alert | |
| Falls with unknown onset | 1 (`Subject 4/Fall/15`, detected) | |
| Duplicate events / events outside the window | 0 / 0 | |

Video-level confusion: real falls 12 alert / 5 no alert; daily activities 3 alert / 17 no alert.

**Missed falls (5):** all on or from the bed: `Fall/02` (from the bed to the floor), `Fall/05` and `Fall/17` (on the bed from sitting), `Fall/08` (backward on the bed from sitting; the one not observable fall), `Fall/09` (backward on the bed from sitting). **False positives (3):** `ADL/05` (Exercising, Walking), `ADL/06` (Exercising, Walking), `ADL/17` (Walking). By annotated activity: Walking 3 of 7 videos, Exercising 2 of 3, all other activities 0 (Sitting 13, Reading 4, Drinking 4, Sleeping 4, Writing 3, Standing 2, Eating 2).

**By scenario (falls):** on / from the bed 6 of 11; from standing / walking 5 of 5; from sitting 1 of 1.

**Reading the result honestly**
- Recall dropped from 0.887 (dev, tuned) to 0.706 (test), and the share of daily-activity videos with a false alarm rose from 2 of 61 (3.3%) to 3 of 20 (15%). The intervals are wide because the test set is small (17 falls; 3.2 minutes of daily activity). The data do not support a claim above about 0.87 recall or below about 5% false-alarm videos.
- The pattern is consistent with the dev findings: falls from standing or walking are detected reliably; falls on or from the bed are the weak spot; walking and exercising (large body movements, partly visible people) are the false-alarm risk.
- Nothing was changed after seeing the test result. The frozen file and the flag file (`final_test_done.json`) record the protocol.
- The data are indoor home scenes recorded by the dataset authors, not a factory. The numbers say nothing about factory performance.

## Checkpoint 9 (implementation status)
- New: `src/fall_detection_module.py` (`FallDetectionModule`), `src/_shared.py` and `src/shared_compat/` (temporary copy of the README contract, replaced automatically by the official `shared` package when it exists), `configs/frozen_v1.yaml` (rebuilt byte for byte; its SHA-256 matches the one recorded in the test), tests `test_event_schema.py` and `test_module_interface.py`, notebook `08_module_interface.ipynb`. 99 unit tests pass in the development environment. The real-video check (module output equal to the offline result, speed, JSON samples) needs the Colab run.

## Checkpoint 9 results (Colab, notebook 08)
- **Checkpoint 9: PASSED.** 99 unit tests passed on Colab. The module's frozen settings have checksum prefix `d7c1a178a896`, identical to the file used in the final test.
- The module's `started` events equal the offline evaluation on all 8 checked videos (6 dev, 2 test); 0 contract violations over all frames; JSON samples saved.
- **Speed of `process_frame` on a Colab T4 (803 calls, offline):** mean 29.6 ms, median 14.1 ms, 95th percentile 31.1 ms, maximum 9709.6 ms (the first call, model warm-up). About 33.8 frames/s sustained. This is not real-time camera performance.
- **Sample event (`Subject 1/Fall/01.mp4`):** `potential_fall`, `started`, frame 128, confidence 0.838, reason `drop_and_stay_low`, trigger `drop`, drop ratio 0.265, lying fraction 0.933, delay from the start of the drop 0.609 s; `track_id` null, `local_track_id` 1. Normal frame: person 1, state NORMAL, torso angle 2.5 degrees, aspect ratio 0.387.
- `reset()` gave identical results in three runs (event at frame 128); Member 1's ids passed through `context` gave `track_id` 1 and `person_track_id` 1 with 0 violations.

## Checkpoint 10 (implementation status)
- New: `src/camera_adapter.py` (CameraRunner, FileStreamSimulator, check_stream), `scripts/run_on_camera.py`, `scripts/evaluate_live_log.py`, `docs/CAMERA_TESTING.md`, final `README.md`, `docs/FINAL_REPORT.md`. 110 unit tests pass in the development environment (the camera runner is tested with a simulated stream and a fake clock). **Not yet done:** the test on the real camera; the existing `CameraStream` could not be inspected, so what `get_frame()` returns is unverified (`--check-stream` answers it).

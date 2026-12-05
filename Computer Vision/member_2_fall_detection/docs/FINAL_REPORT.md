# Fall Detection (Member 2) - Final Report

## 1. Objective
Detect **potential fall events** in industrial-style video with a pretrained pose model and rule-based temporal analysis, without training a new deep-learning model, and deliver it as a module that follows the shared Operix interface.

## 2. Method
1. **Pose:** `yolo26n-pose.pt` (Ultralytics 8.4.173) gives 17 keypoints per person.
2. **Features per person and frame:** body centre (hips, else shoulders, else box), torso angle from vertical, box aspect ratio, visibility flags. Keypoints below 0.5 confidence are treated as missing; every person is processed separately.
3. **Temporal rules (all times in seconds, so the logic is frame-rate independent):** a **rapid drop** of the hips (0.2 of the body length within 0.8 s) or a **very fast change to a lying posture** (torso +70 degrees or aspect ratio +2.0 within 0.45 s), followed by **staying low** (lying posture in at least 70% of the last second). States: normal, possible fall, confirmed fall, recovery. One `started` event per incident, one `ended` event when the person gets up, a cooldown after it. A person who first appears already lying cannot trigger an event. A person who disappears right after a drop is confirmed (`confirm_on_loss`). Overlapping boxes of one person are merged.
4. **People:** a temporary overlap-based matcher gives local ids; Member 1's ids replace them when connected.

## 3. Data and protocol
GMDCSA-24 v2.1 (CC BY 4.0): 160 videos, 4 subjects, annotated activity intervals in seconds. **Split by subject:** development = subjects 1 to 3 (62 falls, 61 daily-activity videos), test = subject 4 (17 falls, 20 daily-activity videos). Settings were searched **on development subjects only** (per-subject results to detect settings that work for one person only), chosen by a rule written beforehand (best recall with at most 2 of 61 daily-activity videos containing a false alarm and worst-subject recall of at least 0.70), then **frozen with a checksum**. The test was run **once**; a flag file blocks repetition. Nothing was changed afterwards.

## 4. Results
| | Development (tuned, optimistic) | **Final test (subject 4)** |
|---|---|---|
| Falls detected | 55 of 62 (0.89) | **12 of 17 (0.71)**, rough 95% interval 0.47 to 0.87 |
| Precision | 0.965 | **0.80** |
| Daily-activity videos with a false alarm | 2 of 61 | **3 of 20** (0.05 to 0.36) |
| Alert delay after the annotated fall start | median 1.35 s | **median 1.05 s**, 90th percentile 2.22 s |
| False alarms per hour (daily activities) | 13.0 (9.2 min of footage) | 55.5 (3.2 min), 95% upper bound 111 per hour |

**Where it works:** falls from standing or walking, 5 of 5 on the test subject. **Where it fails:** falls on or from the bed, 6 of 11 (all 5 misses); a fall onto a bed looks like lying down on a bed. **False alarms:** 3 of 7 walking videos and 2 of 3 exercising videos on the test subject; no false alarm in sitting, reading, drinking, sleeping, writing, standing or eating videos.
The step from the first baseline (35 of 62 on dev, 0 false alarms) to the final settings (55 of 62, 2 false-alarm videos) came from three measured changes: a lower drop threshold with sliding confirmation, the posture trigger, and merging duplicate boxes (which also fixed a fall that had been missed because one person was split into several ids).

## 5. Software
`FallDetectionModule` implements the team contract (`process_frame`, `reset`, `FrameResult`, `Event`) and was checked frame by frame on real videos: identical to the offline evaluation, zero contract violations, correct reset, correct use of Member 1's track ids. 110 automated tests. On a Colab T4 the median time per frame is 14 ms (mean 29.6 ms; the first call takes about 10 s and is done as warm-up). A local runner (`src/camera_adapter.py`, `scripts/run_on_camera.py`) feeds frames of the existing `CameraStream`, with pacing to about 15 frames/s, duplicate protection, reconnect handling and event/snapshot logging; it has been tested with a simulated stream only.

## 6. Limitations
Indoor home scenes, not a factory; small test set (17 falls); bed falls; false alarms with walking and exercising; angle noise on lying people and partly visible people; local ids without a tracker; the live camera has not been tested yet; speed on the target machine is unknown; the alert comes about 1 to 2 s after the fall begins by design. Full list: `docs/LIMITATIONS.md`.

## 7. Future work
Record our own data with the real camera (staged falls on a mat and **hours** of normal activity) to measure false alarms per hour; connect Member 1's tracker; evaluate scenarios with several people and partial views; collect factory-like footage; consider a small classifier on keypoint sequences **only if** rule tuning on real data stops improving; study the bed-fall cases (for example with scene knowledge such as a marked bed area).

## 8. Reproducibility
Frozen configuration `configs/frozen_v1.yaml`, SHA-256 `d7c1a178a8963ef8438942c9363c06c5744a4646d2bcc4277c24fb0738e51761`. Library versions and checkpoint names: `docs/ENVIRONMENT.md`. Dataset: https://doi.org/10.5281/zenodo.13354453 (cite the dataset authors). All numbers above come from the Colab runs recorded in `docs/RESULTS.md`.

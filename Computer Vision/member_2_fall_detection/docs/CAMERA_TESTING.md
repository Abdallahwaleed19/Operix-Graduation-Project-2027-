# Connecting the fall-detection module to the Operix camera, and how to test it

This guide is for **your local Windows computer on the same network as the camera** (Skyworth LC2308, RTSP over TCP).
Google Colab cannot reach the camera (it is on a private network), so the live test is done locally.

```
camera --RTSP--> your existing CameraStream --frames--> CameraRunner --> FallDetectionModule --> events (JSON lines + snapshots)
```
Nothing in your `CameraStream` is changed. The runner only calls `start()`, `stop()`, `get_frame()` and `is_connected`.
The RTSP URL stays in an **environment variable**: it is never written in a file, a notebook or a command log.

## 0. Three things I could not check (please read)
1. **What `get_frame()` returns** (an image, `None`, a tuple?) is unknown to me. The runner accepts the usual forms, and **Step 3 below shows what yours really returns**.
2. **How fast your laptop is.** Offline on a Colab T4 the whole chain took a median 14 ms and a mean 29.6 ms per frame, but the first call took 9.7 s (the runner does that warm-up before it starts). On a laptop without an NVIDIA GPU it can be much slower. The runner prints the real speed; **below about 8 processed frames/s the results are unreliable** (the rules were evaluated at about 15).
3. **How the camera is mounted.** All our evaluation videos are indoor home scenes. A camera looking from far above, or one that sees only part of a person, will behave differently.

## 1. What you need
- Windows computer on the camera's network, **Python 3.10 to 3.12** (if `pip` cannot install PyTorch, use 3.11).
- The project folder `member_2_fall_detection` (copy it from Drive or Git).
- The weights file `yolo26n-pose.pt` from Drive (`operix-cv/weights/`), copied into `member_2_fall_detection\weights\`.
- Your existing ingestion code (the file that defines `CameraStream`).

## 2. One-time setup (PowerShell)
```powershell
cd C:\Operix                                   # the folder that CONTAINS member_2_fall_detection
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r member_2_fall_detection\requirements.txt
mkdir member_2_fall_detection\weights          # then copy yolo26n-pose.pt into it
python -m pytest member_2_fall_detection\tests -q      # expect: 110 passed
```
If the machine has an NVIDIA GPU, install the CUDA build of PyTorch with the command from pytorch.org (not verified here), then check: `python -c "import torch; print(torch.cuda.is_available())"`.

Find the two facts about your `CameraStream`: **the folder** of the file that defines it (this is `--project-dir`) and **the file name without .py** (this is the first half of `--camera-class`). Example: the file `C:\Operix\ingestion\camera_stream.py` gives `--project-dir C:\Operix\ingestion --camera-class camera_stream:CameraStream`.

Set the camera address for this PowerShell window only (use your real address, it is not saved anywhere):
```powershell
$env:OPERIX_RTSP_URL = "rtsp://<camera-ip>:554/md0_0"
```

## 3. Step A - look at what your camera stream really gives (no model needed)
```powershell
python member_2_fall_detection\scripts\run_on_camera.py --check-stream --project-dir C:\Operix\ingestion --camera-class camera_stream:CameraStream
```
Expected: a short JSON report for 5 seconds.
| Field | Good | Problem |
|---|---|---|
| `was_connected` | `true` | `false`: URL, network, firewall (see section 9) |
| `get_frame returned` | mostly `ndarray` | only `NoneType`: the stream did not deliver; `tuple`: also fine (the runner unpacks it) |
| `frame shapes` | `[[1296, 2304, 3]]` | another size is fine; a grey image (2 dimensions) is not |
| `camera frames per second (distinct)` | about 15 to 20 | much lower: weak network or camera setting |
| `slowest get_frame call (s)` | below 0.1 | large values mean `get_frame()` blocks: tell me |

## 4. Step B - rehearsal WITHOUT the camera (checks the installation)
A video file plays like a live camera, including a simulated disconnection:
```powershell
python member_2_fall_detection\scripts\run_on_camera.py --video C:\videos\fall_example.mp4 --max-seconds 40 --outage 10:8 --show --save-dir out_sim
```
You should see: `warming up ... done`, a window with boxes and states, a line `EVENT STARTED potential_fall` when the person falls, `camera disconnected` / `camera reconnected after 8.0 s - module reset` around second 10, and a summary at the end. Files: `out_sim\events.jsonl`, `out_sim\snapshots\*.jpg`, `out_sim\summary.json`.
Use any dataset video (copy one from Colab/Drive) or a clip you recorded.

## 5. Step C - the live camera
```powershell
python member_2_fall_detection\scripts\run_on_camera.py --project-dir C:\Operix\ingestion --camera-class camera_stream:CameraStream --show --save-dir out_live_01
```
Stop with **q** in the window or **Ctrl+C**. Every 10 s one status line is printed (frames processed per second, events). At the end `summary.json` contains:
- `achieved_fps`: processed frames per second. **Target about 15. Below 8: unreliable.**
- `mean_ms`, `p95_ms`, `max_ms`: time per processed frame.
- `duplicates`, `no_frame`, `errors`: skipped frames and problems.
- `reconnects`, `resets`, `disconnected_s`: what happened with the connection.
- `warnings`: the runner says in words when the speed is too low.

Without a window (for long tests) leave out `--show`.

## 6. Step D - the test plan (do it in this order)
Always use a **crash mat** (gym or judo mat) for staged falls, with a second person present, on the camera's real view. Everyone filmed must agree. Do not fall from a height or onto hard floor.

| # | Scenario | How many / how long | What to record |
|---|---|---|---|
| 1 | Walking, standing, working at the camera | 15 minutes | number of alerts (should be 0) |
| 2 | Sitting down and standing up, bending to pick up, kneeling, squatting | 10 each | alerts |
| 3 | Lying down on the mat slowly on purpose | 5 | alerts |
| 4 | **Staged falls** on the mat: forward, backward, sideways, from sitting | 10 to 20 in total, different directions and distances | exact time of each fall (logbook) and whether an alert came |
| 5 | Fall and get up again | 5 | one `started`, one `ended` |
| 6 | Two people, one falls | 5 | the alert belongs to the right person (check the snapshot) |
| 7 | Partly hidden by furniture; dim light | 5 each | alerts and misses |
| 8 | **Long normal footage** (people working normally) | 30 to 60 minutes | alerts: this gives false alarms per hour |
| 9 | Disconnection: unplug the camera (or its network) for 10 s and for 60 s | 2 each | the runner waits, reconnects, no false alert after reconnect |
| 10 | Speed | during all tests | `achieved_fps` in each `summary.json` |

**Logbook for scenario 4** (a CSV file `falls.csv`, local time, one row per staged fall):
```
start_local,end_local
2026-12-01 14:03:10,2026-12-01 14:03:25
2026-12-01 14:06:40,
```
Then compute the numbers (use your time difference to UTC, for example 2):
```powershell
python member_2_fall_detection\scripts\evaluate_live_log.py --events out_live_01\events.jsonl --logbook falls.csv --utc-offset-hours 2 --normal-minutes 45
```
It prints: falls detected and missed, recall, duplicate events, false alarms, false alarms per hour **with a rough 95% upper bound**, and the alert delay. Agree with your supervisor which results count as acceptable **before** you test; do not change any setting after seeing the results (the same rule as in our final test).

Remember what to expect from the evaluation on the dataset: falls from standing or walking were detected well (5 of 5), falls on or from the bed poorly (6 of 11), walking and exercising produced some false alarms, and the alert comes about 1 to 2 seconds after the fall starts.

## 7. Reading the output files
- `events.jsonl`: one line per event: `event_state` (`started` / `ended`), `event_id`, `confidence`, `attributes.reason`, `wall_time_utc`, `bbox`, `snapshot`.
- `snapshots\<event_id>.jpg`: the frame at the start of each potential fall, with the box and state. **These images show people: store them privately.**
- `summary.json`: counts and speed.

## 8. Connecting the other modules and the backend later
- **Member 1 (person tracking):** pass its person boxes and ids with every frame: `module.process_frame(frame, timestamp, context={"persons": [{"bbox": [x1, y1, x2, y2], "track_id": 7}]})`. Events then carry `track_id` and `attributes.person_track_id`.
- **Backend:** give `CameraRunner(..., on_event=your_function)` a function that receives every `Event` (a dataclass). The module itself never talks to a database; the backend maps `camera_id` to `Camera.id` and stores the snapshot as `EvidenceFile`.

## 9. If something fails
| Problem | What to check |
|---|---|
| `The environment variable OPERIX_RTSP_URL is not set` | run the `$env:` line in the SAME PowerShell window |
| `was_connected: false` | the camera IP, port 554, same network, Windows firewall, RTSP over TCP, the credentials inside the URL |
| `ModuleNotFoundError` for your camera module | wrong `--project-dir` or `--camera-class` (see section 2) |
| `Could not create CameraStream(url)` | your class needs other arguments: adapt `build_stream()` in `scripts\run_on_camera.py` (3 lines) |
| `Weights not found` | copy `yolo26n-pose.pt` into `member_2_fall_detection\weights\` or use `--weights` |
| `achieved_fps` below 8 | no GPU, or a slow machine: use a GPU machine, close other programs, or use a lower-resolution sub-stream of the camera if it has one (check the camera manual; not verified) |
| Window does not open | run without `--show`; install `opencv-python` (not `opencv-python-headless`) |
| Many alerts while people just walk | the scene is different from our data: record a clip (`ffmpeg -rtsp_transport tcp -i <url> -c copy -t 60 clip.mp4`), send it to Colab and review it; do not retune on the live test |

## 10. Safety and privacy
Staged falls only on a mat, with consent, with a spotter. The system reports **potential falls**, not injuries and not health. Do not use it as the only safety measure. Snapshots and videos contain people: keep them on a private disk and delete them when the test is over.

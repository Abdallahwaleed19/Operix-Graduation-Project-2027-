# Operix — Phase 4.3A: Camera Pipeline Failure Investigation & Repair Report

**Date:** 2026-12-15  
**Scope:** Phase 4.3A only — Root-cause diagnosis and surgical repair of the Phase 4.2 `TC-06` RTSP -> FFmpeg -> WHIP -> MediaMTX -> AI pipe failure.  
**Safety Compliance:** Zero production system modifications, zero physical camera `192.168.1.8` connections, zero model weight edits, zero PostgreSQL RLS changes, zero Git commits/pushes.

---

## 1. Exact Root Causes & Diagnostic Evidence

Capturing `-loglevel info` FFmpeg stderr and MediaMTX `v1.9.3` debug/info logs (`task-7525`) exposed three exact causes behind Phase 4.2's `INITIAL_READY: False` and `AI_EVENTS_EMITTED: 0`:

1. **FFmpeg Input Probing / Long-GOP Startup Stall:**
   - `build_ffmpeg_whip_command()` omitted `-analyzeduration` / `-probesize` before `-i <rtsp_url>`, causing FFmpeg to use the `5,000,000 µs` / `5 MB` default probe window (and wait for a second IDR keyframe on long-GOP streams, exceeding the 12.5s readiness check in `TC-06`).
2. **Missing MediaMTX `all_others:` Path Rule in the Phase 4.2 Inline Config:**
   - MediaMTX `v1.9.3` requires `paths: all_others:` (not `paths: all:`) for wildcard dynamic paths. With `all_others:` + bounded probe + `-g 15` test source, FFmpeg established WebRTC ICE/DTLS (`elapsed=1145.22ms`), MediaMTX logged `[WebRTC] ... is publishing to path 'out_cam1', 1 track (H264)`, and `pipe:1` delivered `20,733,952` bytes (`30` `640x360` `bgr24` frames).
3. **`WHIPCameraPublisher` Readiness & Reconnect Backoff Reset Gaps:**
   - `WHIPCameraPublisher` never tracked actual frame delivery (`is_streaming`, `frames_emitted`, `last_exit_code`) and **never called `self._reconnect.record_success(self.camera_id)`** when frames started flowing, leaving `ReconnectManager` backoff escalated across future drops.
   - `WHIPCameraPublisher.stop()` did not wait after `self._proc.kill()` on timeout.

---

## 2. Files Changed & Added

1. **Modified: `EdgeAgent/streaming/whip_publisher.py`**
   - Added `-analyzeduration 2000000 -probesize 2000000` before `-i rtsp_url` in `build_ffmpeg_whip_command()`.
   - Added observable state (`frames_emitted`, `is_streaming`, `last_exit_code`) to `WHIPCameraPublisher`.
   - Called `self._reconnect.record_success(self.camera_id)` and set `self.is_streaming = True` in `_drain_stdout_frames()` once frames arrive.
   - Reset `self.is_streaming = False` and captured `last_exit_code` on exit/reset; added `self._proc.wait(timeout=timeout_s)` after `kill()` in `stop()`.
2. **Added: `EdgeAgent/tests/test_phase_4_3a_pipeline.py`**
   - Isolated 2-camera synthetic RTSP -> `WHIPCameraPublisher` -> MediaMTX `v1.9.3` + `EdgeAIWorker` + interruption/reconnect + cleanup test.
3. **Added: `PHASE_4_3A_CAMERA_PIPELINE_FIX_REPORT.md`** — This report.

---

## 3. Pipeline Verification Breakdown (Separate Conditions)

- **FFmpeg & MediaMTX Versions:** `ffmpeg version 9.1-full_build-www.gyan.dev`, `MediaMTX v1.9.3`.
- **Distinct Conditions Verified in `test_phase_4_3a_rtsp_whip_whep_ai_and_reconnect`:**
  1. **FFmpeg started:** **PASS** (2 concurrent cameras `cam-1` & `cam-2`, single RTSP reader per source: `len(src1['readers']) == 1`, `len(src2['readers']) == 1`).
  2. **WHIP publish accepted & MediaMTX path ready:** **PASS** (`out_cam1.ready == True` and `out_cam2.ready == True`).
  3. **AI frames processed:** **PASS** (`cam1_frames=23`, `cam2_frames=38` raw `640x360` `bgr24` frames; `pub1.is_streaming == True`, `pub2.is_streaming == True`).
  4. **AI events emitted & camera isolation:** **PASS** (`cam1_events=23`, `cam2_events=38`, each event strictly carrying its own `camera_id`).
  5. **Kill/interrupt -> cleanup -> reconnect:** **PASS** — terminating `cam-1` RTSP triggered `on_stream_reset('cam-1')` + `worker.reset_camera('cam-1')` without interrupting `cam-2`; restarting `cam-1` RTSP restored both MediaMTX readiness and AI frame processing in **`reconnect_s = 5.63s`**.
  6. **Process & thread cleanup on `stop()`:** **PASS** (`_proc.poll() is not None`, `not _thread.is_alive()`).
  7. **Browser WHEP playback:** **NOT TESTED** inside Phase 4.3A (Playwright browser playback is deferred to Phase 4.3B).

---

## 4. Test Commands & Actual Results

1. **EdgeAgent + AI + Phase 4.3A Streaming Pipeline (`operix-cv-ppe` Python `3.12.13` CUDA):**
   ```powershell
   & "$env:LOCALAPPDATA\Operix\venvs\operix-cv-ppe\Scripts\python.exe" -m pytest EdgeAgent/tests AI/tests -v
   ```
   - **Result:** **26 passed, 0 failed** (`14.80s`). Includes all Phase 4.1B persistent SQLite queue tests (`test_edge_event_delivery.py` 6/6) and `test_phase_4_3a_pipeline.py` (1/1).
2. **Backend SQLite Regression Suite:**
   ```powershell
   $env:OPERIX_REJECT_PRODUCTION_DB="1"; python -m pytest backend/tests/test_edge_agent_events.py backend/tests/test_event_incident_integration.py backend/tests/test_events.py backend/tests/test_webrtc_streaming.py -v
   ```
   - **Result:** **31 passed, 0 failed** (`3.02s`).

---

## 5. Remaining Blockers

1. **Browser WHEP Video Playback + Live Overlay Verification:** End-to-end Playwright verification of `WebRTCPlayer` + `CameraFeedCard` bounding-box alignment remains for Phase 4.3B.
2. **Physical Camera `192.168.1.8`:** Not tested in Phase 4.3A (isolated synthetic RTSP only).

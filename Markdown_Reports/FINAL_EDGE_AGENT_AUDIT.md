# Operix — Final Edge Agent Audit (`FINAL_EDGE_AGENT_AUDIT.md`)

**Audit Date:** 2026-12-21  
**Scope:** Windows Edge Agent (`EdgeAgent/`), startup scripts, configuration loading, stale credential handling, auto-pairing, heartbeat, camera discovery, WHIP streaming, offline SQLite queue, and graceful shutdown.

---

## 1. Executive Summary

- **Compilation & Unit Tests:** `EdgeAgent/` compiles cleanly (`compileall` exit `0`) and passes **25 passed, 0 failed, 1 skipped** in `0.78s` (exit code `0`, clean termination with zero post-run hang) inside `backend/.venv`.
- **Skipped Test (Honest Environment Status):** `EdgeAgent/tests/test_phase_4_3a_pipeline.py::test_phase_4_3a_rtsp_whip_whep_ai_and_reconnect` was **SKIPPED** because local `infra/mediamtx/bin/mediamtx.exe` or `ffmpeg` is not installed on this workstation.
- **Stale Credentials Root Cause Confirmed (Preserved, NOT Deleted):**
  - `EdgeAgent/.agent_credentials.json` (untracked and ignored by `.gitignore`) currently stores an older `agent_id` (`c6022b4f-2f86-4845-895c-d54c55f0dee3`) paired against `https://operix-backend.fly.dev` prior to the Supabase database migration. Its secret `agent_key` was **not** inspected, printed, modified, or deleted (per Phase 0 & Phase 7 rules).
  - `EdgeAgentConfig.from_env()` (`EdgeAgent/app/config.py:43-56`) already ignores stored credentials whenever `OPERIX_BACKEND_URL` points to a different host than `stored.backend_url`, and prioritizes explicit `EDGE_AGENT_ID` / `EDGE_AGENT_KEY` environment variables over stored credentials.
  - When `OPERIX_BACKEND_URL` matches `https://operix-backend.fly.dev` after a backend database migration, the backend returns HTTP `401`; `BackendClient` records `client.last_auth_error`, refuses to queue auth failures (`test_backend_client_does_not_queue_auth_errors`), and avoids wiping active stream definitions (`test_backend_client_handles_http_401_without_wiping_streams`).
  - **Action Required (Human Approval):** To pair against the migrated Supabase-backed Fly.io backend, back up or remove `EdgeAgent/.agent_credentials.json` on the Edge host and run `.\EdgeAgent\start_agent.ps1` to generate a fresh pairing code and approve it in **Settings → Cameras → Pair Agent**.

---

## 2. Capability & Stability Matrix

| Capability | Status | Verification Type | Notes |
|---|---|---|---|
| Startup script (`EdgeAgent/start_agent.ps1`) & config loading (`EdgeAgentConfig.from_env`) | **PASS** | Code inspection + unit tests | Loads `EdgeAgent/.env`, sets `PYTHONPATH`, resolves weights relative to repo root |
| Credential storage & URL-mismatch protection | **PASS** | Unit tests (`test_credentials_store_roundtrip`, `test_config_ignores_stored_credentials_for_different_backend_url`) | Stored secrets never printed in logs; `.agent_credentials.json` git-ignored |
| Auto-pairing flow (`auto_pair()` in `EdgeAgent/app/main.py`) | **IMPLEMENTED / WARNING** | Code inspection | Minor note: `_post_public_json()` does not pass custom `ssl.SSLContext` when `EDGE_VERIFY_TLS=false` (self-signed dev certs only; fine for HTTPS Fly.io) |
| Heartbeat, discovery commands & stream sync (`run_once`) | **PASS** | Unit tests (`test_stream_manager_*`) | Token refresh updates WHIP publisher in place without restarting FFmpeg |
| Persistent SQLite offline queue, priority flush & 429/5xx/4xx DLQ | **PASS** | Unit tests (`test_edge_event_delivery.py`, `test_stage3_streaming_resilience.py`) | Survives restart; flushes AI events before heartbeats; breaks on 5xx; dead-letters permanent 401/403 |
| Camera RTSP URL credential redaction | **PASS** | Unit tests (`test_sanitize_camera_report_masks_credentials`, `test_whip_command_*`) | Passwords masked as `***:***@` |
| Graceful shutdown (`SIGINT`/`SIGTERM`, `StreamManager.stop_all()`, `EdgeAIWorker.stop()`, `AsyncEventDispatcher.stop()`) | **PASS** | Code inspection + `test_concurrent_producers_non_blocking_ai_and_graceful_shutdown` | Clean thread teardown verified |
| Live MediaMTX + FFmpeg WHIP/WHEP pipeline | **BLOCKED (Environment)** | Skipped (`test_phase_4_3a_pipeline.py`) | Requires local `mediamtx.exe` and `ffmpeg` |
| Physical LAN RTSP / ONVIF camera connectivity | **BLOCKED (Hardware)** | Not tested | No physical LAN IP camera connected in this audit session |
| Live re-pairing against Fly.io / Supabase | **REQUIRES HUMAN APPROVAL** | Not executed | Preserved existing `EdgeAgent/.agent_credentials.json` |

---

## 3. Executed Test Evidence

- **Compile:** `backend\.venv\Scripts\python.exe -m compileall -q EdgeAgent` → exit code `0`.
- **Unit Suite:** `backend\.venv\Scripts\python.exe -m pytest EdgeAgent/tests -v` → **25 passed, 0 failed, 1 skipped** in `0.78s` (exit code `0`).

# Operix — Edge Agent & Streaming Reliability Report

**Date:** 2026-12-21  
**Primary Modules:** `EdgeAgent/`, `infra/mediamtx/`

---

## 1. Status Classification

| Feature / Remediation | Status | Evidence |
| :--- | :--- | :--- |
| `EdgeAgent` & `AI` Unit + Synthetic Pipeline Tests (`EdgeAgent/tests`, `AI/tests`) | **Implemented & Tested (Passed)** | `python -m pytest EdgeAgent\tests AI\tests -q` -> **33 passed, 2 skipped** (all **24** `EdgeAgent/tests` passed). |
| Dual-Camera RTSP -> FFmpeg WHIP -> MediaMTX -> WHEP + AI Worker Pipeline | **Implemented & Tested (Passed)** | `EdgeAgent/tests/test_phase_4_3a_pipeline.py` passed locally with live `mediamtx.exe` and FFmpeg synthetic RTSP streams (`NO_PROXY=127.0.0.1,localhost`). |
| `WHIPCameraPublisher` Non-Blocking Single-FFmpeg + `is_streaming` (`AI=off`) + Thread Lock/Join | **Implemented & Tested (Passed)** | `EdgeAgent/streaming/whip_publisher.py`, `test_stage3_streaming_resilience.py`. |
| Token Refresh Without Killing Live FFmpeg (`restart_on_token_refresh=False`) | **Implemented & Tested (Passed)** | `EdgeAgent/streaming/stream_manager.py` + `whip_publisher.update_publish_token()`; verified in `test_stage3_streaming_resilience.py`. |
| Offline Queue Heartbeat Coalescing & `/events` Priority + `5xx` Halt + `verify_tls` | **Implemented & Tested (Passed)** | `EdgeAgent/communication/offline_queue.py`, `backend_client.py`; verified in `test_stage3_streaming_resilience.py` and `test_phase_4_2_e2e.py` (`TC-03` under PG 19). |
| Repo-Relative Default Weights, `start_agent.ps1` `PYTHONPATH`, Interruptible Loop | **Implemented & Tested (Passed)** | `EdgeAgent/app/config.py`, `main.py`, `start_agent.ps1`. |
| Real Physical Factory LAN RTSP Camera + Remote VPS MediaMTX + TURN | **Not Tested** | Physical factory LAN hardware (`192.168.1.8`) and remote VPS MediaMTX are outside the local workspace sandbox. |
| ONVIF WS-Discovery Full Profile-S & Windows Service Auto-Start Wrapper | **Not Implemented / Incomplete** | `EdgeAgent/discovery/onvif_discovery.py` retains minimal helper stubs; no Windows SCM service installer exists yet. |

---

## 2. Configuration & Path Alignment

- `EdgeAgent/.env.example` documents all runtime and CV environment variables (`OPERIX_BACKEND_URL`, `EDGE_AGENT_ID`, `EDGE_AGENT_KEY`, `EDGE_VERIFY_TLS`, `EDGE_AI_*`).
- `infra/mediamtx/mediamtx.yml` aligns dev callback `authHTTPAddress` to `http://127.0.0.1:8000/api/v1/edge/streams/authorize` and sets `webrtcAllowOrigin: '*'`.
- `.gitignore` excludes `EdgeAgent/.agent_credentials.json`, `EdgeAgent/.edge_offline_queue.db*`, `.env`, and runtime `*.log`.

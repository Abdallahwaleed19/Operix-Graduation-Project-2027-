# Operix Edge Agent — Architecture & Operations Guide

## Purpose

`EdgeAgent/` is the Windows factory-side agent bridging local IP/RTSP cameras inside a plant LAN to the Operix Backend and MediaMTX streaming server without opening inbound ports into the factory network.

---

## Key Components

| Module | File | Responsibility |
| :--- | :--- | :--- |
| Launcher & Config | `EdgeAgent/start_agent.ps1`, `EdgeAgent/app/config.py` | Sets `PYTHONPATH` to repo root, loads `EdgeAgent/.env`, resolves CV weight paths relative to repo root (`_REPO_ROOT`). |
| Agent Runtime | `EdgeAgent/app/main.py` | Auto-pairing (`OPX-` pairing codes / `EDGE_AGENT_ID` + `EDGE_AGENT_KEY`), interruptible `_STOP_EVENT` loop (`SIGINT`/`SIGTERM`), heartbeat sync, camera discovery sync, FFmpeg/AI orchestration. |
| Stream Manager & WHIP Publisher | `EdgeAgent/streaming/stream_manager.py`, `whip_publisher.py` | Spawns one FFmpeg process per active camera (`-f whip` outbound push + optional `rawvideo` `pipe:1`), concurrent RTSP probes, thread-safe `_proc_lock` & `join()`, `update_publish_token()` in place without killing live FFmpeg on token near-expiry. |
| Offline Event Queue & Client | `EdgeAgent/communication/offline_queue.py`, `backend_client.py`, `event_dispatcher.py` | Durable SQLite offline queue (`.edge_offline_queue.db`), coalesces offline heartbeats (`replace_existing=True`), prioritizes `/events` in `fetch_due`, halts flush on HTTP `5xx`, respects `verify_tls` (`EDGE_VERIFY_TLS`), catches `JSONDecodeError`. |
| CV Worker | `EdgeAgent/cv/ai_worker.py` | Consumes bounded drop-oldest frame queues (`maxsize=4`) without blocking WHIP and routes frames through `InferenceOrchestrator.process_frame()`. |
| Discovery | `EdgeAgent/discovery/` | TCP/554 + ARP network discovery (`network_scanner.py`); `onvif_discovery.py` contains minimal/basic helper stubs. |

---

## Startup (Windows)

```powershell
# Copy and fill EdgeAgent/.env from EdgeAgent/.env.example
.\EdgeAgent\start_agent.ps1
```

Key environment variables (`EdgeAgent/.env.example`):
- `OPERIX_BACKEND_URL` (e.g., `https://operix-backend.fly.dev` or `http://127.0.0.1:8000`)
- `EDGE_AGENT_ID`, `EDGE_AGENT_KEY` (leave empty for zero-config pairing via Frontend/Admin)
- `EDGE_AI_ENABLED` (`true` / `false`), `EDGE_AI_DEVICE` (`cuda:0` or `cpu`), `EDGE_AI_PPE_WEIGHTS`, `EDGE_AI_FALL_WEIGHTS`, `EDGE_AI_PPE_FPS`, `EDGE_AI_FALL_FPS`
- `EDGE_VERIFY_TLS` (`true` in production; `false` only for self-signed local lab tests)

---

## Stage 3 Reliability Improvements

- `is_streaming` and reconnection backoff reset now update accurately even when `EDGE_AI_ENABLED=false` (FFmpeg process alive check).
- `StreamManager` sets `restart_on_token_refresh=False` so near-expiry MediaMTX JWT refreshes no longer restart active FFmpeg publishers every ~135 seconds; `update_publish_token()` updates the publish config cleanly.
- `SQLiteOfflineQueue.enqueue(..., replace_existing=True)` prevents offline `send_heartbeat` calls from saturating `EDGE_MAX_OFFLINE_QUEUE` ahead of safety `/events`.
- Physical factory LAN RTSP camera streaming to remote VPS MediaMTX and Windows Service wrapper remain **not verified / pending field validation**.

---

## Safe Re-Pairing Procedure (Resolving Stale HTTP 401 Credentials)

When an Edge Agent receives `HTTP 401` on `/api/v1/edge/agent/heartbeat` or `/api/v1/edge/agent/streams/desired` against the **same** `OPERIX_BACKEND_URL` (for example after rotating keys or migrating the backend database):
1. Check `Operix UI -> Settings -> Cameras -> Pair Agent` (or Edge Agents list) and revoke/rotate the obsolete agent entry if present.
2. On the Edge host, back up rather than silently discarding `EdgeAgent/.agent_credentials.json`, and ensure `EDGE_AGENT_ID` and `EDGE_AGENT_KEY` are empty in `EdgeAgent/.env`:
   ```powershell
   Move-Item EdgeAgent\.agent_credentials.json EdgeAgent\.agent_credentials.json.bak
   ```
3. Restart `.\EdgeAgent\start_agent.ps1`; `auto_pair()` prints a short-lived `OPX-...` pairing code.
4. Enter and approve that code in Operix Web UI (`Factory Admin` or `Factory Manager`). The Edge Agent persists the fresh credentials to `EdgeAgent/.agent_credentials.json` and resumes normal `200 OK` heartbeats and WHIP stream publishing.

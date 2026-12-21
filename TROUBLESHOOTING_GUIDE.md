# Operix Troubleshooting Guide

## 1. Edge Agent Issues

### HTTP 401 on `/api/v1/edge/agent/heartbeat` or `/api/v1/edge/agent/streams/desired`
- **Cause:** Cached credentials in `EdgeAgent/.agent_credentials.json` were paired against a different backend host, or the agent key was rotated/deleted in the Admin UI (`Settings -> Cameras -> Pair Agent`).
- **Fix:**
  - `EdgeAgent/app/config.py` ignores cached `.agent_credentials.json` when `backend_url` does not match `OPERIX_BACKEND_URL`.
  - If you rotated the agent key for the **same** backend URL, remove stale explicit `EDGE_AGENT_ID`/`EDGE_AGENT_KEY` overrides (or after explicitly confirming you want a fresh pairing, delete/backup `EdgeAgent/.agent_credentials.json`), then restart `.\EdgeAgent\start_agent.ps1` to generate a new `OPX-...` pairing code.

### `[WinError 2] The system cannot find the file specified` on WHIP startup
- **Cause:** `ffmpeg` is not installed or not on `PATH` on the Windows host.
- **Fix:** Install FFmpeg (`ffmpeg.exe` on system `PATH`), verify `ffmpeg -version` works in PowerShell, then re-run `.\EdgeAgent\start_agent.ps1`.

### WebRTC stream resets every ~2–3 minutes
- **Cause:** Older code restarted FFmpeg when short-lived publish JWTs approached expiry (`STREAM_TOKEN_TTL_SECONDS`, default `180s`).
- **Fix:** Fixed in `EdgeAgent/streaming/stream_manager.py` and `whip_publisher.py` (`restart_on_token_refresh=False` + `update_publish_token()`). Ensure the latest workspace code is deployed on the Edge Agent machine.

### Loopback HTTP 502 / Timeout in Proxied Shells
- **Cause:** Corporate or sandbox `HTTP_PROXY`/`HTTPS_PROXY` intercepts `127.0.0.1` / `localhost` traffic to Uvicorn or MediaMTX.
- **Fix:** Set `$env:NO_PROXY="127.0.0.1,localhost"` before starting local services or running `test_phase_4_3a_pipeline.py` / E2E tests.

---

## 2. Database & Supabase Issues

### `NotNullViolation: null value in column "factory_id" of relation "discovered_cameras"` on Camera Delete
- **Cause:** Pre-`0005` composite FK `fk_discovered_matched_camera` used `ON DELETE SET NULL` instead of `ON DELETE SET NULL (matched_camera_id)`.
- **Fix:** Apply Alembic `0005_fix_discovered_camera_fk` or run the two-line `ALTER TABLE discovered_cameras ... ON DELETE SET NULL (matched_camera_id)` documented in `SUPABASE_SETUP.md`.

### `DuplicatePreparedStatement` on Supabase Transaction Pooler (`6543`)
- **Cause:** PgBouncer transaction pooling rejects client-side prepared statements.
- **Fix:** `backend/app/core/database.py` passes `prepare_threshold=None` to `psycopg` when `DATABASE_URL` points to PostgreSQL. Verify `DATABASE_URL` goes through `normalize_database_url()`.

### `psycopg.errors.UndefinedTable` / RLS Returning Empty Results in Custom Scripts
- **Cause:** PostgreSQL `FORCE ROW LEVEL SECURITY` uses `is_local=true` settings (`set_tenant_context`). Any `COMMIT` or `ROLLBACK` clears transaction-local context.
- **Fix:** Call `set_tenant_context(db, factory_id=..., user_id=...)` inside each transaction before executing queries with a non-superuser role (`operix_app`).

### Local PostgreSQL 19 Test Failure: `extension "vector" is not available`
- **Cause:** Local Windows PostgreSQL 19 binary installation omits `pgvector` (`vector` extension) whereas Supabase PostgreSQL provides it.
- **Fix:** Migration `0004_ai_rag_and_reconciliation` checks `pg_available_extensions` and falls back to `jsonb` embeddings locally. Running `Operix_Supabase_Setup.sql` verbatim requires a `pgvector`-enabled PostgreSQL instance (e.g., Supabase).

---

## 3. Backend Reports, AI & Environment Issues

### `ModuleNotFoundError: No module named 'openpyxl'` or `'reportlab'`
- **Cause:** System Python lacks PDF/Excel report generator libraries declared in `backend/requirements.txt`.
- **Fix:** Install `pip install -r backend/requirements.txt` inside your backend virtualenv (`ReportExportService` catches `ImportError` at API runtime and returns controlled `ReportExportError` instead of an unhandled crash).

### `APP_ENV=production` Rejected by `workforce_analytics` / `backend` at Startup
- **Cause:** Production safety guards reject empty/default `SECRET_KEY`, `WS_TICKET_KEY`, `DEFAULT_CV_API_KEY`, default `OPERIX_FACTORY_ID` sentinel (in `workforce_analytics`), `sqlite://`, or `localhost` DSNs when `APP_ENV=production`.
- **Fix:** Set `$env:APP_ENV="test"` or `"development"` for local testing, or configure valid production secrets and Supabase `DATABASE_URL`.

---

## 4. Frontend & WebSocket Issues

### WebSocket Closes Repeatedly in React StrictMode or Development
- **Cause:** StrictMode mounts/unmounts components twice; older clients opened orphaned sockets after unmount.
- **Fix:** Fixed in `Frontend/src/services/websocketService.js` via `_connectSeq` cancellation check and single-use `POST /api/v1/auth/ws-ticket` flow (`/ws/v2/events?ticket=...`). Ensure Redis is running and reachable from the backend.

### `EditCameraPage` / `EditSensorPage` / `EditRulePage` Fails After Direct Browser Refresh
- **Cause:** `DataContext` is still hydrating on initial page load or masked `rtsp://***:***@` URLs were submitted unchanged.
- **Fix:** Direct `get*ById()` hydration fallback + HTTP `422` masked-credential protection are implemented across `DeviceService.update_camera()` and the edit pages.

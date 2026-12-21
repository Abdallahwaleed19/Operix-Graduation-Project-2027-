# Operix — Phase 4.3C: Full Browser End-to-End Validation Report

**Date:** 2026-12-15  
**Scope:** Phase 4.3C ONLY — Real-browser End-to-End validation (`TC-B01` through `TC-B07`) against isolated PostgreSQL 19.0 (`FORCE ROW LEVEL SECURITY`), FastAPI Uvicorn, and Vite React frontend.  
**Safety Compliance:** No production Neon connections, no production credentials, no production migrations, no Git commits/pushes, and no deployment.

---

## 1. Environment & Browser Versions

- **OS:** Windows
- **Backend Runtime:** Python `3.14.10`, FastAPI + Uvicorn
- **Database:** Isolated ephemeral PostgreSQL `19.0` (`alembic upgrade head` `0000 -> 0004`, non-superuser role `operix_app` with `NOSUPERUSER NOBYPASSRLS`, `FORCE ROW LEVEL SECURITY` enabled)
- **Redis Shim:** In-process async Redis shim in E2E harness supporting `/api/v1/auth/ws-ticket` and `/ws/v2/events`
- **Frontend:** React `18.3.1`, Vite `6.4.6` (`VITE_USE_MOCK_DATA=false`)
- **Browser Automation:** Playwright Python `1.66.0` (isolated in scratch venv)
- **Real Browser:** Google Chrome `158.0.8127.109` (`channel="chrome"`, headless)

---

## 2. Exact Startup Commands

The isolated Browser E2E environment and verification suites are launched via:

1. **Browser E2E Orchestrator (PG19 + Alembic + Uvicorn + Vite + Chrome Playwright):**
   ```powershell
   python -u "<scratch>/e2e_orchestrator.py"
   ```
   Inside `e2e_orchestrator.py`:
   - `initdb.exe` + `pg_ctl.exe -D <pg_data> -o "-p <pg_port> -h 127.0.0.1" start`
   - `python -m alembic upgrade head` (`backend/`)
   - `uvicorn` serving `create_application()` with `APP_ENV=development`, `ALLOW_TEST_AUTH_FALLBACK=False`, `OPERIX_REJECT_PRODUCTION_DB=1`, and `AppSession` (`operix_app`)
   - `npm.cmd run dev -- --host 127.0.0.1 --port <frontend_port> --strictPort` (`Frontend/`) with `VITE_API_BASE_URL`, `VITE_WS_URL`, `VITE_USE_MOCK_DATA=false`
   - `scratch/e2e-venv/Scripts/python.exe scratch/run_playwright_scenarios.py`

2. **PostgreSQL 19 `FORCE RLS` Regression Suite:**
   ```powershell
   python -u "<scratch>/run_pg_tests.py"
   ```

3. **Backend SQLite Regression Suite:**
   ```powershell
   $env:OPERIX_REJECT_PRODUCTION_DB="1"; python -m pytest backend/tests/test_edge_agent_events.py backend/tests/test_event_incident_integration.py backend/tests/test_events.py backend/tests/test_webrtc_streaming.py -v
   ```

4. **Frontend Unit Tests & Production Build:**
   ```powershell
   Push-Location Frontend; node --test tests/phase_4_1c.test.mjs; npm run build; Pop-Location
   ```

---

## 3. Test Scenarios & Results

| Scenario | Status | Summary of Verified Behavior |
| :--- | :--- | :--- |
| **TC-B01 — Authentication & Navigation** | **PASS** | Unauthenticated `/events` & `/alerts` redirected to `/login`; real `POST /api/v1/auth/login` against PG19 succeeded; sidebar navigation rendered; `Sign Out` cleared session and re-blocked protected routes. |
| **TC-B02 — Events Page** | **PASS** | Loaded 24 seeded Factory Alpha events (`20` on Page 1, `4` on Page 2 via `Next`/`Previous`); filter to `fire` showed empty state; simulated `500` error showed error banner; zero Factory Beta events exposed. |
| **TC-B03 — Incidents Page** | **PASS** | Loaded real incidents from `GET /api/v1/incidents`; live `POST /api/v1/edge/agent/events` (`ppe_violation`) processed without duplicate incidents. |
| **TC-B04 — Alerts Page** | **PASS** | Loaded alerts from `GET /api/v1/alerts`; Factory Beta alert excluded; detail panel rendered linked incident, events, and `AlertDelivery` records; severity filter worked; live `fall` `started` event triggered `alert_created` WS merge without duplicates; no `Acknowledge`/`Resolve` buttons rendered. |
| **TC-B05 — Live Monitoring** | **PASS** | Verified 2 camera cards (`Alpha-Cam-01`, `Alpha-Cam-Offline`), 2 `<video>` elements, 4 simultaneous `.detection-box` overlays from fresh multi-detection `POST /api/v1/edge/agent/events` calls, and `data-stream-state="offline"` on inactive camera (synthetic data only; no real RTSP camera). |
| **TC-B06 — WebSocket Recovery & Isolation** | **PASS** | Verified `Live stream active` (`WS_STATUS.CONNECTED`), simulated offline disconnect and auto-recovery, confirmed cross-factory `GET /api/v1/alerts/{factory_b_alert_id}` returned `404`, and verified Factory Beta `POST /api/v1/edge/agent/events` never appeared in Factory Alpha's UI or WS stream. |
| **TC-B07 — Responsive UI & Console** | **FAIL** (partial: layout/JS PASS, console errors present) | Tested desktop (`1440x900`) and mobile (`390x844`) across `/`, `/events`, `/incidents`, `/alerts`, `/monitoring` with **0 horizontal overflow**, **0 React `pageerror` exceptions**, and **0 unexpected HTTP errors** on tested routes; marked **FAIL** strictly because console errors were logged (detailed in Section 5). |
| **Real RTSP Camera / MediaMTX Live Video** | **NOT TESTED** | Out of scope for isolated synthetic browser test without MediaMTX / physical camera; `WebRTCPlayer` connection attempts to `localhost:8889` produced `ERR_CONNECTION_REFUSED`. |

---

## 4. Screenshots & Artifacts

- Mobile viewport (`390x844`) verification screenshot captured at:
  `C:\Users\DELL\.gemini\antigravity\brain\bb326d26-04de-4b8a-b13f-c5c8c77507b1\scratch\screenshots\tc_b07_mobile_monitoring.png`

---

## 5. Console & Network Errors

- **React / JS `pageerror` exceptions:** `0`
- **Unexpected HTTP errors on tested routes:** `0`
- **Browser Console Errors observed during `TC-B01`..`TC-B07`:**
  1. `Access to fetch at 'http://127.0.0.1:<backend_port>/api/v1/reports' ... blocked by CORS policy` + `Failed to load resource: net::ERR_FAILED`:
     - **Root cause:** Background `DataContext` fetch to `GET /api/v1/reports` hit `ModuleNotFoundError: No module named 'openpyxl'` inside `backend/ai-services/reports_generation/generators/excel_generator.py` in the local Python `3.14.10` environment, causing an unhandled `500` before CORS headers were attached.
  2. `Failed to load resource: net::ERR_NAME_NOT_RESOLVED`:
     - **Root cause:** External Google Fonts (`fonts.googleapis.com`) cannot resolve in the offline sandbox with `--no-proxy-server`.
  3. `Failed to load resource: net::ERR_CONNECTION_REFUSED`:
     - **Root cause:** `WebRTCPlayer` probing local MediaMTX WHEP endpoint (`localhost:8889`) while MediaMTX is not running in this synthetic browser test.

---

## 6. Bugs Discovered & Fixes Applied

### Bug 1 — `POST /api/v1/auth/login` & `/auth/refresh` Failed Under PostgreSQL `FORCE ROW LEVEL SECURITY`
- **Symptom:** Logging in via the browser (`POST /api/v1/auth/login`) against PostgreSQL 19.0 (`operix_app` `NOSUPERUSER NOBYPASSRLS`) failed with `403 NOT_A_MEMBER: User does not have any active factory membership.`
- **Root Cause:** `_resolve_active_membership()` in `backend/app/api/v1/endpoints/auth.py` inner-joined `FactoryMembership` with `Factory` before calling `set_tenant_context()`. Under `FORCE ROW LEVEL SECURITY`, `factory_memberships` (`membership_read`: `factory_id = app_factory_id() OR user_id = app_user_id()`) and `factories` (`tenant_isolation`: `id = app_factory_id()`) both returned 0 rows.
- **Fix Applied:**
  1. Updated `set_tenant_context()` in [database.py](file:///d:/VS_Works/project_MNU/Operix-Graduation-Project-2027-/backend/app/core/database.py) so `factory_id` is `Optional[UUID] = None` (passing `""` when not yet resolved so PostgreSQL `app_factory_id()` returns `NULL` safely).
  2. Updated `_resolve_active_membership()` in [auth.py](file:///d:/VS_Works/project_MNU/Operix-Graduation-Project-2027-/backend/app/api/v1/endpoints/auth.py) to first set user-scoped RLS context (`user_id=user_id`), query `FactoryMembership` rows for that user, and then set each candidate `factory_id` in RLS context before loading `Factory` and `Role`.
- **Regression Test Added:** `test_pg_login_and_refresh_under_force_rls` in [test_alerts_api_force_rls.py](file:///d:/VS_Works/project_MNU/Operix-Graduation-Project-2027-/backend/tests/test_alerts_api_force_rls.py) (also fixed `_override_get_db()` in that test fixture to `commit()`/`rollback()` like production `get_db()`).

---

## 7. Regression & Final Verification Results (Executed After Final Edits)

- **PostgreSQL 19.0 `FORCE ROW LEVEL SECURITY` Suite (`test_alerts_api_force_rls.py`, `test_postgresql_force_rls.py`, `test_phase_4_2_e2e.py`):**
  - **PASS:** `9 passed, 2 warnings in 30.84s` (including `test_pg_login_and_refresh_under_force_rls`).
- **Backend SQLite Regression Suite (`test_edge_agent_events.py`, `test_event_incident_integration.py`, `test_events.py`, `test_webrtc_streaming.py`):**
  - **PASS:** `31 passed, 4 warnings in 5.26s`.
- **Frontend Unit Tests (`Frontend/tests/phase_4_1c.test.mjs`):**
  - **PASS:** `4 passed, 0 failed`.
- **Frontend Production Build (`npm run build`):**
  - **PASS:** `vite build` succeeded (`1673 modules transformed`, built in `11.47s`).

---

## 8. Remaining Blockers

1. **Missing `openpyxl` in local Python 3.14 environment:** Causes `GET /api/v1/reports` to fail with `ModuleNotFoundError: No module named 'openpyxl'`.
2. **`Alert` Acknowledge / Resolve Schema Gap (from Phase 4.3B):** `AlertStatus` only supports `pending`, `dispatched`, `failed` and `alerts` lacks `acknowledged_*`/`resolved_*` columns.
3. **Live MediaMTX / Real Camera Stream:** Not running in this isolated browser E2E environment.

---

## 9. Synthetic vs. Real Camera Testing Distinction

- **Verified with synthetic data:** Camera inventory (`Alpha-Cam-01`, `Alpha-Cam-Offline`), `POST /api/v1/edge/agent/events` payloads, real-time bounding box overlays (`.detection-box`), `<video>` element rendering, and offline camera state (`data-stream-state="offline"`).
- **Not verified in this phase:** Live RTSP ingestion from a physical camera through FFmpeg -> MediaMTX WHIP -> browser WHEP video playback.

---

## 10. Final Readiness Assessment

- Core tenant-isolated browser workflows (`Login`, `Logout`, `Events`, `Incidents`, `Alerts`, `Live Monitoring` overlays, `WebSocket` ticket auth & recovery, and `Factory A/B` isolation) are **verified end-to-end against PostgreSQL 19 `FORCE ROW LEVEL SECURITY`**.
- The platform is **not yet declared production-ready** until:
  1. `openpyxl` (and any other `reports_generation` dependencies) are verified in the target runtime,
  2. Live MediaMTX + real/synthetic RTSP WHEP playback is verified alongside the browser UI if required, and
  3. The `auth.py` / `database.py` fixes are reviewed and explicitly approved for deployment.

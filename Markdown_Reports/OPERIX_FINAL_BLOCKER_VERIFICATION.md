# Operix — Final Blocker Verification Report

**Date:** 2026-12-21  
**Branch / HEAD:** `main` @ `32761394517a34d15f279431c40f9d9746dfe480`  
**Scope:** Focused final verification of the Supabase migration, Edge Agent HTTP `401` failures, end-to-end Alerts lifecycle, remaining test/dependency gaps, GPU inference status, and Git safety. Zero commits, pushes, resets, index modifications, or production DB mutations were performed.

---

## Executive Readiness Verdict

| Milestone | Status | Basis & Blocking Gates |
| :--- | :--- | :--- |
| **Ready for Local Integration** | **YES** | Backend API, PostgreSQL 19 `FORCE RLS`, Edge Agent pipeline, multi-model CV contract layer, and React SPA pass all local verification suites (`profileAndTheme.test.js` fixed to `17/17`; `Frontend` `193/193` + `vite build`; `PG 19 FORCE RLS` `9/9`; `EdgeAgent+AI` `35 passed, 2 skipped`). |
| **Ready for Staging Verification** | **CONDITIONAL (Configuration Needed)** | Requires creating `backend/.env` / staging env pointing at the target PostgreSQL/Supabase instance, installing `backend/requirements.txt` (`openpyxl`, `reportlab`) & CV packages in a host-approved venv, and re-pairing `EdgeAgent` credentials against the target DB. |
| **Ready for Production Deployment** | **NO — BLOCKED** | Blocked pending: (1) authorized verification of live **Supabase** schema, `operix_app` `NOBYPASSRLS`, `operix_edge_auth` / `public.authenticate_edge_agent`, and `edge_agents` data; (2) resolving live Edge Agent `HTTP 401` by re-pairing or provisioning active `edge_agents` credentials in Supabase; (3) physical RTSP camera + GPU venv + missing external CV model validation; (4) product decision on whether Alerts need direct read/acknowledge/resolve fields vs current Incident-level workflow. |

---

## 1. Supabase Migration Verification

| Check | Result | Evidence |
| :--- | :--- | :--- |
| **Local Backend DB Configuration** | **SQLite / Local Default PG (No Supabase locally)** | `backend/.env` is **absent**. `backend/.env.test` configures `DATABASE_URL=sqlite:///./test_operix.db`. `backend/app/core/config.py` defaults to `postgresql+psycopg://postgres:postgres@localhost:5432/operix_db`. |
| **Production Backend Supabase Documentation / Config in Git** | **NOT DOCUMENTED / NOT IN REPO** | Repo-wide search across `.py`, `.yml`, `.toml`, `.md`, `.sql`, `.ps1`, `.sh`, `.env*` found **0 references to `supabase`**. Production `DATABASE_URL` lives externally in Fly.io runtime secrets (`backend/fly.toml` omits DB DSNs). |
| **Old Neon References: Stale Docs vs Active Code** | **Both Stale Docs & Active Helper Scripts** | **Active scripts:** `scripts/seed_dev_synthetic_data.py` retains `PROD_HOST_FINGERPRINT = "ep-twilight-tree-bgf00wrn"` (`verify_non_production_target` only flags Neon explicitly; Supabase protection relies on `APP_ENV=production`), and `scripts/migrate_to_prod_db.ps1` shows an example `ep-xxx.aws.neon.tech` URI. **Stale docs/reports:** `DATABASE_GUIDE.md`, `DEPLOYMENT_GUIDE.md`, and Phases `4.0`–`6` reports still name Neon as the cloud DB host. |
| **Supabase Schema Match (`models` vs `alembic`)** | **NOT VERIFIED LIVE** (Local PG 19 Passes) | Local PG 19.0 runs Alembic `0000`–`0004` matching SQLAlchemy models cleanly (`9/9` `FORCE RLS` + offline `--sql` `33` tables, `7` `FORCE RLS`). Live Supabase schema/data was **not** accessed without authorization. |
| **Supabase RLS Policies & Roles Hazard** | **NOT VERIFIED LIVE — HIGH MIGRATION RISK** | 1) `scripts/migrate_to_prod_db.ps1` uses `pg_dump ... --no-owner --no-privileges`, which **strips** PostgreSQL roles (`operix_app`, `operix_edge_auth`) and function ownership/grants during dump-restore.<br>2) `0002_edge_rls_auth_fn.py` creates `operix_edge_auth NOLOGIN BYPASSRLS` and runs `ALTER FUNCTION public.authenticate_edge_agent(...) OWNER TO operix_edge_auth` — on managed Supabase, restricted project roles often cannot grant `BYPASSRLS` cleanly or match default `postgres` pooler permissions. Live verification of Supabase `pg_roles` and `pg_policies` is mandatory before relying on tenant isolation in production. |

---

## 2. Edge Agent HTTP `401` Investigation (`heartbeat` & `streams/desired`)

### Endpoints Observed Failing
- `POST /api/v1/edge/agent/heartbeat` -> `401 Unauthorized`
- `GET /api/v1/edge/agent/streams/desired` -> `401 Unauthorized`

### Verified Root Causes
1. **Stale Cached Local Credentials Across DB Migration:**
   - Redacted local inspection confirmed `EdgeAgent/.env` sets `OPERIX_BACKEND_URL=https://operix-backend.fly.dev` with empty `EDGE_AGENT_ID` and `EDGE_AGENT_KEY`.
   - `EdgeAgent/app/config.py` loaded existing cached credentials from `EdgeAgent/.agent_credentials.json` (`agent_id` prefix `68141c33`, bound to `https://operix-backend.fly.dev`).
   - Because `cfg.agent_id` and `cfg.agent_key` were populated, `EdgeAgent/app/main.py` (`if not cfg.agent_id or not cfg.agent_key:`) **skipped `auto_pair(cfg)`** and sent those old `X-Agent-Id` / `X-Agent-Key` headers on every request.
2. **Backend Validation Rejection (`backend/app/api/deps.py:require_edge_agent_auth`):**
   - On PostgreSQL, `require_edge_agent_auth` computes `hash_refresh_token(x_agent_key)` (`SHA-256`) and invokes `SELECT public.authenticate_edge_agent(:agent_id, :key_hash)` against `public.edge_agents` (`WHERE id = p_agent_id AND agent_key_hash = p_key_hash AND is_active = true`).
   - When Fly.io migrated the backend database from the expired Neon host to **Supabase**, any mismatch — missing `68141c33-...` row in Supabase `public.edge_agents`, changed `agent_key_hash`, deactivated agent, or missing `operix_edge_auth`/`authenticate_edge_agent` lookup row — returns `NULL` -> **`HTTP 401 INVALID_EDGE_AGENT`**.
3. **Edge Agent Bugs Found & Safely Fixed (Preserving Strict Auth):**
   - [`EdgeAgent/app/config.py`](EdgeAgent/app/config.py): Stored credentials from `.agent_credentials.json` are now used **only** when stored `backend_url` matches the effective `OPERIX_BACKEND_URL` (prevents sending stale credentials from one backend URL to another).
   - [`EdgeAgent/communication/backend_client.py`](EdgeAgent/communication/backend_client.py) & [`EdgeAgent/app/main.py`](EdgeAgent/app/main.py):
     - Added explicit `HTTP 401`/`403` error logging (`last_auth_error`) instructing operators to re-pair or verify the agent row in the migrated database rather than failing silently on heartbeat.
     - Fixed `BackendClient.get_desired_streams()` returning `[]` on `HTTP 401`/network errors; it now returns `None` on failed requests so `main.py` skips `stream_manager.sync_streams(...)` instead of tearing down active camera publishers during auth/network failures.
   - Added 2 regression tests in [`EdgeAgent/tests/test_stage3_streaming_resilience.py`](EdgeAgent/tests/test_stage3_streaming_resilience.py).

> **Required Operator Action on the Factory Edge PC (Not Executed Automatically):** Delete or rotate stale `EdgeAgent/.agent_credentials.json` (or populate valid `EDGE_AGENT_ID`/`EDGE_AGENT_KEY` created against the active Supabase DB) and re-run zero-config auto-pairing via the UI (`Settings -> Cameras -> Pair Agent`).

---

## 3. Alerts End-to-End Lifecycle Verification

Verified directly across `backend/app/models/incidents.py`, `backend/app/services/event_service.py`, `backend/app/services/alert_service.py`, `backend/app/api/v1/endpoints/alerts.py`, `Frontend/src/context/DataContext.jsx`, `Frontend/src/components/common/Navbar.jsx`, and `Frontend/src/pages/alerts/AlertsPage.jsx`:

| Stage | Status | Verified Implementation / Gap |
| :--- | :--- | :--- |
| **1. CV Detection / Event Trigger** | **Implemented & Tested** | `POST /api/v1/edge/agent/events` & `EventService.ingest_event()`. |
| **2. Rule Evaluation** | **Implemented & Tested** | `RuleEvaluationService` matches active factory/camera/zone/sensor `SafetyRule` bounds. |
| **3. Alert Creation** | **Implemented & Tested** | `EventService` creates `Alert` + channel `AlertDelivery` rows when `should_notify=True`. |
| **4. Database Persistence** | **Implemented & Tested** | Persisted in `alerts` and `alert_deliveries` (`AlertStatus`: `pending \| dispatched \| failed`). |
| **5. WebSocket Delivery** | **Implemented & Tested** | `EventService` emits `alert_created` strictly **post-commit** via ticket-authenticated `/ws/v2/events`. |
| **6. Frontend Display** | **Implemented & Tested** | `DataContext.jsx` merges `alert_created` via `realtimeMerge.js`; `AlertsPage.jsx` displays paginated/filterable alerts and detail drawer (`GET /api/v1/alerts`, `GET /api/v1/alerts/{id}`). Note: `Navbar.jsx` header Bell icon displays open **Incidents**, not Alerts. |
| **7. Read / Unread State on Alerts** | **MISSING (By Schema)** | `Alert` model has **no** `is_read` / `read_at` columns and **no** mark-read REST route. |
| **8. Acknowledgment on Alerts** | **MISSING ON ALERTS (Implemented on Parent `Incident`)** | `alerts.py` is read-only (`GET` only). Operators acknowledge the parent incident (`PATCH /api/v1/incidents/{id}/acknowledge`), as noted in `AlertsPage.jsx` UI banner. |
| **9. Resolution on Alerts** | **MISSING ON ALERTS (Implemented on Parent `Incident`)** | Operators resolve the parent incident (`PATCH /api/v1/incidents/{id}/resolve`), and `fall_ended` resolves the matching active incident (`EventService`). No direct resolve field/endpoint exists on `Alert`. |
| **10. Duplicate Prevention** | **Implemented & Tested** | `EventService` enforces `_INCIDENT_DEDUP_WINDOW_S = 60` (`return staged_ws` before alert generation) plus event idempotency (`uq_event_factory_id`) and client WS dedup in `mergeRealtimeAlert`. |
| **11. RBAC & Tenant Isolation** | **Implemented & Tested** | JWT auth + `_get_scoped_db` + PostgreSQL `FORCE RLS` verified on `/api/v1/alerts*` (`test_alerts_api_force_rls.py`: cross-factory alert returns `404`). |

---

## 4. Remaining Test Failures, Missing Dependencies & GPU Verification

| Item | Investigation Result | Action & Current Test Result |
| :--- | :--- | :--- |
| **`Frontend/src/services/__tests__/profileAndTheme.test.js` (2 Failures)** | Legacy assertions checked for removed `Navbar.jsx` `navigate('/profile')` (moved to `Sidebar.jsx`, verified by `uiAuditVerification.test.js`) and removed inline `top: '24px', right: '28px'` on `AuthLayout.jsx` (moved to `.auth-topbar` CSS in `pages.css`). | **Fixed safely** in `profileAndTheme.test.js` to validate `Sidebar.jsx` profile nav + `AuthLayout.jsx` / `pages.css` `.auth-topbar` layout. Re-run: **17 passed, 0 failed**. Combined across all 7 Frontend test files: **193 passed, 0 failed** + `vite build` exit `0` (`9.69s`). |
| **`openpyxl` & `reportlab` Report Tests (`test_excel_generator.py`, `test_pdf_generator.py`)** | System Python `3.14.10` (`pip list`) has neither `openpyxl` nor `reportlab` installed (both are pinned in `backend/requirements.txt`). Also absent from `operix-cv-ppe`. | **Not Run (Environment Package Gap)** — requires installing `backend/requirements.txt` in a team-approved virtualenv. Wait-safe fallback tests (`test_report_data.py`, `test_report_service.py`, `test_reports_security.py`) pass (`115 passed, 51 live-DB skipped` across `ai-services`). |
| **CV Dependencies & Skipped Tests (`AI/tests`)** | System Python `3.14.10` has `numpy 2.5.5`, `torch 2.15.0+cpu`, and `torchvision 0.29.2`, but lacks `cv2`, `pandas`, and `ultralytics`, causing `2` `pytest.importorskip` skips in `AI/tests`. Those packages **exist** on disk inside `%LOCALAPPDATA%\Operix\venvs\operix-cv-ppe` (`torch 2.6.0+cu124`, `ultralytics 8.4.220`, `cv2`, `pandas`) and `operix-cv-fall`. | **Fixed `EdgeAgent` & re-ran `EdgeAgent\tests AI\tests`:** **35 passed, 2 skipped** (`19.43s`; all `26/26` `EdgeAgent/tests` passed). The 2 skipped `AI/tests` remain skipped in system Python 3.14. |
| **GPU Inference Verification** | System Python `torch 2.15.0+cpu` reports `cuda_avail=False, device_count=0`. Executing `%LOCALAPPDATA%\Operix\venvs\operix-cv-ppe\Scripts\python.exe` raises `Access is denied` (`UnauthorizedAccessException`) due to Windows Application Control policy. | **NOT RE-VERIFIED IN THIS SESSION (Host Policy Blocked).** Prior GPU FPS numbers (`48.43` / `48.22` / `32.64` FPS) remain verified through previous Phase 1.6/2.0 logs only. |
| **PostgreSQL 19 `FORCE RLS` & E2E (`run_pg_tests.py`)** | Re-executed **after** `EdgeAgent` fixes. | **9 passed in 18.93s** (`test_alerts_api_force_rls.py`, `test_postgresql_force_rls.py`, `test_phase_4_2_e2e.py`). |

---

## 5. Final Git Safety Verification

- **Current Branch:** `main`
- **HEAD Commit:** `32761394517a34d15f279431c40f9d9746dfe480`
- **Staged Files (`git diff --cached --name-only`):** `0` (Git index untouched)
- **Working Tree Before Writing This File:** `169` total (`84` modified, `85` untracked; `170` total including this report)
- **User / Teammate Changes:** All existing modified/untracked files preserved cleanly; zero destructive Git commands executed.

---

## 6. Approved Next Steps Required Before Production Cutover

1. **Supabase DB Audit (With Authorization):** Inspect live Supabase PostgreSQL `alembic_version`, installed extensions (`citext`, `pgvector`), `operix_app` (`NOSUPERUSER NOBYPASSRLS`) and `operix_edge_auth` roles, `public.authenticate_edge_agent(uuid, varchar)`, RLS policies (`FORCE ROW LEVEL SECURITY`), and update docs/scripts (`scripts/migrate_to_prod_db.ps1`, `scripts/seed_dev_synthetic_data.py`, `DATABASE_GUIDE.md`, `DEPLOYMENT_GUIDE.md`) to reflect Supabase instead of Neon.
2. **Resolve Live Edge Agent `401`:** Verify `edge_agents` rows in Supabase and reset/re-pair `EdgeAgent/.agent_credentials.json` on factory hosts via `Settings -> Cameras -> Pair Agent`.
3. **Host Venv Execution:** Run `pytest` for Excel/PDF generators and GPU CV models inside a Windows Application Control-approved virtual environment with `backend/requirements.txt` and CUDA PyTorch/Ultralytics.
4. **Alerts UX Decision:** Confirm whether parent-Incident Acknowledge/Resolve satisfies project requirements or if direct Alert read/acknowledge/resolve columns and endpoints should be added in a future migration.

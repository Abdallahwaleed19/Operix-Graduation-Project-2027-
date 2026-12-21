# Operix — Phase 4.4A: Infrastructure & Deployment Readiness Audit Report

**Date:** 2026-12-16  
**Scope:** Phase 4.4A ONLY — Read-only infrastructure, repository, deployment, streaming, and operational readiness audit.  
**Strict Mode Compliance:** No source code modified, no deployment configs changed, no production Neon/Fly.io/Vercel access or mutations, no secrets printed, and no Git commits/pushes.

---

## 1. Executive Summary

Operix has a coherent multi-tier architecture (FastAPI + SQLAlchemy/Alembic on Fly.io, PostgreSQL/Neon with `FORCE ROW LEVEL SECURITY`, React + Vite on Vercel, Windows Edge Agent with persistent SQLite queue, and MediaMTX WebRTC WHIP/WHEP), and local isolated validation through Phase 4.3C.1 has verified core backend, `FORCE RLS`, and browser workflows.

However, **several CRITICAL and HIGH infrastructure/deployment blockers** prevent immediate production release:
1. **Git Hygiene (`FAIL` — HIGH):** `main` currently has **85** modified/untracked entries, including two tracked `.pt` model weight files (`Computer Vision/member_2_fall_detection/yolo26n-pose.pt`, `weights/best_v2.pt`), one untracked `.pt` (`best_repacked.pt`), and `EdgeAgent/.env` present locally.
2. **Backend Production Guards (`FAIL` — CRITICAL):** `backend/app/core/config.py` defines hardcoded default secrets (`SECRET_KEY`, `DEFAULT_CV_API_KEY`) and default localhost URLs (`DATABASE_URL`, `REDIS_URL`, `MEDIAMTX_PUBLIC_URL`, `MEDIAMTX_WHIP_BASE_URL`) without a startup validator rejecting insecure defaults or `sqlite://` when `APP_ENV == "production"`.
3. **Production Runtime State (`NOT VERIFIED` — CRITICAL):** Live Fly.io secrets, Vercel environment variables, Neon Alembic revision, `operix_app` DB role privileges (`NOSUPERUSER NOBYPASSRLS`), and VPS MediaMTX deployment were **not verified** in this read-only audit.
4. **Streaming & Edge Supervision (`WARNING` — HIGH):** Real RTSP camera -> MediaMTX VPS -> Vercel browser WHEP playback has not been verified end-to-end; Edge Agent has no Windows Service/Task Scheduler supervisor configured in-repo.

---

## 2. Actual Architecture Discovered

- **Backend API (`backend/`):** FastAPI (`app.main:app`) served by Uvicorn (`--workers 1`, `--proxy-headers`) on port `8080` in Docker/Fly.io (`https://operix-backend.fly.dev`). Requires Redis (`redis.asyncio`) for WebSocket ticket auth (`/api/v1/auth/ws-ticket` -> `/ws/v2/events`).
- **Database & Migrations (`backend/migrations/`):** PostgreSQL via `psycopg` + SQLAlchemy 2.x; Alembic chain `0000_core_mvp_baseline.py` -> `0001_smart_camera_edge_ai.py` -> `0002_edge_rls_auth_fn.py` -> `0003_edge_pairing_requests.py` -> `0004_ai_rag_and_reconciliation.py` with `FORCE ROW LEVEL SECURITY` on tenant tables.
- **Frontend (`Frontend/`):** React `18.3.1` + Vite `6.4.6` SPA with `vercel.json` SPA rewrite (`/(.*) -> /index.html`), deployed target `https://operix-graduation-project-2027.vercel.app`.
- **Edge Agent (`EdgeAgent/`):** Python on Windows (`EdgeAgent/start_agent.ps1` -> `python -m EdgeAgent.app.main`), polling `/api/v1/edge/agent/heartbeat`, running single-FFmpeg RTSP->WHIP + rawvideo AI inference (`AI/`), and persisting events in SQLite (`EdgeAgent/.edge_offline_queue.db`).
- **Streaming (`infra/mediamtx/`):** MediaMTX `v1.9.3` (`webrtcAddress: 127.0.0.1:8889`, `webrtcLocalUDPAddress: :8189`, `authMethod: http` webhook to `/api/v1/edge/streams/authorize`).

---

## 3. Infrastructure Configuration Inventory

| Component | Configuration File(s) |
| :--- | :--- |
| Git & CI/CD | `.gitignore`, `.github/workflows/ci-cd.yml` |
| Backend & Fly.io | `backend/fly.toml`, `backend/Dockerfile`, `backend/run.py`, `backend/requirements.txt`, `backend/app/core/config.py`, `backend/app/core/database.py` |
| Alembic & DB | `backend/alembic.ini`, `backend/migrations/env.py`, `backend/migrations/versions/0000..0004`, `scripts/migrate_to_prod_db.ps1` |
| Frontend & Vercel | `Frontend/vercel.json`, `Frontend/vite.config.js`, `Frontend/package.json`, `Frontend/src/services/apiClient.js`, `Frontend/src/services/websocketService.js` |
| Edge Agent | `EdgeAgent/start_agent.ps1`, `EdgeAgent/app/config.py`, `EdgeAgent/app/main.py`, `EdgeAgent/.env` (untracked/ignored) |
| Streaming (MediaMTX) | `infra/mediamtx/mediamtx.yml`, `infra/mediamtx/mediamtx.vps.yml` |

---

## 4. Repository & Git Audit Findings

| ID | Finding | Status | Severity |
| :--- | :--- | :--- | :--- |
| **GIT-01** | Current branch is `main` with **85** uncommitted/untracked entries (Phase 1–4.3C.1 code + reports). | **WARNING** | **HIGH** |
| **GIT-02** | Model weight binaries `Computer Vision/member_2_fall_detection/yolo26n-pose.pt` and `weights/best_v2.pt` are tracked in Git, and `best_repacked.pt` is untracked; `.gitignore` does not ignore `*.pt`. | **FAIL** | **HIGH** |
| **GIT-03** | `.gitignore` ignores `.env`, `test_operix.db`, `backend/test_operix.db`, `EdgeAgent/.agent_credentials.json`, `EdgeAgent/.edge_offline_queue.db*`, `infra/mediamtx/bin/`, and `infra/mediamtx/*.local.yml`. However, `.env.*` (except `.env.example` / `.env.test`) is not ignored. | **WARNING** | **MEDIUM** |
| **GIT-04** | `EdgeAgent/.env` exists locally on disk (ignored by `.gitignore`, not tracked). | **PASS** | **LOW** |

**Release Cleanup Required Before Commit:** Exclude `*.pt` / `*.pth` / `*.onnx` / `*.engine` in `.gitignore` (or move to artifact/release storage), decide which `PHASE_*.md` reports belong in repo vs docs, and stage only reviewed Phase 4.1–4.3C.1 source/test changes.

---

## 5. Backend Infrastructure Findings

| ID | Finding | Status | Severity |
| :--- | :--- | :--- | :--- |
| **BE-01** | `backend/app/core/config.py` has hardcoded default `SECRET_KEY` (`"operix-super-secret-key-change-in-production-32bytes"`) and `DEFAULT_CV_API_KEY` with no validator rejecting them when `APP_ENV == "production"`. | **FAIL** | **CRITICAL** |
| **BE-02** | `backend/app/core/database.py` switches to `sqlite` if `DATABASE_URL` starts with `sqlite`, with no guard blocking `sqlite://` in `APP_ENV == "production"`. Default `DATABASE_URL` also points to `localhost:5432`. | **FAIL** | **HIGH** |
| **BE-03** | `WS_TICKET_KEY` (`min_length=32`) is required with no default, and `main.py` lifespan fails startup loudly if `REDIS_URL` is unreachable. | **PASS** | **LOW** |
| **BE-04** | `health.py` exposes `/health` (DB ping + AI module load check, `503` if DB disconnected) and `/health/live` (`{"status": "alive"}`). | **PASS** | **LOW** |
| **BE-05** | `main.py` graceful shutdown calls `await ws_manager.close_all(timeout=10.0)` before closing Redis pool. | **PASS** | **LOW** |
| **BE-06** | Rate limiting is implemented only in `edge_agents.py` (`_check_edge_event_rate_limit`); public `/auth/login`, `/auth/register`, and `/auth/refresh` rely on account lockout rather than IP rate limiting. | **WARNING** | **MEDIUM** |

---

## 6. Database (PostgreSQL & Neon) Findings

| ID | Finding | Status | Severity |
| :--- | :--- | :--- | :--- |
| **DB-01** | Alembic migration chain `0000 -> 0001 -> 0002 -> 0003 -> 0004` is verified clean and idempotent on isolated PostgreSQL 19.0 with `FORCE ROW LEVEL SECURITY`. | **PASS** | **LOW** |
| **DB-02** | Application DB role MUST be `NOSUPERUSER NOBYPASSRLS` (verified in local PG19 tests as `operix_app`); if production Neon connects as table owner/superuser (`neondb_owner`), PostgreSQL `FORCE ROW LEVEL SECURITY` is still enforced for table owners ONLY when `FORCE ROW LEVEL SECURITY` is set (which `0000_core_mvp_baseline.py` sets), **except** `BYPASSRLS` / `SUPERUSER` roles still bypass RLS. | **NOT VERIFIED** | **CRITICAL** |
| **DB-03** | Current live Neon Alembic revision (`0004` vs older), pgvector extension status, and Neon backup/PITR retention settings could not be verified in read-only audit mode. | **NOT VERIFIED** | **CRITICAL** |
| **DB-04** | `database.py` configures SQLAlchemy pooling (`DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=10`, `pool_pre_ping=True`, `connect_timeout=10`), suitable for Neon SSL connections. | **PASS** | **LOW** |
| **DB-05** | `fly.toml` sets `VECTOR_STORE_TYPE = "numpy_local"` on `/data/storage`, avoiding hard failure if `pgvector` is absent on Neon, though multi-worker scaling would split local vector files. | **WARNING** | **MEDIUM** |

---

## 7. Fly.io Deployment Findings

| ID | Finding | Status | Severity |
| :--- | :--- | :--- | :--- |
| **FLY-01** | `backend/fly.toml` configures `app = "operix-backend"`, `internal_port = 8080`, `force_https = true`, `auto_stop_machines = "off"`, `min_machines_running = 1`, persistent volume `operix_storage -> /data/storage`, and HTTP health check `GET /health`. | **PASS** | **LOW** |
| **FLY-02** | `backend/Dockerfile` uses `python:3.12-slim`, non-root user `operix`, installs `requirements.txt`, `ai-services/requirements.txt`, `llm_rag_assistant/requirements.txt`, `openpyxl`, `reportlab`, and runs `uvicorn app.main:app --host 0.0.0.0 --port 8080 --workers 1 --proxy-headers --forwarded-allow-ips=*`. | **PASS** | **LOW** |
| **FLY-03** | `fly.toml` VM is `512mb` RAM / 1 shared CPU. Combined FastAPI + `numpy_local` + PDF/Excel generation + WebSockets may face OOM pressure under load. | **WARNING** | **MEDIUM** |
| **FLY-04** | `fly.toml` does not set `ALLOWED_ORIGINS`, `MEDIAMTX_PUBLIC_URL`, or `MEDIAMTX_WHIP_BASE_URL` (defaults to `http://127.0.0.1:8889`), and `REDIS_URL` defaults to `redis://localhost:6379/0`. Live Fly.io secrets cannot be inspected in audit mode. | **NOT VERIFIED** | **CRITICAL** |
| **FLY-05** | `.github/workflows/ci-cd.yml` runs `flyctl deploy --remote-only` only when `vars.ENABLE_FLY_DEPLOY == 'true'`, and verifies `https://operix-backend.fly.dev/health`, but does **not** automatically run `alembic upgrade head` on deploy. | **WARNING** | **HIGH** |

---

## 8. Frontend & Vercel Findings

| ID | Finding | Status | Severity |
| :--- | :--- | :--- | :--- |
| **FE-01** | `Frontend/vercel.json` configures SPA fallback rewrite `/(.*) -> /index.html`. | **PASS** | **LOW** |
| **FE-02** | `Frontend/src/services/apiClient.js` disables mock data unless `VITE_USE_MOCK_DATA === 'true'`, preventing accidental mock fallback in production builds. | **PASS** | **LOW** |
| **FE-03** | `apiClient.js` and `websocketService.js` fall back to `http://localhost:8000` / `ws://localhost:8000` if `VITE_API_BASE_URL` / `VITE_WS_URL` are omitted at Vercel build time. Actual Vercel dashboard env vars are unverified. | **NOT VERIFIED** | **HIGH** |
| **FE-04** | `Frontend/src/main.jsx` has no top-level React `ErrorBoundary`, so an unhandled render error crashes the entire SPA UI. | **WARNING** | **MEDIUM** |
| **FE-05** | `Frontend/index.html` no longer depends on external Google Fonts at runtime (fixed in Phase 4.3C.1), and `vite build` succeeds cleanly. | **PASS** | **LOW** |

---

## 9. Edge Agent Findings

| ID | Finding | Status | Severity |
| :--- | :--- | :--- | :--- |
| **EDGE-01** | `EdgeAgent/start_agent.ps1` loads `.env`, sets `PYTHONPATH`, and runs `python -m EdgeAgent.app.main` with graceful `SIGINT`/`SIGTERM` shutdown and SQLite persistent offline queue (`.edge_offline_queue.db`). | **PASS** | **LOW** |
| **EDGE-02** | No Windows Service (`NSSM`/WinSW) or Task Scheduler auto-restart definition exists in-repo; a Windows reboot or unhandled crash will not auto-restart the Edge Agent. | **FAIL** | **HIGH** |
| **EDGE-03** | AI inference requires separate isolated venvs (`operix-cv-ppe` / `operix-cv-fall` or matching CUDA PyTorch + Ultralytics) and local `.pt` weights (`best_repacked.pt`, `yolo26n-pose.pt`); `start_agent.ps1` currently invokes plain `python` without activating an AI-capable venv. | **WARNING** | **HIGH** |
| **EDGE-04** | `EdgeAgentConfig` defaults `verify_tls = True` and persists credentials in `EdgeAgent/.agent_credentials.json` (gitignored). | **PASS** | **LOW** |

---

## 10. Streaming Architecture Findings

**Flow:** `RTSP Camera (LAN :554)` → `FFmpeg (single reader)` → `Edge Agent` → `WHIP (HTTPS :443 -> MediaMTX :8889)` → `MediaMTX (ICE/UDP :8189)` → `WHEP (HTTPS :443)` → `React WebRTCPlayer`.

| ID | Finding | Status | Severity |
| :--- | :--- | :--- | :--- |
| **STR-01** | `infra/mediamtx/mediamtx.vps.yml` enforces HTTPS reverse proxy (`127.0.0.1:8889`), UDP ICE `:8189`, Vercel CORS origin, and JWT webhook auth (`/api/v1/edge/streams/authorize`). | **PASS** | **LOW** |
| **STR-02** | `mediamtx.vps.yml` contains unreplaced placeholders (`<VPS_PUBLIC_IP_OR_MEDIAMTX_HOSTNAME>`, `<OPERIX_BACKEND_DOMAIN>`); live VPS MediaMTX deployment and TLS/UDP `:8189` firewall state are unverified. | **NOT VERIFIED** | **HIGH** |
| **STR-03** | Restrictive factory NATs may block direct UDP `:8189` unless a TURN server (`WEBRTC_TURN_URL`, `WEBRTC_TURN_USERNAME`, `WEBRTC_TURN_CREDENTIAL`) is configured. | **WARNING** | **MEDIUM** |
| **STR-04** | **Synthetic vs. Real Camera Distinction:** Phase 4.3A verified synthetic RTSP->FFmpeg->WHIP->MediaMTX locally; **real physical factory RTSP camera -> VPS MediaMTX -> Vercel browser WHEP** remains **NOT VERIFIED**. | **NOT VERIFIED** | **HIGH** |

---

## 11. Security Findings

| ID | Finding | Status | Severity |
| :--- | :--- | :--- | :--- |
| **SEC-01** | Hardcoded fallback `SECRET_KEY` and `DEFAULT_CV_API_KEY` in `config.py` without `APP_ENV=production` rejection. | **FAIL** | **CRITICAL** |
| **SEC-02** | `Settings.__repr__()` redacts secrets (`<redacted>`), and `EdgeAgent` sanitizes camera credentials. | **PASS** | **LOW** |
| **SEC-03** | `FORCE ROW LEVEL SECURITY` + `set_tenant_context` verified in local PG19 (`NOSUPERUSER NOBYPASSRLS`) across login, refresh, events, incidents, alerts, and WebSockets. | **PASS** | **LOW** |
| **SEC-04** | Dependency vulnerability audit (`pip-audit` / `npm audit`) was not executed in offline sandbox. | **NOT VERIFIED** | **MEDIUM** |

---

## 12. Missing / Required Environment Variables (NAMES ONLY)

### Fly.io Backend (`operix-backend`)
- `DATABASE_URL`
- `REDIS_URL`
- `SECRET_KEY`
- `WS_TICKET_KEY`
- `DEFAULT_CV_API_KEY`
- `ALLOWED_ORIGINS`
- `FRONTEND_APP_URL`
- `MEDIAMTX_PUBLIC_URL`
- `MEDIAMTX_WHIP_BASE_URL`
- `OPERIX_FACTORY_ID` / `DEFAULT_FACTORY_ID`
- `OPENAI_API_KEY` (when `LLM_PROVIDER=openai` / `EMBEDDING_PROVIDER=openai`)
- `RESEND_API_KEY`, `RESEND_FROM_EMAIL` (or `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`)
- `WEBRTC_TURN_URL`, `WEBRTC_TURN_USERNAME`, `WEBRTC_TURN_CREDENTIAL` (optional for symmetric NATs)

### Vercel Frontend (`operix-graduation-project-2027`)
- `VITE_API_BASE_URL`
- `VITE_WS_URL`
- `VITE_USE_MOCK_DATA` (must be `"false"`)

### Windows Edge Agent (`EdgeAgent/.env`)
- `OPERIX_BACKEND_URL`
- `EDGE_AGENT_ID`
- `EDGE_AGENT_KEY` (or paired via `/api/v1/edge/agent/pairing/request`)
- `EDGE_AI_ENABLED`, `EDGE_AI_DEVICE`, `EDGE_AI_PPE_WEIGHTS`, `EDGE_AI_FALL_WEIGHTS`

---

## 13. Recommended Deployment Architecture

1. **Vercel** (`https://operix-graduation-project-2027.vercel.app`) serves the static React/Vite SPA over HTTPS with `VITE_API_BASE_URL=https://operix-backend.fly.dev` and `VITE_WS_URL=wss://operix-backend.fly.dev`.
2. **Fly.io** (`operix-backend`, consider `1gb` RAM) runs FastAPI + Uvicorn with persistent `/data/storage`, connected over TLS to **Neon PostgreSQL** (via a `NOSUPERUSER NOBYPASSRLS` application role) and **Managed Redis** (Upstash/Fly Redis) for WS tickets.
3. **MediaMTX VPS** runs MediaMTX behind Caddy/Nginx TLS (`443 -> 127.0.0.1:8889`) with UDP `:8189` open (and optional TURN), authorizing streams via `https://operix-backend.fly.dev/api/v1/edge/streams/authorize`.
4. **Factory Windows Host** runs `EdgeAgent` under a Windows Service / Task Scheduler supervisor using an AI-enabled Python 3.12 CUDA venv, local `.pt` weights, and `.edge_offline_queue.db`.

---

## 14. Prioritized Remediation Plan (For Future Approved Phase 4.4B+)

1. **[CRITICAL] Add Production Startup Guards in `backend/app/core/config.py`:** Fail fast if `APP_ENV == "production"` and `SECRET_KEY` or `DEFAULT_CV_API_KEY` still use default values, or if `DATABASE_URL` uses `sqlite://` or `localhost`.
2. **[CRITICAL] Verify Live Neon, Fly.io & Vercel State:** Confirm `alembic upgrade head` (`0004`) on Neon, verify `operix_app` `NOBYPASSRLS` role, and verify all required secrets/env vars on Fly.io (`REDIS_URL`, `ALLOWED_ORIGINS`, `MEDIAMTX_*`) and Vercel (`VITE_API_BASE_URL`, `VITE_WS_URL`, `VITE_USE_MOCK_DATA=false`).
3. **[HIGH] Clean Git & Model Weights:** Ignore `*.pt`/`*.pth`/`*.onnx` in `.gitignore`, untrack `yolo26n-pose.pt` and `best_v2.pt` if appropriate, and stage a clean release commit.
4. **[HIGH] Edge Agent Supervision & AI Venv:** Add Windows Service/Task Scheduler startup template and ensure `start_agent.ps1` supports activating the CUDA AI venv when `EDGE_AI_ENABLED=true`.
5. **[HIGH] Real Camera + VPS MediaMTX E2E:** Test a real LAN RTSP camera through EdgeAgent -> VPS MediaMTX -> Vercel browser WHEP playback.
6. **[MEDIUM] Resilience & Monitoring:** Add React `ErrorBoundary` in `Frontend/src/main.jsx`, add IP rate limiting on `/api/v1/auth/*`, evaluate upgrading Fly.io VM to `1gb`, and run `pip-audit` / `npm audit`.

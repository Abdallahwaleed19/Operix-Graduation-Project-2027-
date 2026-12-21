# OPERIX — DEPLOYMENT READINESS REPORT

**Date:** 2026-12-21  
**Target Stack:** FastAPI (`Fly.io`), React SPA (`Vercel`), PostgreSQL (`Supabase`), Redis, `MediaMTX` + Windows `EdgeAgent`

---

## 1. Deployment Configuration Audit

| Layer | Configuration Verified | Readiness | Required Release Action |
| :--- | :--- | :--- | :--- |
| **Backend Container (`backend/fly.toml`, `Dockerfile`)** | `APP_ENV="production"`, internal `PORT="8080"`, health check `GET /health/live` matching FastAPI `health_router`, `DB_POOL_SIZE="5"`, `DB_MAX_OVERFLOW="5"`, `pool_recycle=300`, `prepare_threshold=None`. | **Ready (Config Verified)** | Verify `fly secrets list` holds valid `SECRET_KEY` (>=32), `WS_TICKET_KEY` (>=32, distinct), `DEFAULT_CV_API_KEY` (>=24), `DATABASE_URL` (Supabase non-`BYPASSRLS` role), `REDIS_URL`, `ALLOWED_ORIGINS`, `TRUSTED_PROXY_IPS`, `OPENAI_API_KEY`. |
| **Supabase Database (`Operix_Supabase_Setup.sql`, `migrations/0000`–`0005`)** | `Operix_Supabase_Setup.sql` (`29/29` ORM tables) + Alembic `0000`–`0005` align cleanly after fixing `fk_discovered_matched_camera` to `ON DELETE SET NULL (matched_camera_id)`. | **Ready Pending SQL Patch Check** | If live Supabase was initialized before migration `0005`, execute the 2-line `ALTER TABLE discovered_cameras` DDL in `SUPABASE_SETUP.md`, verify `alembic current`, and verify app DB role is `NOSUPERUSER NOBYPASSRLS`. |
| **Frontend SPA (`Frontend/vercel.json`, `.env.example`)** | SPA rewrites configured, Vite production bundle compiles cleanly (`12.76s`), `VITE_USE_MOCK_DATA=false` verified end-to-end against real API. | **Ready (Build Verified)** | Confirm Vercel env vars: `VITE_API_BASE_URL=https://operix-backend.fly.dev`, `VITE_WS_URL=wss://operix-backend.fly.dev`, `VITE_USE_MOCK_DATA=false`. |
| **Edge Agent & Streaming (`EdgeAgent/`, `infra/mediamtx/`)** | Single-FFmpeg WHIP + AI pipeline passes locally (`test_phase_4_3a_rtsp_whip_whep_ai_and_reconnect`), credentials cached per `backend_url`, 401/offline queue resilience verified. | **Ready for Field Smoke Test** | Install dependencies/venv + FFmpeg (`ffmpeg.exe` on `PATH`), verify MediaMTX VPS URL/TLS/STUN/TURN reachability, and pair with live LAN camera. |
| **CI/CD & Git Workspace** | Changes are currently staged=0 and **uncommitted** on `main` (`bdeb36dc`) per strict no-commit/no-push safety rules. | **Local Clean-Diff Pending Commit** | Review `git status` and commit/push intentionally in a controlled release step (note `deploy-backend` workflow is gated on `vars.ENABLE_FLY_DEPLOY == 'true'`). |

---

## 2. Pre-Deployment Release Sequence

1. **Database Verification (Owner Window):** Take Supabase snapshot -> check `alembic current` -> ensure `operix_app` has `NOSUPERUSER NOBYPASSRLS` -> apply migration `0005` / 2-line `ALTER TABLE discovered_cameras` DDL -> verify `citext` and `vector` extensions.
2. **Backend Release (`backend/`):** Deploy updated backend container -> confirm `/health` returns `200` (DB + Redis + AI modules reachable) and `/health/live` returns `200`.
3. **Frontend Release (`Frontend/`):** Build/deploy Vercel SPA with `VITE_USE_MOCK_DATA=false` -> verify `/login`, WebSocket ticket handshake (`/ws/v2/events`), and CORS `Retry-After` headers.
4. **Factory Edge Cutover (`EdgeAgent/`):** Pair Edge Agent (or confirm valid `.agent_credentials.json`), verify camera RTSP discovery/test connection, and confirm live WebRTC WHEP playback + real PPE/Fall event ingestion.

See [`DEPLOYMENT_GUIDE.md`](DEPLOYMENT_GUIDE.md) Section 5 for the full **Rollback Plan**.

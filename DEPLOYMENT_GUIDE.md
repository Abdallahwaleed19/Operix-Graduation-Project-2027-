# Operix Deployment Guide (Backend, Frontend, Streaming, Edge)

> **Safety Notice:** This guide documents deployment configuration verified in repository files (`backend/fly.toml`, `Frontend/vercel.json`, `.github/workflows/ci-cd.yml`, `.env.example` templates). Live cloud environments (`operix-backend.fly.dev`, Vercel, Supabase) were **not** modified or verified during this audit/remediation session.

---

## 1. Deployment Topology

| Component | Target Host | Config File | Public Reference URL |
| :--- | :--- | :--- | :--- |
| **Backend API (`backend/`)** | Fly.io (`app = "operix-backend"`, region `fra`, 512MB VM, `/data/storage` volume) | `backend/fly.toml`, `backend/Dockerfile` | `https://operix-backend.fly.dev` *(reference only)* |
| **Frontend SPA (`Frontend/`)** | Vercel (static SPA rewrite `/(.*) -> /index.html`) | `Frontend/vercel.json` | `https://operix-graduation-project-2027.vercel.app` *(reference only)* |
| **PostgreSQL Database** | Supabase Managed PostgreSQL (`pgvector` + `citext`) | `DATABASE_URL`, `DataBase/DDL/Operix_Supabase_Setup.sql` | Managed external PostgreSQL *(not modified)* |
| **Redis** | Fly / external managed Redis | `REDIS_URL` | Required for WS tickets & IP rate limiting |
| **MediaMTX + Edge Agent** | Cloud VM (MediaMTX) + Factory Windows Host (`EdgeAgent/`) | `infra/mediamtx/`, `EdgeAgent/start_agent.ps1` | Outbound WHIP publish -> WHEP playback |

---

## 2. Mandatory Production Secret & Security Checklist

When `APP_ENV=production` is set (`backend/fly.toml`), startup validators enforce:
1. **`SECRET_KEY`:** Non-default secret `>= 32` characters (`_validate_production_secrets` in `backend/app/core/config.py`).
2. **`DEFAULT_CV_API_KEY`:** Non-default secret `>= 24` characters.
3. **`WS_TICKET_KEY`:** Separate HMAC secret `>= 32` characters (never identical to `SECRET_KEY`).
4. **`DATABASE_URL`:** PostgreSQL connection using a dedicated non-superuser role **without `BYPASSRLS`** (`operix_app`); `sqlite://` and `localhost`/`127.0.0.1` URLs are rejected unless test bypass `OPERIX_REJECT_PRODUCTION_DB=1` is set (`backend/app/core/database.py`).
5. **`ALLOWED_ORIGINS`:** Must include exact production Frontend URL(s), e.g. `https://operix-graduation-project-2027.vercel.app`; CORS middleware exposes `Retry-After` for client 429 backoff.
6. **`TRUSTED_PROXY_IPS`:** Explicit proxy IP list/CSV so right-to-left `X-Forwarded-For` IP extraction works accurately behind Fly.io / reverse proxies.
7. **Frontend Vite Build Env (`Frontend/.env` / Vercel project vars):**
   - `VITE_USE_MOCK_DATA=false`
   - `VITE_API_BASE_URL=https://operix-backend.fly.dev`
   - `VITE_WS_URL=wss://operix-backend.fly.dev`

---

## 3. Database Migration Command (Manual Release Gate)

Before starting updated backend containers against PostgreSQL:
```bash
cd backend
alembic upgrade head
```
Always inspect `alembic current` and confirm Supabase's applied state in an approved change window before applying migrations to production (see `SUPABASE_SETUP.md`).

---

## 4. CI/CD Pipeline (`.github/workflows/ci-cd.yml`)

- **`backend-test` job:** Python 3.12 + Redis 7 service -> installs `backend/requirements.txt`, `ai-services/requirements.txt`, `llm_rag_assistant/requirements.txt`, `openpyxl`, `reportlab` -> runs `python -m compileall -q app` and `pytest -q`.
- **`frontend-build` job:** Node 20 -> `npm ci` -> `npm run build` (`VITE_USE_MOCK_DATA=false`).
- **`deploy-backend` job:** Gated behind `vars.ENABLE_FLY_DEPLOY == 'true'` on `push` to `main`. Note: Node tests (`Frontend/src/services/__tests__/*.test.js`), EdgeAgent/AI suites, and live PostgreSQL `FORCE RLS` suites are run separately (see `TESTING_GUIDE.md`).

---

## 5. Production Rollback Plan

If a deployment introduces regressions:
1. **Backend (Fly.io):** List previous releases (`fly releases -a operix-backend`) and revert immediately (`fly deploy --image <previous-image>` or `fly releases rollback <version> -a operix-backend`).
2. **Frontend (Vercel):** Promote the previous healthy production deployment in Vercel Dashboard (`Deployments -> Promote to Production`).
3. **Database (Supabase / Alembic):** Avoid destructive `DROP` steps on live data; take a Supabase PITR/manual backup before upgrades, and only run targeted `alembic downgrade <prior_revision>` if additive changes must be reversed cleanly.
4. **Edge Agent:** Keep prior `EdgeAgent/.agent_credentials.json` and pause service (`Ctrl+C`) before pulling previous release tag; `SQLiteOfflineQueue` retains queued `/events` on disk across restarts.

# Operix Backend — Setup & Configuration Guide

## Prerequisites

- **Python:** 3.10+ (CI tests run on 3.12; local validation run on 3.14.10)
- **Database:** PostgreSQL 16+ (tested locally with PostgreSQL 19.0) or SQLite (isolated unit tests only)
- **Cache / Coordinator:** Redis (compatible with `redis==8.2.0`)

---

## Python Dependencies

Primary dependencies are declared in [`backend/requirements.txt`](backend/requirements.txt):

- **API & Server:** `fastapi>=0.115.0,<0.136.0`, `uvicorn[standard]>=0.32.0`, `websockets>=13.0`
- **Configuration & Security:** `pydantic>=2.9.2`, `pydantic-settings>=2.6.0`, `python-dotenv>=1.0.0`, `bcrypt>=4.2.0`
- **Database & Migrations:** `sqlalchemy>=2.0.36`, `alembic>=1.14.0`, `psycopg[binary]>=3.2.3`, `aiosqlite>=0.17.0` (test-only)
- **Reports Export:** `openpyxl>=3.1.5`, `reportlab>=4.2.5`
- **Async Client & Store:** `httpx>=0.28.0`, `redis==8.2.0`
- **AI Submodules:** `backend/ai-services/requirements.txt`, `backend/ai-services/llm_rag_assistant/requirements.txt`

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -r ai-services/requirements.txt
pip install -r ai-services/llm_rag_assistant/requirements.txt
```

> Note: The system Python 3.14 interpreter used in this environment has `fastapi`, `sqlalchemy`, `pydantic`, `psycopg`, `torch` (`+cpu`), `torchvision`, and `numpy`, while optional/heavy dependencies (`openpyxl`, `reportlab`, `cv2`, `pandas`, `ultralytics`) are not installed globally, so Excel/PDF generator binary tests (`test_excel_generator.py`, `test_pdf_generator.py`) require installing `backend/requirements.txt` inside a virtual environment.
>
> For Supabase / PgBouncer transaction poolers, `backend/app/core/database.py` automatically normalizes `postgres://` -> `postgresql+psycopg://`, enforces `sslmode=require`, disables psycopg prepared statements (`prepare_threshold=None`), and sets `pool_recycle=300`.

---

## Environment Variables (`backend/.env.example`)

Copy `backend/.env.example` to `backend/.env` and replace all placeholder secrets before running locally:

| Variable | Description | Production Requirements |
| :--- | :--- | :--- |
| `APP_ENV` | `development`, `test`, or `production` | Set `production` on deployed hosts |
| `SECRET_KEY` | JWT signing secret (`HS256`) | Mandatory `>= 32` non-default chars in production |
| `WS_TICKET_KEY` | Separate HMAC-SHA256 signing key for WS tickets | Required (`>= 32` chars); never reuse `SECRET_KEY` |
| `DEFAULT_CV_API_KEY` | API key header `X-Camera-Key` for `/events/ingest` | Mandatory `>= 24` non-default chars in production |
| `DATABASE_URL` | PostgreSQL DSN (`postgresql+psycopg://...`) | Must use non-superuser role without `BYPASSRLS`; SQLite/localhost rejected when `APP_ENV=production` |
| `REDIS_URL` | Redis DSN (WS tickets + IP auth rate limiting) | Required for multi-worker tickets and shared rate limits |
| `ALLOWED_ORIGINS` | JSON array or CSV of allowed browser origins | Explicit HTTPS origins; CORS exposes `Retry-After` |
| `TRUSTED_PROXY_IPS` | JSON array or CSV of trusted proxy IPs | Right-to-left XFF parsing skips only listed proxies |
| `MEDIAMTX_PUBLIC_URL` / `MEDIAMTX_WHIP_BASE_URL` | Public WHEP URL & Edge WHIP target URL | Match MediaMTX deployment |
| `EVIDENCE_STORAGE_DIR` / `REPORTS_STORAGE_DIR` | File storage paths (relative to `backend/` or absolute) | Synchronized to `ai-services` via `ai_deps.py` |
| `LLM_PROVIDER` / `OPENAI_API_KEY` | RAG LLM backend (`openai`, `ollama`, `mock`) | Production disallows silent fallback to mock LLM |

---

## Database Setup & Migrations

Initialize a clean PostgreSQL database and run Alembic from `backend/`:

```powershell
cd backend
python -m alembic upgrade head
```

Render SQL offline without connecting to a database:

```powershell
cd backend
$env:WS_TICKET_KEY="example-offline-sql-key-min-32-characters"
python -m alembic upgrade head --sql > schema_preview.sql
```

---

## Running the Backend Server

```powershell
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

Key endpoints exposed under `/api/v1`:
- `/api/v1/health` — Backend liveness/DB/Redis check
- `/api/v1/auth/*` — Login, register, refresh token rotation, password reset, invites, `/ws-ticket`
- `/api/v1/devices/*` — Cameras, sensors, readings, and MediaMTX stream info (`stream_url_ref` credentials masked on responses and preserved on unchanged updates)
- `/api/v1/edge/*` — Edge Agent pairing, onboarding, heartbeats, `/edge/agent/events`, and `/edge/streams/authorize`
- `/api/v1/events*`, `/api/v1/rules*`, `/api/v1/incidents*`, `/api/v1/alerts*` — All protected by JWT + RBAC + factory tenant RLS
- `/api/v1/analytics/*`, `/api/v1/reports*`, `/api/v1/evidence*`, `/api/v1/assistant/*` — Scoped via `get_tenant_db` and mapped error adapters
- `/ws/v2/events?ticket=...` — Primary ticket-authenticated factory WebSocket stream (`/ws/events?token=...` rejected when `APP_ENV=production`)

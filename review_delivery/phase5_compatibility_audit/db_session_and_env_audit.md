# Database Session, Guardrails & Environment Audit

## Database Engine & Session Lifecycle (`backend/app/core/database.py`)

- **Single Canonical Engine & SessionFactory:** `engine` and `SessionLocal` are defined once in `database.py`, supporting PostgreSQL (with `pool_size`, `max_overflow`, `pool_pre_ping`, `connect_timeout=2`) and SQLite (`StaticPool`, `check_same_thread=False`).
- **Production DB Safety Guard (`OPERIX_REJECT_PRODUCTION_DB=1`):** Verified `reject_operix_db()` checks both `os.environ["DATABASE_URL"]` and `settings.DATABASE_URL` before `create_engine`.
- **PostgreSQL RLS (`set_tenant_context`):** Sets `app.factory_id` in PostgreSQL; safely no-ops on SQLite (therefore RLS enforcement is **NOT verified** on SQLite).
- **AI DB Loader Gap (`llm_rag_assistant/ingestion/database_loader.py`):** Passes `connect_args={"connect_timeout": ...}` unconditionally, causing `TypeError` when `DATABASE_URL` uses `sqlite://`.

## Environment & Runtime Dependencies

- **`backend/.env.example`:** Contains required keys (`WS_TICKET_KEY`, `REDIS_URL`, `ALLOWED_ORIGINS`, `EVIDENCE_STORAGE_DIR`, `REPORTS_STORAGE_DIR`, `ALLOW_TEST_AUTH_FALLBACK`). Updated `ALLOWED_ORIGINS` to include `http://localhost:3000,http://127.0.0.1:3000`.
- **Local Services Observed During Audit:**
  - PostgreSQL port `5432` was listening (`connect_ex == 0`); per safety rules, `operix_db` was **never** accessed.
  - Redis port `6379` was **not** listening (`connect_ex == 10035`). Because `backend/app/main.py` lifespan pings Redis at startup and raises `RuntimeError` on failure, a live `uvicorn` instance cannot boot without Redis running.
- **Python Environment Note:** System `Python314` lacked `bcrypt` (from `backend/requirements.txt`); `bcrypt` was installed into a scratch `pydeps/` folder via `PYTHONPATH` for test execution without modifying system Python.

# Test Execution Results

All results below were executed after the final code edits.

## 1. Backend Phase 5 & Full Test Suite (SQLite Test Harness, excluding `test_live_postgres.py`)
- **Command:** `pytest backend/tests/ --ignore=backend/tests/test_live_postgres.py -q --tb=short` (with scratch `pydeps` for `bcrypt`)
- **Result:** **235 passed, 10 warnings in 28.17s**
- **Phase 5 Targeted Subset** (`test_config.py`, `test_auth_endpoints.py`, `test_devices_api.py`, `test_incidents_api.py`, `test_admin_s4_api.py`, `test_cors_and_ws_origin.py`): **34 passed in 18.60s**
- **Limitation:** Executed on SQLite (`StaticPool`); PostgreSQL-specific RLS (`app.factory_id`), `CITEXT`, `JSONB`, and `SELECT ... FOR UPDATE` row locking were not exercised against live PostgreSQL.

## 2. Live `uvicorn` HTTP Auth & CORS Verification (`verify_live_auth.py`)
- **Setup:** `uvicorn` on `127.0.0.1:18011`, isolated SQLite DB (`live_auth_test.db`), no-op lifespan (bypassing Redis startup ping).
- **Results:**
  - `OPTIONS /api/v1/auth/login` (`Origin: http://localhost:3000`) → `200`, `Access-Control-Allow-Origin: http://localhost:3000`
  - `POST /api/v1/auth/login` → `200`, `Access-Control-Allow-Origin: http://localhost:3000`
  - `GET /api/v1/auth/me` → `200` (`factory_admin`)
  - `POST /api/v1/auth/refresh` → `200`
  - `POST /api/v1/auth/logout` → `200` (`{'revoked': True}`)
  - `POST /api/v1/auth/register` → `404` (confirmed not implemented)

## 3. AI Services Integration & Module Tests
- **`backend/ai-services/integration/test_phase1_integration.py`** (with `DATABASE_URL=sqlite:///:memory:` and `WS_TICKET_KEY` set):
  - **8 passed, 1 failed** (`test_workforce_analytics_with_injected_session`: `sqlite3.OperationalError: no such table: factory_memberships`).
  - *Note:* Without `WS_TICKET_KEY`, collection fails with `ValidationError` on `Settings`.
- **AI Subsystems** (`incident_evidence`, `llm_rag_assistant`, `reports_generation`, `workforce_analytics` with `DATABASE_URL=sqlite:///:memory:`):
  - **202 passed, 51 skipped, 6 failed** (all 6 failures in `llm_rag_assistant` due to `connect_timeout` on SQLite engine in `database_loader.py`).

## 4. Frontend Tests & Build
- **`node Frontend/src/services/__tests__/authService.test.js`:** **30 passed, 0 failed** (mock auth mode).
- **`npm --prefix Frontend run build`:** **Failed** (`'vite' is not recognized`; `Frontend/node_modules` not installed in workspace).

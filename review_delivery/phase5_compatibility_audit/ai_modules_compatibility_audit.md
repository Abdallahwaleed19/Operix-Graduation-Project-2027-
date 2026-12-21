# AI Modules Compatibility Audit

## Scope
Audited the integration layer (`backend/app/api/ai_deps.py`, `backend/ai-services/integration/phase1_adapter.py`) and the 4 AI service subsystems (`workforce_analytics`, `llm_rag_assistant`, `reports_generation`, `incident_evidence`) plus their FastAPI routers (`analytics.py`, `assistant.py`, `reports.py`, `evidence.py`).

## Findings

1. **FastAPI Dependency & Session Ownership (`ai_deps.py` & `phase1_adapter.py`):**
   - Endpoints inject `(db, factory_id)` via `get_tenant_db` and `get_current_user_context` (Phase 5 JWT auth).
   - `phase1_adapter.py` passes external `session` into `WorkforceAnalyticsService` and `ReportService`, and `evidence_svc.upload(conn=db, ...)` without creating a duplicate engine in request handlers.
   - `get_background_session(factory_id)` provides isolated sessions for background tasks.
2. **Phase 5 S-5 Compatibility Gaps Found in AI Tests:**
   - `backend/ai-services/integration/test_phase1_integration.py` failed collection when run standalone without `WS_TICKET_KEY` in environment (`Settings` now requires `WS_TICKET_KEY` since S-5). With `WS_TICKET_KEY` set: **8 passed, 1 failed** (`test_workforce_analytics_with_injected_session` failed with `sqlite3.OperationalError: no such table: factory_memberships` because the test uses an uninitialized `:memory:` SQLite DB).
   - `backend/ai-services/llm_rag_assistant/ingestion/database_loader.py` passes `connect_args={"connect_timeout": ...}` unconditionally when constructing its own engine, causing **6 failures** in `llm_rag_assistant/tests/` when `DATABASE_URL` is `sqlite:///:memory:` (`TypeError: Connection() got an unexpected keyword argument 'connect_timeout'`).
3. **AI Module Pytest Summary (with `DATABASE_URL=sqlite:///:memory:` and `WS_TICKET_KEY` set):**
   - `incident_evidence`, `llm_rag_assistant`, `reports_generation`, `workforce_analytics`: **202 passed, 51 skipped, 6 failed** (all 6 failures in `llm_rag_assistant` due to SQLite `connect_timeout` / DB extraction fallback).

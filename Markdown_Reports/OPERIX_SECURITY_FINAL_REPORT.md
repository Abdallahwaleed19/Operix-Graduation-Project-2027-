# Operix — Security Final Report

**Date:** 2026-12-21  
**Audit Scope:** Static inspection + regression testing across `backend/`, `EdgeAgent/`, `AI/`, and `Frontend/` (no production systems or secrets queried).

---

## 1. Security Status Matrix

| Control / Vulnerability Area | Classification | Evidence & Test Coverage |
| :--- | :--- | :--- |
| Production secret strength validation (`SECRET_KEY`, `DEFAULT_CV_API_KEY`, `WS_TICKET_KEY`) | **Implemented & Tested (Passed)** | Enforced in `backend/app/core/config.py`; verified across `backend/tests/test_cors_and_ws_origin.py` and `test_stage2_security_remediation.py`. |
| JWT `HS256` algorithm, `exp`, and stream/refresh token separation | **Implemented & Tested (Passed)** | `backend/app/core/security.py` verified in `backend/tests` (`292 passed`). |
| WebSocket single-use ticket authentication (`/ws/v2/events`) & legacy deprecation in prod | **Implemented & Tested (Passed)** | Verified in `test_cors_and_ws_origin.py`, `test_ws_ticket_endpoint.py`, and Playwright Chrome E2E `TC-B01`/`TC-B06`. |
| IP Rate Limiting & right-to-left XFF trusted proxy extraction (`Retry-After` CORS exposure) | **Implemented & Tested (Passed)** | `backend/app/core/rate_limit.py`, `main.py`, `auth.py`; verified by `test_stage2_security_remediation.py` (`7 passed`). |
| Production PostgreSQL DSN guard (reject `sqlite://` / localhost in `APP_ENV=production`) | **Implemented & Tested (Passed)** | `backend/app/core/database.py`; verified by `test_stage2_security_remediation.py`. |
| Auth & RBAC on `/api/v1/rules`, `GET /api/v1/events*`, `/reports/generate`, `/evidence/upload` | **Implemented & Tested (Passed)** | `rules.py`, `events.py`, `reports.py`, `evidence.py`, `analytics.py`; verified in `backend/tests` and `test_stage2_security_remediation.py`. |
| PostgreSQL `FORCE ROW LEVEL SECURITY` (`FORCE RLS`) tenant isolation under `NOSUPERUSER NOBYPASSRLS` | **Implemented & Tested (Passed)** | Verified on PostgreSQL 19.0 (`run_pg_tests.py`: **9/9 passed**) covering Factory A/B isolation, transaction boundaries, `get_tenant_db`, `/register`, and rollback integrity. |
| Masked RTSP credential preservation on `CameraUpdate` | **Implemented & Tested (Passed)** | `backend/app/services/device_service.py`, `EditCameraPage.jsx`; tested in `stage5bUiFixes.test.js`. |
| AI Assistant RBAC (`investigate_incident`), factory-scoped idempotency & no mock LLM in prod | **Implemented & Tested (Passed)** | `ai_action_service.py`, `llm_provider.py`; verified in `backend/tests/test_stage5_rag_reports_evidence.py`. |
| Evidence MIME (`WEBP`) & missing hash fail-closed integrity (`integrity_ok=False`) | **Implemented & Tested (Passed)** | `evidence_upload_service.py`, `evidence_integrity_service.py`; verified in `backend/ai-services/incident_evidence/tests` (`pytest` pass). |
| Legacy `POST /api/v1/events/ingest` shared `DEFAULT_CV_API_KEY` | **Not Removed (Intentional Compatibility)** | Legacy endpoints remain functional for key-based integration; per-agent `X-Agent-Id`/`X-Agent-Key` on `/api/v1/edge/agent/events` is preferred. |
| Process-local `EdgeAgent` rate limiter & `stream_status_tracker` | **Known Limitation (Single-Worker Scope)** | Currently stored in Python process memory rather than Redis; scales per Uvicorn worker until Redis-backed. |
| Live Neon DB roles (`NOBYPASSRLS`) & Fly.io/Vercel runtime secrets | **Not Tested / Requires Manual Approval** | Excluded by workspace safety constraints. |

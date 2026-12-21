# Operix Security Architecture & Remediation Report

**Audit & Remediation Date:** 2026-12-21  
**Classification:** Internal Technical Security Report (zero secrets exposed)

---

## 1. Executive Summary

Security hardening across **Phases 4.5A, 4.5B, and Stage 2–6** resolved critical secrets management, JWT verification, WebSocket credential handling, IP rate-limiting, multi-tenant PostgreSQL `FORCE ROW LEVEL SECURITY` (`FORCE RLS`), RBAC authorization, and RTSP credential protection issues.

---

## 2. Remediated Security Controls

| ID / Area | Target File(s) | Fix Implemented & Verified |
| :--- | :--- | :--- |
| **SEC-01 Production Secret Validation** | `backend/app/core/config.py` | When `APP_ENV=production`, `Settings._validate_production_secrets` rejects default/weak/empty `SECRET_KEY` (`<32` chars or default), `DEFAULT_CV_API_KEY` (`<24` chars or default), and enforces explicit `WS_TICKET_KEY` (`>=32` chars). |
| **SEC-02 Strict JWT & Token-Type Separation** | `backend/app/core/security.py` | Enforces `HS256`, requires valid `exp`, and strictly rejects WebRTC stream tokens (`token_type="stream"`) and refresh tokens on API endpoints (`decode_access_token()`). |
| **SEC-03 WebSocket Ticket Auth** | `backend/app/api/v1/endpoints/auth.py`, `websockets.py`, `Frontend/src/services/websocketService.js` | Single-use HMAC+Redis WS tickets via `POST /api/v1/auth/ws-ticket` -> `/ws/v2/events?ticket=...`; legacy `/ws/events?token=...` disabled when `APP_ENV=production` / `import.meta.env.PROD`. Frontend guards StrictMode races (`_connectSeq`, `_manuallyDisconnected`). |
| **SEC-04 Authentication IP Rate Limiting & Trusted Proxy Parsing** | `backend/app/core/rate_limit.py`, `backend/app/main.py`, `auth.py` | Redis-backed sliding/fixed window rate limits applied to `/login`, `/register`, `/refresh`, `/ws-ticket`, `/forgot-password`, `/validate-reset-token`, `/reset-password`, and `/accept-invite`. Right-to-left `X-Forwarded-For` parsing skips only `TRUSTED_PROXY_IPS`. `CORSMiddleware` explicitly sets `expose_headers=["Retry-After"]`. |
| **Production Database Guard** | `backend/app/core/database.py` | `normalize_database_url()` + `validate_production_database_url()` reject empty, `sqlite://`, and local `localhost`/`127.0.0.1` DSNs whenever `APP_ENV=production` (before any `OPERIX_REJECT_PRODUCTION_DB=1` test override), and auto-configure SSL + PgBouncer `prepare_threshold=None` for PostgreSQL/Supabase. |
| **Missing Auth / RBAC on Rules & Events** | `backend/app/api/v1/endpoints/rules.py`, `events.py` | All routes in `rules.py` and `GET /events*` in `events.py` now require `get_current_user_context` + tenant-scoped DB; mutations in `rules.py` enforce writer RBAC; silent `(OperationalError, InterfaceError)` masking removed. |
| **FORCE RLS Tenant Context Ownership** | `backend/app/api/deps.py`, `ai_deps.py`, `auth.py`, `event_service.py` | `get_tenant_db` derives `factory_id` and `user_id` directly from `get_current_user_context` so omitting `X-Factory-Id` never resets tenant scope back to `DEFAULT_FACTORY_ID`. `/register` sets RLS context prior to `Factory` lookup. `hash_password()` >72-byte `ValueError` returns clean HTTP `422`. |
| **RBAC on Privilege Escalation, Reports, Evidence & AI Actions** | `admin_service.py`, `users.py`, `reports.py`, `evidence.py`, `analytics.py`, `ai_action_service.py` | Blocks lower-rank roles (`factory_manager`) from modifying/deleting higher-rank users (`factory_admin`). Restricts `POST /reports/generate` and `POST /evidence/upload` to `safety_supervisor`+. Scopes `AIActionService._idempotency_cache` by `factory_id` and adds `investigate_incident` to privileged actions. |
| **AI Service Exception & Mock Guards** | `ai_deps.py`, `llm_provider.py`, `evidence_upload_service.py`, `evidence_integrity_service.py` | `adapt_ai_exception_to_operix_error` prevents raw tracebacks/500s; `APP_ENV=production` disallows silent OpenAI -> `MockLLMProvider` fallback; WebP upload checks magic bytes `b"WEBP"`; `stored_sha256=None` returns `integrity_ok=False`. |
| **RTSP Masked Credential Protection** | `backend/app/services/device_service.py`, `Frontend/src/pages/settings/EditCameraPage.jsx` | Unchanged masked URLs (`rtsp://***:***@...`) preserve existing database credentials; partial modifications still containing `***:***@` are rejected with HTTP `422` (`MASKED_STREAM_CREDENTIALS`). |
| **Edge Agent TLS & Secret Handling** | `EdgeAgent/app/config.py`, `backend_client.py`, `.gitignore` | `EDGE_VERIFY_TLS` wired cleanly into `BackendClient`; `.gitignore` excludes `.env`, `.env.local`, `.env.*.local`, `*.pt`, `.agent_credentials.json`, `.edge_offline_queue.db*`, and storage outputs. |

---

## 3. Remaining Residual Security Items (Explicitly Disclosed)

1. **`POST /api/v1/events/ingest` & `/batch` Shared Legacy Key:** Legacy endpoints still accept `DEFAULT_CV_API_KEY`; production Edge Agents should authenticate exclusively via per-agent `X-Agent-Id` / `X-Agent-Key` on `POST /api/v1/edge/agent/events` (which enforces agent + factory + camera ownership).
2. **Process-Local Edge Rate Limit / Stream Status Cache:** `EdgeAgent` ingestion rate limiter (`120/60s`) and `stream_status_tracker` are currently process-local memory in single-worker setups rather than Redis-shared across multiple Uvicorn workers.
3. **Production Infrastructure Non-Verification:** Fly.io secrets, Supabase database role privileges (`NOBYPASSRLS` check), and Vercel env vars were **not** queried or modified in this workspace session.

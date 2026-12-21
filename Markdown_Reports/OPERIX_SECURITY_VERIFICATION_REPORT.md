# OPERIX — SECURITY VERIFICATION REPORT

**Verification Date:** 2026-12-21  
**Branch / HEAD:** `main` @ `bdeb36dc2f8004b76ea92f149708d1908ddae8ed`

---

## 1. Verified Security Controls (Tested Locally)

| Security Control | Implementation Module(s) | Verification Evidence |
| :--- | :--- | :--- |
| **SEC-01: Production Secrets Enforcement** | `backend/app/core/config.py` | Unit tests confirm `APP_ENV=production` rejects empty/default `SECRET_KEY` (`<32` chars), `DEFAULT_CV_API_KEY` (`<24` chars), and missing `WS_TICKET_KEY` without logging secret values. |
| **SEC-02: Strict JWT & Token-Type Separation** | `backend/app/core/security.py`, `stream_service.py` | Tests confirm `HS256` algorithm pinning, mandatory `exp` validation, and rejection of `"stream"` and `"refresh"` JWTs on regular user API routes (`decode_access_token()`). |
| **SEC-03: Single-Use WebSocket Ticket Auth** | `auth.py`, `websocket.py`, `Frontend/src/services/websocketService.js` | Browser E2E (`TC-B01`..`TC-B06`) and backend tests confirm `/api/v1/auth/ws-ticket` issues single-use 30s Redis-backed tickets (`getdel`) for `/ws/v2/events?ticket=...`; legacy `?token=` query auth is disabled when `APP_ENV=production` / `import.meta.env.PROD`. |
| **SEC-04: Distributed Auth IP Rate Limiting & Trusted Proxies** | `backend/app/core/rate_limit.py`, `main.py`, `auth.py` | Covered by `test_stage2_security_remediation.py` (`7/7` passed) & auth tests: right-to-left `X-Forwarded-For` skips only `TRUSTED_PROXY_IPS`, enforces Redis counters across auth/reset/invite/ws-ticket routes, and CORS exposes `Retry-After`. |
| **Production Database URL Guard & Supabase TLS/Pooler** | `backend/app/core/database.py` | `verify_merged_database.py` + `test_stage2_security_remediation.py` confirm empty, `sqlite://`, `operix_db`, and `localhost`/`127.0.0.1` URLs fail startup when `APP_ENV=production` regardless of `OPERIX_REJECT_PRODUCTION_DB=1`. PostgreSQL URLs auto-enable `sslmode=require` (non-local) and `prepare_threshold=None`. |
| **PostgreSQL `FORCE ROW LEVEL SECURITY` Isolation** | `backend/migrations/0000`–`0005`, `deps.py`, `event_service.py` | Verified live on PostgreSQL `19.0` under restricted `operix_app` role (`rolsuper=False`, `rolbypassrls=False`): **10/10** PG FORCE RLS & E2E tests pass (`run_pg_tests.py`); `COMMIT`/`ROLLBACK` clears `is_local=true` settings cleanly; cross-factory event/alert reads return `0` rows / `404`. |
| **RBAC Privilege Escalation & AI Access Guards** | `admin_service.py`, `rules.py`, `events.py`, `reports.py`, `evidence.py`, `ai_action_service.py` | Tested against Viewer/Supervisor/Manager/Admin accounts: blocks lower-rank user role mutation/deletion, gates `/rules`, `/events`, `/reports/generate`, `/evidence/upload`, `ai.sensitive_data.read`, and `"investigate_incident"` actions; masks credentials on `/devices/cameras*` responses and rejects tampered `***:***` updates with `422`. |
| **Password Hashing Edge Cases** | `backend/app/core/security.py`, `auth.py` | Verified `test_register_overlong_password_returns_422`: passwords `> 72` bytes fail cleanly with HTTP `422` (`bcrypt` limit handled). |

---

## 2. Residual & Cloud-Only Items (Unverified Externally)

1. **Supabase DB Role Privileges & `fk_discovered_matched_camera` State:** Not connected to live Supabase per safety rules; verify the runtime role in Supabase has `NOSUPERUSER NOBYPASSRLS` and apply the non-destructive `ALTER TABLE discovered_cameras` adjustment documented in `SUPABASE_SETUP.md` if provisioned pre-`0005`.
2. **Legacy `/api/v1/events/ingest` & `/batch` Endpoints:** Still accept shared `DEFAULT_CV_API_KEY`; Edge Agents are configured to use per-agent authenticated `POST /api/v1/edge/agent/events` instead.
3. **Single-Worker Process-Local Limiters:** `EdgeAgent` ingestion rate limit (`120/60s`) and `stream_status_tracker` currently live in process memory (`--workers 1` in single-VM `fly.toml`); move to Redis if scaling to multiple Fly workers.
4. **Live Secret Stores:** Fly.io secrets, Vercel env vars, TLS certificates, and SMTP/OpenAI keys were not queried or rotated in this session.

# Operix — Phase 4.5B: API Security & Authentication Hardening Report (`SEC-03` & `SEC-04`)

**Date:** 2026-12-21  
**Scope:** Phase 4.5B ONLY — Remediate `SEC-03` (legacy WebSocket URL query-token exposure) and `SEC-04` (public authentication IP rate limiting).  
**Strict Rules Compliance:** No production deployments, no Neon/Fly.io/Vercel mutations, no credential rotations, no exposed secrets, and no Git commits/pushes.

---

## 1. Root Causes

1. **`SEC-03` (WebSocket Token in URL):**
   - `backend/app/api/v1/endpoints/websockets.py` kept the legacy `/ws/events?token=<jwt>` endpoint active even when `APP_ENV == "production"`.
   - `Frontend/src/services/websocketService.js` fell back to `/ws/events?token=<jwt>` whenever `/api/v1/auth/ws-ticket` failed, even in production builds (`import.meta.env.PROD`), risking long-lived JWT exposure in HTTP proxy/access logs.
2. **`SEC-04` (Unauthenticated Auth IP Rate Limiting):**
   - `POST /api/v1/auth/login`, `POST /api/v1/auth/register`, and `POST /api/v1/auth/refresh` had no IP-based rate limiting, exposing them to distributed credential stuffing, registration spam, and `bcrypt` CPU exhaustion.
   - `backend/app/core/errors.py` (`http_exception_handler`) did not forward `exc.headers`, which would drop `Retry-After` on `HTTP 429` responses.

---

## 2. Files Changed

- [backend/app/api/v1/endpoints/websockets.py](file:///d:/VS_Works/project_MNU/Operix-Graduation-Project-2027-/backend/app/api/v1/endpoints/websockets.py) — Rejected `/ws/events` query-token connections (`code=4401`) when `APP_ENV == "production"`; logged deprecation warning in non-production without logging token values.
- [Frontend/src/services/websocketService.js](file:///d:/VS_Works/project_MNU/Operix-Graduation-Project-2027-/Frontend/src/services/websocketService.js) — Disabled legacy `/ws/events?token=` fallback when `import.meta.env.PROD` is truthy.
- [backend/app/core/rate_limit.py](file:///d:/VS_Works/project_MNU/Operix-Graduation-Project-2027-/backend/app/core/rate_limit.py) (created) — Implemented `extract_client_ip()` (trusted-proxy-gated `Fly-Client-IP` / `X-Forwarded-For`), Redis-backed `INCR`/`EXPIRE`/`TTL` distributed counters, thread-safe in-memory fallback when Redis is absent, and `auth_rate_limiter()` FastAPI dependency returning `HTTP 429` with `Retry-After`.
- [backend/app/core/config.py](file:///d:/VS_Works/project_MNU/Operix-Graduation-Project-2027-/backend/app/core/config.py) — Added `TRUSTED_PROXY_IPS` and configurable `AUTH_*_RATE_LIMIT` / `AUTH_*_RATE_WINDOW_S` settings.
- [backend/app/api/v1/endpoints/auth.py](file:///d:/VS_Works/project_MNU/Operix-Graduation-Project-2027-/backend/app/api/v1/endpoints/auth.py) — Attached `Depends(auth_rate_limiter(...))` to `POST /login`, `POST /register`, and `POST /refresh`.
- [backend/app/core/errors.py](file:///d:/VS_Works/project_MNU/Operix-Graduation-Project-2027-/backend/app/core/errors.py) — Forwarded `headers=getattr(exc, "headers", None)` in `http_exception_handler` so `Retry-After` is preserved on `429`.
- [backend/tests/test_api_security_4_5b.py](file:///d:/VS_Works/project_MNU/Operix-Graduation-Project-2027-/backend/tests/test_api_security_4_5b.py) (created) — Added WebSocket security, proxy spoofing, distributed rate-limit, and lockout compatibility tests.

---

## 3. Rate-Limit Policy & Defaults

All limits are configurable via environment variables and use short, auto-expiring windows so shared factory NATs are not permanently locked out:

| Endpoint | Limit Env Var (Default) | Window Env Var (Default) | Rationale |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/auth/login` | `AUTH_LOGIN_RATE_LIMIT` (`20`) | `AUTH_LOGIN_RATE_WINDOW_S` (`60`s) | Allows legitimate factory shift logins behind a shared NAT while capping brute-force throughput; complements existing 5-attempt per-account lockout (`ACCOUNT_LOCKED`). |
| `POST /api/v1/auth/register` | `AUTH_REGISTER_RATE_LIMIT` (`10`) | `AUTH_REGISTER_RATE_WINDOW_S` (`300`s) | Prevents registration spam and `bcrypt` CPU abuse over a 5-minute window. |
| `POST /api/v1/auth/refresh` | `AUTH_REFRESH_RATE_LIMIT` (`60`) | `AUTH_REFRESH_RATE_WINDOW_S` (`60`s) | Supports multiple browser tabs/operators behind one factory NAT refreshing tokens. |

- **Trusted Proxy IP Extraction:** `TRUSTED_PROXY_IPS` defaults to `["127.0.0.1", "::1"]`. `Fly-Client-IP` / `X-Forwarded-For` are ignored unless the immediate socket peer is in `TRUSTED_PROXY_IPS`.
- **Response Contract:** Exceeded limits return `HTTP 429` with `Retry-After: <seconds>` and a generic message (`"Too many authentication requests. Please try again later."`) that never leaks account existence.

---

## 4. WebSocket Token Changes & Compatibility Impact

- **`/ws/v2/events?ticket=...`:** Primary mechanism using short-lived, single-use Redis-backed tickets (`WS_TICKET_KEY`). Unchanged and verified.
- **`/ws/events?token=...`:**
  - **Production (`APP_ENV=production`):** Rejected at handshake with close code `4401` (`"Legacy query-token WebSocket authentication is disabled in production. Use /ws/v2/events."`).
  - **Development / Test:** Preserved with a deprecation warning for backward compatibility with existing local dev/test suites.
- **Frontend (`websocketService.js`):** Production builds (`import.meta.env.PROD`) no longer fall back to `/ws/events?token=`. Edge Agent does not consume `/ws/events`.

---

## 5. Verification Results (Executed After Final Edit)

- **Backend Auth, WebSocket, WebRTC & Core Regression Suite:**
  - Command: `$env:OPERIX_REJECT_PRODUCTION_DB="1"; python -m pytest backend/tests/test_api_security_4_5b.py backend/tests/test_security_remediation.py backend/tests/test_auth_endpoints.py backend/tests/test_ws_ticket_auth.py backend/tests/test_ws_ticket_endpoint.py backend/tests/test_webrtc_streaming.py backend/tests/test_websockets.py backend/tests/test_edge_agent_events.py backend/tests/test_event_incident_integration.py backend/tests/test_events.py -v`
  - **Result:** **`89 passed, 6 warnings in 33.17s`**
- **PostgreSQL 19.0 `FORCE ROW LEVEL SECURITY` Suite (`test_alerts_api_force_rls.py`, `test_postgresql_force_rls.py`, `test_phase_4_2_e2e.py`):**
  - **Result:** **`9 passed, 2 warnings in 17.74s`** (verified against ephemeral PG 19.0 with `operix_app` `NOSUPERUSER NOBYPASSRLS`)
- **Frontend Unit Tests & Production Build:**
  - `node --test tests/phase_4_1c.test.mjs`: **`4 passed, 0 failed`**
  - `npm run build` (`vite build`): **Passed** (`1673 modules transformed` in `10.59s`)

---

## 6. Remaining Risks

1. **Fly.io Proxy Configuration:** In Fly.io production, `TRUSTED_PROXY_IPS` must be configured to Fly's edge/internal proxy range (or `"*"` when strictly behind Fly's edge proxy) so `Fly-Client-IP` is honored instead of rate-limiting all users under the proxy IP.
2. **`SEC-05` (Git Hygiene) & Python `pip-audit`:** Tracked `.pt` weights and `.gitignore` cleanup remain deferred outside Phase 4.5B.

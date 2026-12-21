# Operix — Phase 4.5A: Critical Security Remediation Report (`SEC-01` & `SEC-02`)

**Date:** 2026-12-16  
**Scope:** Phase 4.5A ONLY — Remediate `SEC-01` (production secret validation) and `SEC-02` (strict JWT validation and token separation).  
**Strict Rules Compliance:** No production deployments, no Neon/Fly.io/Vercel mutations, no credential rotations, no exposed secret values, and no Git commits/pushes.

---

## 1. Root Causes

1. **SEC-01 (Production Secret Validation):** `Settings` in `backend/app/core/config.py` defined hardcoded default values for `SECRET_KEY` and `DEFAULT_CV_API_KEY` with no startup validator rejecting those defaults, empty values, or weak lengths when `APP_ENV == "production"`.
2. **SEC-02 (Strict JWT Validation & Token Separation):**
   - `_decode_and_verify()` in `backend/app/core/security.py` did not inspect or enforce the JWT header `alg` against an explicit allowed-algorithm list (`("HS256",)`).
   - `decode_access_token()` checked `if exp and ...`, allowing tokens missing `exp` (or `exp: null`) to never expire.
   - `create_stream_token()` delegated to `create_access_token()` and `verify_stream_token()` delegated to `decode_access_token()`, without enforcing `type` separation or required `sub` claims on human API access tokens.

---

## 2. Files Changed

- [backend/app/core/config.py](file:///d:/VS_Works/project_MNU/Operix-Graduation-Project-2027-/backend/app/core/config.py) — Added `_INSECURE_DEFAULT_SECRET_KEY`, `_INSECURE_DEFAULT_CV_API_KEY`, and `_validate_production_secrets()` `@model_validator(mode="after")`.
- [backend/app/core/security.py](file:///d:/VS_Works/project_MNU/Operix-Graduation-Project-2027-/backend/app/core/security.py) — Added `_ALLOWED_JWT_ALGS = ("HS256",)` header enforcement in `_decode_and_verify()`, `_decode_jwt_with_exp()` requiring numeric `exp`, `type="access"` default in `create_access_token()`, direct `_build_token` signing in `create_stream_token()`, strict claim/type checks in `verify_stream_token()`, and strict `type`/`purpose`/`sub` validation in `decode_access_token()`.
- [backend/tests/test_security_remediation.py](file:///d:/VS_Works/project_MNU/Operix-Graduation-Project-2027-/backend/tests/test_security_remediation.py) — Added 9 unit tests covering all `SEC-01` and `SEC-02` requirements.

---

## 3. Configuration Changes (`SEC-01`)

When `APP_ENV.strip().lower() == "production"`:
- `SECRET_KEY` is rejected if empty/whitespace, equal to the hardcoded development default, or `< 32` characters.
- `DEFAULT_CV_API_KEY` is rejected if empty/whitespace, equal to the hardcoded development default, or `< 24` characters.
- Error messages never include secret values.
- Non-production environments (`development`, `test`) continue to work without breaking existing dev/test workflows.

---

## 4. JWT Validation Changes (`SEC-02`)

1. **Algorithm Allowlist:** `_decode_and_verify()` parses the JWT header and enforces `header.get("alg") in ("HS256",)` before signature comparison, rejecting `none`, `RS256`, `HS512`, or missing `alg`.
2. **Mandatory Numeric `exp`:** `_decode_jwt_with_exp()` requires `exp` to be `int`/`float` (excluding `bool`/`None`/missing) and rejects expired tokens (`TOKEN_EXPIRED`).
3. **Token Separation & Required Claims:**
   - `create_access_token()` sets `type="access"` by default.
   - `decode_access_token()` requires non-empty `sub`, rejects `purpose != None` (e.g., `ws_ticket`), and rejects `type` not in `(None, "access")` (e.g., `webrtc_stream`, `refresh`).
   - `create_stream_token()` and `verify_stream_token()` use `_build_token()` and `_decode_jwt_with_exp()` directly, requiring `type == "webrtc_stream"` and `("factory_id", "camera_id", "path", "action")` — rejecting human API access tokens.

---

## 5. Token Compatibility Impact

- **Human API Access Tokens:** Backward-compatible with existing valid HS256 access tokens that have `sub` and numeric `exp` (whether `type` is `"access"` or omitted), while rejecting `webrtc_stream` / `ws_ticket` / `refresh` tokens and tokens missing `exp`.
- **WebRTC Stream Tokens:** Unchanged claim contract (`type: "webrtc_stream"`, `factory_id`, `camera_id`, `path`, `action`), now isolated from `decode_access_token()`.
- **WebSocket Tickets:** Already signed with `WS_TICKET_KEY` (`purpose: "ws_ticket"`, `iss: "operix"`, `aud: "operix_ws"`); unaffected and verified passing.

---

## 6. Tests Added ([test_security_remediation.py](file:///d:/VS_Works/project_MNU/Operix-Graduation-Project-2027-/backend/tests/test_security_remediation.py))

- `test_sec01_rejects_default_or_weak_secrets_in_production`
- `test_sec01_accepts_valid_production_and_dev_configurations`
- `test_sec02_valid_access_token`
- `test_sec02_rejects_missing_or_null_exp`
- `test_sec02_rejects_expired_token`
- `test_sec02_rejects_wrong_signing_algorithm`
- `test_sec02_rejects_invalid_signature`
- `test_sec02_rejects_missing_required_claims_and_wrong_token_type`
- `test_sec02_token_separation_between_api_access_and_webrtc_stream`

---

## 7. Verification Results (Executed After Final Edit)

- **Security, Auth, WebSockets, WebRTC & Config Suite:**
  - Command: `$env:OPERIX_REJECT_PRODUCTION_DB="1"; python -m pytest backend/tests/test_security_remediation.py backend/tests/test_auth_endpoints.py backend/tests/test_ws_ticket_auth.py backend/tests/test_ws_ticket_endpoint.py backend/tests/test_webrtc_streaming.py backend/tests/test_config.py backend/tests/test_cors_and_ws_origin.py backend/tests/test_websockets.py -v`
  - **Result:** **`65 passed, 4 warnings in 14.69s`**
- **PostgreSQL 19.0 `FORCE ROW LEVEL SECURITY` Suite (`test_alerts_api_force_rls.py`, `test_postgresql_force_rls.py`, `test_phase_4_2_e2e.py`):**
  - **Result:** **`9 passed, 2 warnings in 11.61s`**

---

## 8. Remaining Risks (Deferred Beyond Phase 4.5A)

- **SEC-03:** Legacy `/ws/events` query-token endpoint (`websockets.py`) remains enabled for backward compatibility.
- **SEC-04:** Public `/api/v1/auth/*` endpoints lack Redis-backed IP rate limiting.
- **SEC-05:** `.gitignore` still needs `*.pt` / `.env.*` hardening; `pip-audit` was not run offline.

---

## 9. Production Configuration Requirements (Placeholders Only)

Before deploying to Fly.io (`APP_ENV=production`), ensure all required secrets are configured:
```text
APP_ENV=production
SECRET_KEY=<32+ char cryptographically random secret>
WS_TICKET_KEY=<separate 32+ char cryptographically random secret>
DEFAULT_CV_API_KEY=<24+ char cryptographically random secret>
DATABASE_URL=postgresql+psycopg://<app_user>:<password>@<neon-host>/<db>?sslmode=require
REDIS_URL=rediss://<user>:<password>@<redis-host>:<port>/0
```

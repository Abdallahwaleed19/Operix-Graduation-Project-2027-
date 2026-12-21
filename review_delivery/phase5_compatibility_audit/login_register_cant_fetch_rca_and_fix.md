# Login & Register `"Can't fetch"` — Root-Cause Analysis & Fix

## Reported Problem
Attempting to Login or Register from the Operix Frontend produced `"Can't fetch"` (browser `TypeError: Failed to fetch` / `Can't fetch`).

## Verified Root Causes

1. **Vite Port vs Backend CORS Origin Mismatch:**
   - `Frontend/vite.config.js` configures `server.port: 3000` (`http://localhost:3000`).
   - `backend/app/core/config.py` (`ALLOWED_ORIGINS`) and `backend/.env.example` only allowed `http://localhost:5173` and `http://127.0.0.1:5173`. Requests from `http://localhost:3000` were blocked by CORS.
2. **Wrong Login Endpoint, Content-Type, and Session Shape (`Frontend/src/services/authService.js`):**
   - Live `login()` previously called `POST /auth/token` with `application/x-www-form-urlencoded` (`username`, `password`).
   - Phase 5 Backend (`backend/app/api/v1/endpoints/auth.py`) implements `POST /api/v1/auth/login` accepting `application/json` (`{ email, password, factory_id? }`) and returning `{ status: "success", data: { access_token, refresh_token, token_type, expires_in, user } }`.
   - Previous live `login()` also did not store `operix_refresh_token` or `operix_auth_session` (`session.user`), which `Frontend/src/context/AuthContext.jsx` requires.
   - Previous `logout()` did not revoke `refresh_token` via `POST /api/v1/auth/logout`.
3. **Self-Registration Not Implemented on Backend (`POST /auth/register` Missing):**
   - `authService.register()` previously called `POST /auth/register` (and related `/auth/verify-email`, `/auth/resend-verification`, `/auth/forgot-password`, `/auth/validate-reset-token`, `/auth/reset-password`).
   - `backend/app/api/v1/endpoints/auth.py` implements **only**: `POST /login`, `GET /me`, `POST /refresh`, `POST /logout`, `POST /ws-ticket`.
   - User onboarding in Phase 5 is **invite-only** via `POST /api/v1/users/invite` (`backend/app/api/v1/endpoints/users.py`).
4. **Mock Auth Default Flag (`Frontend/src/services/apiClient.js`):**
   - `API_CONFIG.modules.auth` previously defaulted to `true` even when `VITE_USE_MOCK_DATA=false` was set, unless `VITE_USE_MOCK_AUTH=false` was separately specified.
5. **Opaque Network/CORS Error Propagation (`Frontend/src/services/apiClient.js`):**
   - `fetch()` `TypeError`s (`Failed to fetch` / `Can't fetch` when Backend or Redis is down or CORS rejects) were rethrown raw without context.
   - Note: `backend/app/main.py` lifespan fails startup (`RuntimeError`) if Redis (`REDIS_URL`, default `redis://localhost:6379/0`) is not reachable. During environment inspection, port `6379` was not listening (`connect_ex` returned `10035`), which also prevents `uvicorn` from starting unless Redis is running.

## Applied Fixes (Authorized Scope)

- `backend/app/core/config.py` & `backend/.env.example`: Added `http://localhost:3000` and `http://127.0.0.1:3000` to `ALLOWED_ORIGINS` (kept explicit origins; no wildcard `*` with credentials).
- `Frontend/src/services/authService.js`:
  - Updated live `login()` to `POST /api/v1/auth/login` with JSON `{ email, password }`, normalized `LoginData.user` (`roleDisplayMap` mapping `factory_admin`/`platform_admin`/`factory_manager`/`safety_supervisor`/`viewer` to `AuthContext.ROLES`), and persisted `operix_auth_session`, `operix_token`, and `operix_refresh_token`.
  - Updated `logout()` to call `POST /api/v1/auth/logout` when live with a refresh token, and clear all auth storage keys.
  - Updated live `register()` to throw `501 REGISTRATION_UNSUPPORTED` explaining that Backend is invite-only (`POST /api/v1/users/invite`) rather than hitting a non-existent `/auth/register`.
  - Added `getMe()` (`GET /api/v1/auth/me`) and `refreshSession()` (`POST /api/v1/auth/refresh`).
- `Frontend/src/services/apiClient.js`:
  - Changed `modules.auth` default from hardcoded `true` to `globalUseMock`.
  - Wrapped `TypeError` / network fetch failures with a clear diagnostic message naming `API_CONFIG.baseURL`, server availability, and CORS.

## Verification

- **Live HTTP `uvicorn` Probe** (`verify_live_auth.py` on `127.0.0.1:18011`, isolated SQLite DB, no-op lifespan):
  - `OPTIONS /api/v1/auth/login` (`Origin: http://localhost:3000`) → `200`, `Access-Control-Allow-Origin: http://localhost:3000`
  - `POST /api/v1/auth/login` → `200`, `Access-Control-Allow-Origin: http://localhost:3000`
  - `GET /api/v1/auth/me` → `200` (`factory_admin`)
  - `POST /api/v1/auth/refresh` → `200`
  - `POST /api/v1/auth/logout` → `200` (`{'revoked': True}`)
  - `POST /api/v1/auth/register` → `404` (confirmed absent)
- **Frontend Mock Auth Suite:** `node Frontend/src/services/__tests__/authService.test.js` → `30/30 PASSED`.

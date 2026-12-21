# Operix — Phase 4.4B: Security & Secrets Deep Audit Report

**Date:** 2026-12-16  
**Scope:** Phase 4.4B ONLY — Read-only application, database, Edge Agent, WebSocket, dependency, and Git security audit.  
**Strict Mode Compliance:** No source code modified, no secrets rotated or printed, no production Neon/Fly.io/Vercel access, and no Git commits/pushes.

---

## 1. Executive Summary

Operix demonstrates strong foundational security controls: `bcrypt` (`rounds=12`) password hashing, constant-time HMAC-SHA256 verification (`hmac.compare_digest`), short-lived single-use Redis-backed WebSocket tickets (`/ws/v2/events`), `FORCE ROW LEVEL SECURITY` across all tenant-scoped tables, `EdgeAgent` URL credential redaction (`redact_url`), and `0` offline `npm audit` vulnerabilities.

However, this deep audit identified **3 CRITICAL/HIGH confirmed security findings** and **6 MEDIUM/LOW findings / theoretical risks** that should be remediated before production launch.

---

## 2. Confirmed Security Findings

### SEC-01 — Hardcoded Default `SECRET_KEY` and `DEFAULT_CV_API_KEY` Without Production Startup Rejection
- **Affected Component:** `backend/app/core/config.py` (`Settings.SECRET_KEY`, `Settings.DEFAULT_CV_API_KEY`)
- **Description:** `SECRET_KEY` and `DEFAULT_CV_API_KEY` have hardcoded default strings in source code, and `Settings` has no validator rejecting those defaults when `APP_ENV == "production"`.
- **Evidence:** `backend/app/core/config.py:40, 55`
- **Severity:** **CRITICAL**
- **Exploitability:** High if `SECRET_KEY` or `DEFAULT_CV_API_KEY` is omitted from Fly.io secrets.
- **Potential Impact:** Complete JWT forgery (arbitrary user/factory impersonation, MediaMTX stream token forgery) and unauthorized event ingestion via `/api/v1/events/ingest` (`X-Camera-Key`).
- **Recommended Fix:** Add a `@model_validator(mode="after")` on `Settings` that raises `ValueError` at startup if `APP_ENV.lower() == "production"` and `SECRET_KEY` or `DEFAULT_CV_API_KEY` equals its default value (or `len(SECRET_KEY) < 32`).
- **Regression Tests Required:** Unit test instantiating `Settings(APP_ENV="production", WS_TICKET_KEY=...)` with default `SECRET_KEY` / `DEFAULT_CV_API_KEY` and asserting `ValidationError`.

---

### SEC-02 — `decode_access_token()` Does Not Reject Tokens Missing `exp` or Non-Access Token Types
- **Affected Component:** `backend/app/core/security.py` (`decode_access_token`, `create_stream_token`)
- **Description:** `decode_access_token()` checks `if exp and datetime.now(timezone.utc).timestamp() > exp:`, which silently skips expiration if `exp` is `None`/omitted. Additionally, `create_stream_token()` signs MediaMTX stream tokens with `SECRET_KEY` (`type: "webrtc_stream"`), and `decode_access_token()` does not reject `type == "webrtc_stream"` tokens.
- **Evidence:** `backend/app/core/security.py:161-206`
- **Severity:** **HIGH**
- **Exploitability:** Medium (requires signing key compromise or future token-issuance bug omitting `exp`).
- **Potential Impact:** Non-expiring access tokens if `exp` is absent; cross-purpose token confusion between MediaMTX stream tokens and API access tokens.
- **Recommended Fix:** Require `exp` to be a numeric timestamp (`if not isinstance(exp, (int, float)): raise AuthenticationException(...)`) and reject `payload.get("type") == "webrtc_stream"` in `decode_access_token()` (or sign stream tokens with a dedicated `STREAM_TOKEN_KEY` / `typ` claim). Also validate `header.get("alg") == "HS256"` in `_decode_and_verify()`.
- **Regression Tests Required:** Unit tests verifying tokens without `exp`, with `exp=None`, or with `type="webrtc_stream"` are rejected by `decode_access_token()`.

---

### SEC-03 — Legacy `/ws/events` Accepts Long-Lived JWT in Query String
- **Affected Component:** `backend/app/api/v1/endpoints/websockets.py`, `Frontend/src/services/websocketService.js`
- **Description:** While `/ws/v2/events` uses short-lived single-use Redis tickets, legacy `/ws/events?token=<jwt>` remains active and `websocketService.js` falls back to it if ticket acquisition fails.
- **Evidence:** `backend/app/api/v1/endpoints/websockets.py:122-133`, `Frontend/src/services/websocketService.js:128-132`
- **Severity:** **MEDIUM**
- **Exploitability:** Medium (access logs, browser history, or proxy telemetry recording query parameters).
- **Potential Impact:** Leakage of long-lived user JWTs in HTTP proxy/reverse-proxy logs.
- **Recommended Fix:** Deprecate and disable `/ws/events` when `APP_ENV == "production"` (or disable query-JWT fallback in production frontend builds).
- **Regression Tests Required:** Test asserting `/ws/events` rejects connections when `APP_ENV == "production"`.

---

### SEC-04 — Unauthenticated Public Endpoints Lack IP Rate Limiting
- **Affected Component:** `backend/app/api/v1/endpoints/auth.py`
- **Description:** Rate limiting is implemented in `edge_agents.py` (`_check_edge_event_rate_limit`), but `/api/v1/auth/login`, `/api/v1/auth/register`, and `/api/v1/auth/refresh` have no IP-based rate limiter (relying only on per-user 5-attempt lockout for `/login`).
- **Evidence:** `backend/app/api/v1/endpoints/edge_agents.py`, `backend/app/api/v1/endpoints/auth.py:194-238`
- **Severity:** **MEDIUM**
- **Exploitability:** High (public internet endpoints on `https://operix-backend.fly.dev`).
- **Potential Impact:** Credential stuffing across many accounts, registration spam, or bcrypt CPU exhaustion (DoS on 1-CPU `512mb` Fly.io VM).
- **Recommended Fix:** Add Redis-backed sliding-window IP rate limiting on `/api/v1/auth/*` endpoints.
- **Regression Tests Required:** Integration test verifying `429 Too Many Requests` after exceeding auth rate threshold.

---

### SEC-05 — Tracked `.pt` Model Weights & Unignored `.env.*` Variants in Git
- **Affected Component:** `.gitignore`, Git repository (`Computer Vision/member_2_fall_detection/yolo26n-pose.pt`, `weights/best_v2.pt`)
- **Description:** Two `.pt` model binaries are tracked in Git (`commit 3276139`, `commit 4f199a7`), `best_repacked.pt` is untracked, and `.gitignore` only ignores `.env` (not `.env.*` except templates). Also `backend/test_operix.db` was previously committed (`commit 9dbb160`) before being untracked (`commit 80a4ead`).
- **Evidence:** `.gitignore:13-42`, `git log --all --stat`
- **Severity:** **MEDIUM**
- **Exploitability:** Low (no secrets found in scanned `.env`/key/cert filenames in Git history).
- **Potential Impact:** Repository bloat and accidental commit of local `.env.local` / `.env.production` files.
- **Recommended Fix:** Add `*.pt`, `*.pth`, `*.onnx`, `*.engine`, and `.env.*` (with `!.env.example`, `!.env.test`) to `.gitignore`; store model weights in release artifacts / object storage rather than Git history (without rewriting history unless coordinated).
- **Regression Tests Required:** `git check-ignore` verification on `.pt` and `.env.local`.

---

## 3. Theoretical / Environmental Risks & Controls Audit

### SEC-06 — Edge Agent Local Credential & Queue Storage Without OS ACL / DPAPI Encryption
- **Affected Component:** `EdgeAgent/app/credentials_store.py`, `EdgeAgent/communication/offline_queue.py`
- **Description:** `EdgeAgent/.agent_credentials.json` and `EdgeAgent/.edge_offline_queue.db` are stored as standard files without explicit Windows ACL restriction or DPAPI encryption.
- **Evidence:** `EdgeAgent/app/credentials_store.py:25-37`, `EdgeAgent/app/config.py:19`
- **Severity:** **MEDIUM** (Theoretical unless factory Windows host is shared with untrusted local users)
- **Recommended Fix:** Run Edge Agent under a dedicated Windows Service account and restrict directory ACLs (`icacls`) to that account + Administrators.

---

### SEC-07 — RTSP Camera Credentials Passed on FFmpeg Process Command Line
- **Affected Component:** `EdgeAgent/streaming/whip_publisher.py`
- **Description:** `whip_publisher.py` properly redacts RTSP credentials in logs (`redact_url()`), but passes `rtsp_url` as a CLI argument to `ffmpeg`, which is visible to local OS process inspection (`Win32_Process`) on the Windows host.
- **Evidence:** `EdgeAgent/streaming/whip_publisher.py:43-50, 214, 261`
- **Severity:** **LOW** (Theoretical; standard FFmpeg limitation on shared hosts)
- **Recommended Fix:** Run Edge Agent under a dedicated Windows Service account; avoid shared interactive logins on the Edge host.

---

### SEC-08 — PostgreSQL `FORCE ROW LEVEL SECURITY` & Connection Pooling Hygiene
- **Affected Component:** `backend/migrations/versions/0000..0004`, `backend/app/core/database.py`
- **Status:** **PASS** (with production role caveat)
- **Description:** All tenant-scoped tables in `0000`, `0002`, and `0004` enforce `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY`. `set_tenant_context()` uses transaction-local `set_config(..., true)` (`is_local=true`), so context never leaks across pooled connections after `commit()` or `rollback()` (verified in Phase 4.1A.1–4.3C.1 PG19 tests).
- **Caveat (NOT VERIFIED in Prod):** Production Neon connection MUST use a `NOSUPERUSER NOBYPASSRLS` role (`operix_app`); if production connects with a `BYPASSRLS` role, RLS is bypassed.

---

### SEC-09 — Dependency Vulnerability Scanning
- **Frontend (`Frontend/`):** `npm audit --offline` -> **`0` vulnerabilities**.
- **Backend Python:** `pip-audit` is **not installed** in the offline sandbox (**NOT VERIFIED** for Python CVEs). Also `backend/requirements.txt` uses lower-bound ranges (`>=`) for most packages (except `fastapi>=0.115.0,<0.136.0` and `redis==8.2.0`), risking non-reproducible builds unless a lockfile (`requirements.lock` / `pip-compile`) is used.

---

## 4. Prioritized Remediation Sequence (For Future Approved Phase 4.5+)

1. **[CRITICAL] Reject Default `SECRET_KEY`, `DEFAULT_CV_API_KEY`, and `sqlite://` in `APP_ENV == "production"`** (`backend/app/core/config.py`, `database.py`).
2. **[CRITICAL] Verify Production Neon Role (`NOSUPERUSER NOBYPASSRLS`) & Fly.io Secrets** (`SECRET_KEY`, `WS_TICKET_KEY`, `DEFAULT_CV_API_KEY`, `DATABASE_URL`, `REDIS_URL`).
3. **[HIGH] Harden `decode_access_token()`** to require numeric `exp`, verify `alg == "HS256"`, and reject `type == "webrtc_stream"` tokens (`backend/app/core/security.py`).
4. **[MEDIUM] Disable Legacy `/ws/events` Query-Token Endpoint in Production** (`websockets.py`) and add IP rate limiting on `/api/v1/auth/*` (`auth.py`).
5. **[MEDIUM] Tighten `.gitignore`** for `*.pt` / `.env.*`, generate a pinned Python lockfile, and run `pip-audit` in CI.
6. **[LOW/OPS] Harden Windows Edge Host** with dedicated service account ACLs on `EdgeAgent/.agent_credentials.json` and `.edge_offline_queue.db`.

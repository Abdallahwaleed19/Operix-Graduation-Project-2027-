# OPERIX — FINAL TEST RESULTS

**Executed:** 2026-12-21 UTC
**Environments:**
- Backend & EdgeAgent & AI: `backend\.venv\Scripts\python.exe` (Python `3.14.8`, pytest `9.2.0`)
- Real Disposable PostgreSQL: PostgreSQL `18` (`initdb` ephemeral cluster on `127.0.0.1:55432`, Alembic `0000`–`0006`, `operix_app` `NOBYPASSRLS`)
- Frontend & Playwright: Node.js `v24.22.0`, Vite `v6.4.6`, Python `3.14` Playwright Chromium headless
- Computer Vision Asset/Import Check: Python `3.13` (`cv2 5.0.0`, `torch 2.13.0+cpu`, `pandas`, `jsonschema`)

---

## 1. Complete Executed Verification Matrix

| Test Suite | Exact Command | Passed | Failed | Skipped | Blocked / Deselected | Notes |
|---|---|---|---|---|---|---|
| **Backend Syntax / Compileall** | `.\.venv\Scripts\python.exe -m compileall -q app migrations` | All modules | **0** | 0 | 0 | Clean compilation |
| **Backend Full Suite (SQLite)** | `APP_ENV=test DEBUG=false OPERIX_REJECT_PRODUCTION_DB=1 pytest -q` | **308** | **0** | **13** | 5 deselected (`live_postgres`) | 10 of the 13 skipped tests are the live-PG RLS tests executed directly below (`19/19` passed) |
| **Real Disposable PostgreSQL 18 `FORCE RLS` + `operix_app` + 17-Step E2E** | `pytest tests/test_postgresql_force_rls.py tests/test_alerts_api_force_rls.py tests/test_phase5_security_hardening.py tests/test_final_e2e_graduation_scenario.py -v` (with `OPERIX_TEST_PG_URL` = `operix_app`) | **19** | **0** | **0** | 0 | Verified real `NOBYPASSRLS`, Factory A/B read/update/delete isolation, pool reuse, background dispatch, alerts/targets/zones/incidents/audit logs, analytics, PDF report generation & download, AI Assistant, logout |
| **Disposable PG18 Alembic `upgrade head` + Read-Only Verifier** | `alembic upgrade head` (`MIGRATION_DATABASE_URL`) + `scripts/verify_supabase_readonly.py --allow-missing-vector` (`operix_app`) | **9/9 checks (`overall_ok: true`)** | **0** | 0 | 0 | Full `0000` → `0006_alerts_lifecycle_audit` upgrade verified cleanly |
| **Production Supabase Read-Only Catalog & Orphan Check** | Read-only SQL on `hdcgraztoedwdtcsmoem` | **All checks pass** | **0** | 0 | 0 | `alembic_version=0006`, `32` tables, `84` indexes, `0` unvalidated FKs, `39` FORCE RLS tables, `0` orphans across 8 FK checks, `0` `PUBLIC`/`anon`/`authenticated` grants |
| **Frontend Unit & Contract Tests** | `node --test src/services/__tests__/*.test.js` | **11/11 files** (`134+` assertions) | **0** | 0 | 0 | Includes `apiIntegration` (24), `authService` (30), `loginMockModeVisibility` (13), `uiAuditVerification` (64), `zonesCrud` (3) |
| **Frontend Vite Production Build** | `node node_modules/vite/bin/vite.js build` | **1675 modules** | **0** | 0 | 0 | Built cleanly in `7.00s` |
| **Playwright Chromium Browser E2E** | `playwright.sync_api` headless Chromium vs `Frontend/dist` | **10** | **0** | 0 | 0 | 5 protected route redirects, login/register/forgot-password rendering, 0 broken images, 0 console/page errors, `0px` mobile overflow |
| **Edge Agent Suite** | `pytest EdgeAgent/tests -v` | **26** | **0** | **1** | 0 | 1 skipped (`test_phase_4_3a_pipeline.py` requires live local MediaMTX + FFmpeg) |
| **AI Multi-Model Orchestrator Suite** | `pytest AI/tests -v` | **9** | **0** | **2** | 0 | 2 skipped (`ultralytics`/`cv2`/`lap` not installed in backend venv) |
| **AI Services Offline Suite** | `pytest backend/ai-services/*/tests -k "not TestDatabaseLoaderIntegration and not TestIngestionPipelineIntegration"` | **202** | **2** (local PG `localhost:5432` in `TestEndToEndRAG`) | **51** | 4 deselected (local PG) | All pure offline unit tests passed (`202`); 6 local-PG tests require persistent local PG on default port/creds |
| **Standalone CV Modules (`Computer Vision/*/tests`)** | `pytest "Computer Vision/operix-ppe-detection/tests" "Computer Vision/member_2_fall_detection/tests"` | **0** (imports + weight zips verified on Py3.13) | 0 | 0 | **13 collection errors (BLOCKED BY ENV)** | Blocked by missing `ultralytics` + `pytest` in Python 3.13 / missing `cv2`, `pandas`, `jsonschema` in backend venv; weight archives verified valid |
| **Git Diff & Secret Hygiene** | `git diff --check` + staged regex secret scan | **Clean** | **0** | — | — | Zero whitespace errors, zero leaked secrets |

---

## 2. Transparent Accounting of Skipped / Blocked Items

- **No skipped or blocked test is counted as passed.**
- Standalone CV model inference (`ultralytics`, CUDA PyTorch wheel, `best_repacked.pt`, `yolo26n.pt`), physical LAN RTSP cameras, live local MediaMTX/FFmpeg WHIP/WHEP pipeline, and live external third-party SMTP/Telegram/LLM API calls remain explicitly documented in `FINAL_KNOWN_LIMITATIONS.md`.

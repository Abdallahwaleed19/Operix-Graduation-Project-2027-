# Operix — Comprehensive Test Results Report

**Execution Timestamp:** 2026-12-21 (all runs executed **after** final Stage 2–6 code edits).

---

## 1. Executed Test Suites Summary

| Test Suite | Command | Result | Exact Notes / Caveats |
| :--- | :--- | :--- | :--- |
| **Python Syntax Check** | `python -m compileall -q backend\app backend\ai-services EdgeAgent AI` | **PASS (Exit 0)** | Clean across all 4 Python subtrees. |
| **Backend API & Unit Tests** | `python -m pytest backend\tests --ignore=backend\tests\test_postgresql_force_rls.py -q` | **292 passed, 5 skipped, 5 deselected** (69.30s) | `5 skipped`: `test_phase_4_2_e2e.py` (3) & `test_alerts_api_force_rls.py` (2) require `OPERIX_TEST_PG_URL`. `5 deselected`: `-m "not live_db"`. |
| **PostgreSQL 19 FORCE RLS & E2E** | `python "<scratch>\run_pg_tests.py"` | **9 passed** (16.46s) | Ephemeral PG 19.0 + Alembic `0000`–`0004` + `operix_app` (`NOBYPASSRLS`): runs `test_alerts_api_force_rls.py` (2), `test_postgresql_force_rls.py` (4), and `test_phase_4_2_e2e.py` (3). |
| **Alembic Offline SQL Check** | `cd backend; python -m alembic upgrade head --sql` | **PASS (Exit 0)** | Verified `33` `CREATE TABLE` & `7` `FORCE ROW LEVEL SECURITY` statements across `0000`–`0004`. |
| **Backend AI-Services** | `pytest backend\ai-services\incident_evidence\tests reports_generation\{test_report_data,test_report_service,test_reports_security}.py workforce_analytics\tests -q` | **115 passed, 51 skipped** (1.92s) | `51 skipped`: live `operix_db` tests skipped; `test_excel_generator.py` & `test_pdf_generator.py` omitted cleanly because `openpyxl`/`reportlab` are absent in system Python 3.14. |
| **EdgeAgent & AI Multi-Model** | `$env:NO_PROXY="127.0.0.1,localhost"; python -m pytest EdgeAgent\tests AI\tests -q` | **33 passed, 2 skipped** (19.42s) | **24/24** `EdgeAgent/tests` passed (including MediaMTX + FFmpeg WHIP dual-camera test). **9/11** `AI/tests` passed (`2 skipped` via `importorskip("numpy"/"cv2"/"pandas")`). |
| **Frontend Test Scripts (`Node`)** | `Get-ChildItem Frontend\src\services\__tests__\*.test.js` | **191 passed, 2 failed** | `6/7` scripts 100% pass (`apiIntegration` 24, `authService` 30, `loginMockModeVisibility` 13, `phase5Integration` 22, `stage5bUiFixes` 23, `uiAuditVerification` 64). `profileAndTheme.test.js`: 15 passed, 2 failed (legacy selector assertions on moved Navbar avatar & AuthLayout top-right inline style). |
| **Frontend Production Build** | `cd Frontend; npm run build` | **PASS (Exit 0)** | `1674 modules transformed`, built in `7.10s`. |
| **Playwright Chrome Browser E2E** | `$env:NO_PROXY="127.0.0.1,localhost"; python "<scratch>\e2e_orchestrator.py"` | **7/7 scenarios PASS** | `TC-B01`..`TC-B07` passed against ephemeral PG 19 + Uvicorn + Vite + Chrome (`0` console, page, or HTTP `>=400` errors). |

---

## 2. Verified Through Previous Logs Only / Not Run in Session

- **Standalone GPU Inference Benchmarks (`48.43` FPS PPE, `48.22` FPS Fall, `32.64` FPS combined on T1200):** Previously verified in Phase 1.6A/1.6B/2.0 reports inside `%LOCALAPPDATA%\Operix\venvs\operix-cv-*`. Not re-run here because Windows Application Control policy blocked executing Python binaries under `%LOCALAPPDATA%\Operix\venvs\`.
- **Excel/PDF Binary Report Generator Tests (`test_excel_generator.py`, `test_pdf_generator.py`):** Not executed on system Python 3.14 due to missing `openpyxl` and `reportlab` packages (both are pinned in `backend/requirements.txt`).
- **Live Cloud Targets (Fly.io, Vercel, Neon) & Physical RTSP Hardware:** Explicitly excluded (`Not Tested`).

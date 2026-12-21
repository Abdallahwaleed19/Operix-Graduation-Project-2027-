# OPERIX — INTEGRATION TEST REPORT

All results reported below were observed directly from command executions run after the final repository edits (`HEAD bdeb36dc2f8004b76ea92f149708d1908ddae8ed` + uncommitted workspace fixes).

---

## 1. Execution Summary Table

| # | Test Suite | Command / Runner | Result | Duration | Notes / Skips / Failures |
| :---: | :--- | :--- | :--- | :--- | :--- |
| 1 | **Python Bytecode Compilation** | `python -m compileall -q backend\app backend\ai-services backend\migrations EdgeAgent AI scripts` | **PASS (Exit 0)** | — | Zero syntax errors across backend, migrations, EdgeAgent, AI, scripts. |
| 2 | **Supabase Read-Only Verifier + RAG PG19 Integration** | `python scratch/run_rag_pg_tests.py` (`scripts/verify_supabase_readonly.py` w/ raw `postgresql://` + `--allow-missing-vector`, then `test_ingestion.py` + `test_end_to_end.py`) | **PASS (`overall_ok: true`, 22/22 RAG tests)** | 5.87s (RAG) | Read-only check confirmed all `29` ORM tables, `21` `FORCE RLS` tables, `0005` head, `fk_discovered_matched_camera`, and `DatabaseKnowledgeLoader` `postgresql://` normalization under `psycopg` v3. |
| 3 | **Backend Core & Security (SQLite)** | `python -m pytest backend\tests --ignore=backend\tests\test_postgresql_force_rls.py -q` | **292 passed, 5 skipped, 5 deselected** | 185.51s | `5 skipped` require `OPERIX_TEST_PG_URL`; `5 deselected` via `-m "not live_db"`. **0 failed.** |
| 4 | **PostgreSQL 19 `FORCE RLS` & E2E** | `NO_PROXY=127.0.0.1,localhost python scratch/run_pg_tests.py` (`operix_app` `NOSUPERUSER NOBYPASSRLS`) | **10 passed** | 47.38s | Covers all `5` skipped PG tests from suite #3 + `5` PG RLS/lifecycle/camera-FK deletion tests. **0 failed.** |
| 5 | **Backend AI-Services (`pytest` offline scope)** | `pytest backend\ai-services\{incident_evidence,reports_generation/(data,service,security),workforce_analytics,llm_rag_assistant/(assistant,actions,setup,retrieval,security)}` (`APP_ENV=test TEST_MODE=1`) | **150 passed, 51 skipped** | 9.71s | `12` subtests passed. Excluded `test_{excel,pdf}_generator.py` (no `openpyxl`/`reportlab` globally) and DB RAG files (verified in suite #2); `51` skipped because `workforce_analytics.database.test_connection()` returns `False` without an injected `Session`. |
| 6 | **EdgeAgent, AI & CPU CV Tests** | `NO_PROXY=127.0.0.1,localhost pytest EdgeAgent\tests AI\tests Computer Vision/{operix-ppe-detection/tests/{test_cleaning,test_discovery,test_error_analysis},member_2_fall_detection/tests/test_event_schema}.py -v` | **41 passed, 2 skipped** | 38.07s | Includes live MediaMTX WHIP/WHEP/AI/reconnect (`test_phase_4_3a_rtsp_whip_whep_ai_and_reconnect`) + 6 pure-Python CV tests. `2 skipped` in `AI/tests` (`cv2`/`pandas` absent in Python 3.14). |
| 7 | **Frontend Unit & Contract Suites** | `cd Frontend; node src/services/__tests__/*.test.js` (7 files) | **193 passed, 0 failed** | — | `apiIntegration` (24), `authService` (30), `loginMockModeVisibility` (13), `phase5Integration` (22), `profileAndTheme` (17), `stage5bUiFixes` (23), `uiAuditVerification` (64). |
| 8 | **Frontend Production Build** | `cd Frontend; npm run build` (`vite v6.4.6`) | **PASS (Exit 0)** | 23.13s | `1674` modules transformed; `dist/assets/index-QHpoZgoA.js 788.06 kB`. |
| 9 | **Chrome Playwright Full-Stack E2E** | `NO_PROXY=127.0.0.1,localhost python scratch/e2e_orchestrator.py` | **7/7 PASSED** | 130s | `TC-B01`..`TC-B07` passed against PG 19 `FORCE RLS` + Uvicorn + Vite (`VITE_USE_MOCK_DATA=false`). `console_errors=[]`, `page_errors=[]`, `unexpected_http_errors=[]`. |

---

## 2. Environment-Blocked Suites Explicitly Disclosed

- **Excel/PDF Binary Generators (`test_excel_generator.py`, `test_pdf_generator.py`):** Errored in global Python 3.14 (`run_all_tests.py`: `1` missing `openpyxl`, `7` missing `reportlab`) — require installing `backend/requirements.txt` inside a virtualenv on an online host.
- **OpenCV/Pandas/JSONSchema CV Tests:** `9` submodule test files fail collection in Python 3.14 due to absent `cv2`, `pandas`, or `jsonschema`; `%LOCALAPPDATA%\Operix\venvs\operix-cv-{ppe,fall}` cannot be read/executed inside standard sandbox (`PermissionError: [Errno 13]`).
- **Physical Factory RTSP Camera & Live Cloud Integration:** No physical LAN IP camera, live Fly.io backend, live Vercel deployment, or live Supabase database was hit during automated testing.

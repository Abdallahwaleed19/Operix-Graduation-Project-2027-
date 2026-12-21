# Operix Testing & Verification Guide

All test results below reflect actual executions performed **after all final code and DDL edits on branch `main` (`HEAD bdeb36d`)**.

---

## 1. Quick Command Reference

| Suite | Command | Latest Observed Result |
| :--- | :--- | :--- |
| **Syntax Compilation** | `python -m compileall -q backend\app backend\ai-services backend\migrations EdgeAgent AI scripts` | **Exit 0** |
| **Backend API & Security (SQLite)** | `python -m pytest backend\tests --ignore=backend\tests\test_postgresql_force_rls.py -q` | **292 passed, 5 skipped, 5 deselected** (`185.51s`) |
| **PostgreSQL 19 FORCE RLS & E2E** | `$env:NO_PROXY="127.0.0.1,localhost"; python "<scratch>\run_pg_tests.py"` | **10 passed** (`47.38s` under `operix_app` `NOSUPERUSER NOBYPASSRLS`) |
| **Supabase Read-Only Audit & RAG PG19 Integration** | `python "<scratch>\run_rag_pg_tests.py"` (`verify_supabase_readonly.py` w/ raw `postgresql://` + `--allow-missing-vector`, then `test_ingestion.py` + `test_end_to_end.py`) | **Read-only `overall_ok: true` (8 checks); 22 RAG PG tests passed** (`5.87s`) |
| **Backend AI-Services (`pytest` offline scope)** | `$env:PYTHONPATH="backend\ai-services"; $env:APP_ENV="test"; $env:TEST_MODE="1"; python -m pytest backend\ai-services\incident_evidence\tests backend\ai-services\reports_generation\tests\test_report_data.py backend\ai-services\reports_generation\tests\test_report_service.py backend\ai-services\reports_generation\tests\test_reports_security.py backend\ai-services\workforce_analytics\tests backend\ai-services\llm_rag_assistant\tests\test_assistant.py backend\ai-services\llm_rag_assistant\tests\test_agentic_actions.py backend\ai-services\llm_rag_assistant\tests\test_initial_setup.py backend\ai-services\llm_rag_assistant\tests\test_retrieval.py backend\ai-services\llm_rag_assistant\tests\test_phase3_4_security.py -q` | **150 passed, 51 skipped, 12 subtests passed** (`9.71s`) |
| **Backend AI-Services (`run_all_tests.py` without PG/deps)** | `$env:PYTHONPATH="backend\ai-services"; $env:APP_ENV="test"; $env:TEST_MODE="1"; python backend\ai-services\run_all_tests.py` | **199 discovered: 13 errors** (missing `openpyxl` x1, missing `reportlab` x7, unset `DATABASE_URL` x5) + **12 skipped** (`Database not reachable`) |
| **EdgeAgent, AI & CPU CV Tests** | `$env:NO_PROXY="127.0.0.1,localhost"; python -m pytest EdgeAgent\tests AI\tests "Computer Vision\operix-ppe-detection\tests\test_cleaning.py" "Computer Vision\operix-ppe-detection\tests\test_discovery.py" "Computer Vision\operix-ppe-detection\tests\test_error_analysis.py" "Computer Vision\member_2_fall_detection\tests\test_event_schema.py" -v` | **41 passed, 2 skipped** (`38.07s`; includes live MediaMTX WHIP/WHEP/AI reconnect `test_phase_4_3a_rtsp_whip_whep_ai_and_reconnect`) |
| **Frontend Unit/Contract Suites** | `cd Frontend; Get-ChildItem src\services\__tests__\*.test.js \| Sort-Object Name \| % { node $_.FullName }` | **193 passed, 0 failed** across all 7 scripts (`apiIntegration` 24, `authService` 30, `loginMockModeVisibility` 13, `phase5Integration` 22, `profileAndTheme` 17, `stage5bUiFixes` 23, `uiAuditVerification` 64) |
| **Frontend Production Build** | `cd Frontend; npm run build` | **Exit 0** (`1674` modules, `dist/assets/index-QHpoZgoA.js 788.06 kB`, `23.13s`) |
| **Browser Chrome E2E (Playwright)** | `$env:NO_PROXY="127.0.0.1,localhost"; python "<scratch>\e2e_orchestrator.py"` | **7/7 scenarios PASSED (`TC-B01`..`TC-B07`)**, `console_errors=[]`, `page_errors=[]`, `unexpected_http_errors=[]` |

---

## 2. Environment Notes & Exact Skip / Exclusion Reasons

1. **System Python (`3.14.10`):** Contains `torch 2.15.0+cpu`, `torchvision 0.29.2+cpu`, `numpy 2.5.5`, `fastapi`, `sqlalchemy`, `pydantic`, `psycopg`, `httpx`, `alembic`, `pytest 9.2.0`. It does **not** have `openpyxl`, `reportlab`, `cv2`, `pandas`, `ultralytics`, `jsonschema`, `lap`, `pypdf`, `fitz`, or `psycopg2` installed globally:
   - `test_excel_generator.py` and `test_pdf_generator.py` require installing `backend/requirements.txt` inside a virtual environment.
   - `2` `AI/tests` cases (`test_fall_provider_per_camera_isolation_and_reset`, `test_person_tracking_provider_zones_entry_exit_and_reset`) skipped because `cv2`/`pandas` are unavailable globally.
   - Remaining `Computer Vision/*/tests` & `member_1_person_tracking/tests` files (`test_adapter.py`, `test_annotations.py`, `test_keypoints.py`, `test_temporal_logic.py`, `test_camera_adapter.py`, `test_dev_replay.py`, `test_live_log.py`, `test_module_interface.py`, `test_person_tracking.py`) fail pytest collection due strictly to missing `jsonschema`, `pandas`, and `cv2`.
   - `51` tests under `backend/ai-services/workforce_analytics/tests/` skip intentionally (`Database not reachable`) because standalone engine creation was removed in Phase 2 (`workforce_analytics.database.test_connection(session=None)` returns `False`).
2. **Backend `5 skipped, 5 deselected`:**
   - The `5 skipped` in SQLite mode (`test_phase_4_2_e2e.py` x3 and `test_alerts_api_force_rls.py` x2) require `OPERIX_TEST_PG_URL` and **all 5 pass** together with `test_postgresql_force_rls.py` (x5) when executed via `run_pg_tests.py` (**10/10 passed**).
   - The `5 deselected` come from `-m "not live_db"` in `backend/pytest.ini`.
3. **Sandbox ACL & Proxy Caveats:** `%LOCALAPPDATA%\Operix\venvs\operix-cv-*` cannot be accessed inside standard terminal sandbox (`PermissionError: [Errno 13] Permission denied` on `pyvenv.cfg`), and `HTTP_PROXY`/`HTTPS_PROXY` requires `NO_PROXY=127.0.0.1,localhost` for loopback MediaMTX / Uvicorn tests.

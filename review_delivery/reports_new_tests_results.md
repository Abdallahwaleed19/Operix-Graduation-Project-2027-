# Reports Generation — New & Security Tests Audit

**Audit Date:** 2026-11-24  
**Test File:** `backend/ai-services/reports_generation/tests/test_reports_security.py`  
**Command:** `pytest reports_generation/tests/ -v` (`TEST_MODE=1`, `APP_ENV=test`)  
**Suite Result:** **73 passed, 0 failed** (including all 16 tests in `test_reports_security.py`).

---

## 1. Test Inventory & Results (`test_reports_security.py`)

| Class | Test Method | Purpose | Executed? | Result |
|---|---|---|---|---|
| `TestReportsSecurityPhase5` | `test_no_hardcoded_db_credentials_or_engine_creation` | Static scan for `create_engine(`, `postgresql+`, `://` in non-test files | Yes | PASS |
| `TestReportsSecurityPhase5` | `test_repository_requires_injected_session_or_engine` | `ReportRepository()` without session/engine raises `RuntimeError` | Yes | PASS |
| `TestReportsSecurityPhase5` | `test_factory_isolation_in_list_get_and_download` | `f1` can list/get/download; `f2` rejected with `ReportNotFoundError` | Yes | PASS |
| `TestReportsSecurityPhase5` | `test_path_traversal_rejected` | `../`, `..\`, `\x00` report IDs rejected | Yes | PASS |
| `TestReportsSecurityPhase5` | `test_disk_lookup_without_registry_uses_directory_factory_uuid` | Disk lookup scoped by `factory_id` directory | Yes | PASS |
| `TestReportsFactoryIsolationPhase6` | `test_get_report_raises_value_error_when_factory_id_none` | `get_report(..., factory_id=None)` raises `ValueError` | Yes | PASS |
| `TestReportsFactoryIsolationPhase6` | `test_get_report_file_path_raises_value_error_when_factory_id_none` | `get_report_file_path(..., factory_id=None)` raises `ValueError` | Yes | PASS |
| `TestReportsFactoryIsolationPhase6` | `test_list_reports_returns_empty_when_factory_id_none` | `list_reports(factory_id=None)` returns `[]` | Yes | PASS |
| `TestReportsFactoryIsolationPhase6` | `test_cross_factory_rejection_confirmed` | Cross-factory `f2` access rejected across `get`, `file_path`, `list` | Yes | PASS |
| `TestReportsFactoryIsolationPhase6` | `test_get_report_succeeds_with_valid_factory_id` | Matching `factory_id=f1` succeeds | Yes | PASS |
| `TestReportsRepositoryResultLifecyclePhase6` | `test_fetchone_session_path_materializes_row` | Calls `_execute_fetchone()` with mocked `Session` | Yes | PASS |
| `TestReportsRepositoryResultLifecyclePhase6` | `test_fetchall_session_path_materializes_rows` | Calls `_execute_fetchall()` with mocked `Session` | Yes | PASS |
| `TestReportsRepositoryResultLifecyclePhase6` | `test_no_session_no_engine_raises_runtime_error` | `_execute_fetchone/all/scalar` raise `RuntimeError` with no DB | Yes | PASS |
| `TestReportsRepositoryResultLifecyclePhase6` | `test_get_factory_info_no_session_raises_runtime_error` | `get_factory_info()` propagates `RuntimeError` | Yes | PASS |
| `TestReportsRepositoryResultLifecyclePhase6` | `test_get_factory_info_returns_default_on_db_error` | `get_factory_info()` falls back on non-`RuntimeError` exception | Yes | PASS |
| `TestReportsRepositoryResultLifecyclePhase6` | `test_engine_path_materializes_results_and_closes_connection` | **NEW:** Isolated `sqlite:///:memory:` `engine=` lifecycle test (checkout/checkin listeners, `fetchone`/`fetchall`/`scalar`, `engine.dispose()`, error cleanup) | Yes | PASS |

---

## 2. Verification Summary

- **Factory Isolation:** Verified by 5 tests in `TestReportsFactoryIsolationPhase6` + 3 tests in `TestReportsSecurityPhase5`.
- **Repository `engine=` Result Lifecycle:** Verified by `test_engine_path_materializes_results_and_closes_connection` using an isolated `sqlite:///:memory:` engine and SQLAlchemy `checkout`/`checkin` event listeners. It confirms connection open/close per query, materialization before closure, row accessibility after `engine.dispose()`, non-`Result` return type, and connection cleanup on `OperationalError`.

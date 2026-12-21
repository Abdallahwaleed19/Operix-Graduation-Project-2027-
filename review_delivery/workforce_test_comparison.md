# Workforce Analytics Test Counts Comparison

**Audit Date:** 2026-11-24  
**Question:** Why did the previous report record **17 passed / 12 skipped** while the new report recorded **25 passed / 51 skipped**?

---

## 1. Side-by-Side Comparison

| Comparison Item | Previous Run (`review_handover/test_results.md`) | New Run (Handover Report) | Explanation |
|---|---|---|---|
| **Command** | `python -m unittest discover -s workforce_analytics/tests -t ai-services` | `pytest workforce_analytics/tests/ -v` | Different test runners (`unittest` vs `pytest`). |
| **Test discovery path** | `workforce_analytics/tests` | `workforce_analytics/tests/` | Same directory, different test collection rules. |
| **Collected tests** | 29 (verified via `unittest discover` = 34 after adding 5 new tests) | 76 (verified via `pytest --collect-only -q`) | `unittest` only collects `unittest.TestCase` subclasses; `pytest` also collects plain test classes/functions in `test_analytics.py` (42 tests using `db_available` fixture). |
| **Passed** | 17 | 25 | +5 new `TestWorkforceProductionGuardPhase4Fix5` tests (`test_phase2_integration.py`) + 3 pytest-style unit tests in `test_analytics.py` (`test_connection` / mocked unit tests). |
| **Skipped** | 12 | 51 | 12 `unittest` skips in `test_service.py` + 39 `pytest.skip("DB not reachable")` in `test_analytics.py` DB-dependent classes. |
| **Failed** | 0 | 0 | Both runs had 0 failures after `test_empty_dataset_returns_zero` was updated. |
| **Environment** | `TEST_MODE` unset; offline (no PostgreSQL) | `TEST_MODE=1`, `APP_ENV=test`; offline (no PostgreSQL) | `workforce_analytics/config.py` now requires `TEST_MODE=1` or `APP_ENV=development/test` when `OPERIX_FACTORY_ID` is unset. |

---

## 2. Verified Findings

1. **Test runner changed (`unittest` → `pytest`):**  
   Re-running `python -m unittest discover -s workforce_analytics/tests -t .` in the current repo collects **34** tests (22 passed, 12 skipped — the original 29 plus the 5 new tests in `TestWorkforceProductionGuardPhase4Fix5`).  
   Running `pytest workforce_analytics/tests/ --collect-only -q` collects **76** tests because `test_analytics.py` defines pytest-style classes (not inheriting from `unittest.TestCase`) that use the `db_available` pytest fixture.
2. **Real coverage increase vs. collection difference:**  
   - **Genuine new coverage:** +5 new unit tests in `TestWorkforceProductionGuardPhase4Fix5` (`workforce_analytics/tests/test_phase2_integration.py`) testing dev/test/prod `DEFAULT_FACTORY_ID` guard logic.
   - **Collection artifact:** +42 tests from `test_analytics.py` were newly collected only because `pytest` was used instead of `unittest`; 39 of those skipped due to `db_available` being `False` in the offline environment.

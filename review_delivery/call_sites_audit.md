# Call Sites Audit: `get_report()` and `get_report_file_path()`

**Audit Date:** 2026-11-24  
**Scope:** Entire Operix repository (`*.py`, excluding `__pycache__`).

---

## 1. Definitions

| Function | File | Line | Signature |
|---|---|---:|---|
| `ReportService.get_report` | `backend/ai-services/reports_generation/services/report_service.py` | 131 | `def get_report(self, report_id: str, factory_id: UUID) -> ReportMetadata:` |
| `ReportService.get_report_file_path` | `backend/ai-services/reports_generation/services/report_service.py` | 186 | `def get_report_file_path(self, report_id: str, factory_id: UUID) -> Path:` |
| `get_report` (FastAPI route handler) | `backend/app/api/v1/endpoints/reports.py` | 104 | `def get_report(report_id: str, user: AuthenticatedUser = Depends(get_current_user_context), reports_svc: Any = Depends(get_reports_service_dep))` |

---

## 2. Complete Call Sites Inventory

| Function | File | Line | Call Type | `factory_id` Passed? | Identity Source | Result |
|---|---|---:|---|---|---|---|
| `get_report` | `backend/app/api/v1/endpoints/reports.py` | 110 | **Production (FastAPI router)** | **NO** (`reports_svc.get_report(report_id)`) | N/A (`user.factory_id` available but not passed) | **FAIL — `TypeError` at runtime** (missing required `factory_id`) |
| `get_report` | `backend/app/api/v1/endpoints/reports.py` | 136 | **Production (FastAPI router)** | **NO** (`reports_svc.get_report(report_id)`) | N/A (`user.factory_id` available but not passed) | **FAIL — `TypeError` at runtime** (missing required `factory_id`) |
| `get_report_file_path` | `backend/app/api/v1/endpoints/reports.py` | 142 | **Production (FastAPI router)** | **NO** (`reports_svc.get_report_file_path(report_id)`) | N/A (`user.factory_id` available but not passed) | **FAIL — `TypeError` at runtime** (missing required `factory_id`) |
| `get_report` | `backend/ai-services/reports_generation/services/report_service.py` | 196 | **Internal helper call** (inside `get_report_file_path`) | **YES** (`self.get_report(report_id, factory_id=factory_id)`) | Caller-supplied `factory_id` (validated non-empty at line 194) | **SAFE** |
| `get_report` | `backend/ai-services/reports_generation/tests/test_reports_security.py` | 67 | Test | YES (`factory_id=f1`) | Test UUID `f1` | PASS |
| `get_report_file_path` | `backend/ai-services/reports_generation/tests/test_reports_security.py` | 68 | Test | YES (`factory_id=f1`) | Test UUID `f1` | PASS |
| `get_report` | `backend/ai-services/reports_generation/tests/test_reports_security.py` | 73 | Test | YES (`factory_id=f2`) | Test UUID `f2` (cross-tenant check) | PASS (raises `ReportNotFoundError`) |
| `get_report_file_path` | `backend/ai-services/reports_generation/tests/test_reports_security.py` | 75 | Test | YES (`factory_id=f2`) | Test UUID `f2` (cross-tenant check) | PASS (raises `ReportNotFoundError`) |
| `get_report` | `backend/ai-services/reports_generation/tests/test_reports_security.py` | 82 | Test | YES (`factory_id=uuid4()`) | Random UUID (traversal check) | PASS (raises `ReportNotFoundError`) |
| `get_report_file_path` | `backend/ai-services/reports_generation/tests/test_reports_security.py` | 84 | Test | YES (`factory_id=uuid4()`) | Random UUID (traversal check) | PASS (raises `ReportNotFoundError`) |
| `get_report` | `backend/ai-services/reports_generation/tests/test_reports_security.py` | 97 | Test | YES (`factory_id=f1`) | Test UUID `f1` | PASS |
| `get_report` | `backend/ai-services/reports_generation/tests/test_reports_security.py` | 100 | Test | YES (`factory_id=f2`) | Test UUID `f2` | PASS (raises `ReportNotFoundError`) |
| `get_report` | `backend/ai-services/reports_generation/tests/test_reports_security.py` | 135 | Test (intentional omission) | YES, `None` (`factory_id=None`) | Intentional `None` | PASS (raises `ValueError`) |
| `get_report_file_path` | `backend/ai-services/reports_generation/tests/test_reports_security.py` | 141 | Test (intentional omission) | YES, `None` (`factory_id=None`) | Intentional `None` | PASS (raises `ValueError`) |
| `get_report` | `backend/ai-services/reports_generation/tests/test_reports_security.py` | 154 | Test | YES (`factory_id=f2`) | Test UUID `f2` | PASS (raises `ReportNotFoundError`) |
| `get_report_file_path` | `backend/ai-services/reports_generation/tests/test_reports_security.py` | 156 | Test | YES (`factory_id=f2`) | Test UUID `f2` | PASS (raises `ReportNotFoundError`) |
| `get_report` | `backend/ai-services/reports_generation/tests/test_reports_security.py` | 162 | Test | YES (`factory_id=f1`) | Test UUID `f1` | PASS |
| `mock_svc.get_report` | `backend/tests/test_phase42_ai_routers.py` | 310, 327 | Test (mock setup) | N/A (`MagicMock.return_value`) | Mocked service | Mock setup only |
| `mock_svc.get_report_file_path` | `backend/tests/test_phase42_ai_routers.py` | 328 | Test (mock setup) | N/A (`MagicMock.return_value`) | Mocked service | Mock setup only |

---

## 3. Categorization Summary

- **Production call sites:** 3 (`backend/app/api/v1/endpoints/reports.py` lines 110, 136, 142) — **ALL 3 FAIL to pass `factory_id`**.
- **Internal helper calls:** 1 (`report_service.py` line 196) — passes `factory_id=factory_id`.
- **Test call sites:** 13 direct calls in `test_reports_security.py` (11 with valid/cross-tenant UUIDs, 2 intentionally passing `factory_id=None` to verify `ValueError` rejection), plus 3 mock attribute assignments in `backend/tests/test_phase42_ai_routers.py`.
- **Unused definitions / Dynamic references:** None detected by static search.

---

## 4. Final Conclusion

**NO — Every production call site does NOT pass the authenticated `factory_id`.**  
Because `ReportService.get_report()` and `ReportService.get_report_file_path()` now require `factory_id: UUID` with no default value, **all three production call sites in `backend/app/api/v1/endpoints/reports.py` (lines 110, 136, 142) will raise `TypeError` at runtime** until updated by the Backend owner (Seif) to pass `factory_id=user.factory_id`.

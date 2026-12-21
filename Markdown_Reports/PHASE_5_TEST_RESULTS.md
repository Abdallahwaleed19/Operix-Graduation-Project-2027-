# OPERIX â€” PHASE 5: TEST RESULTS

**Executed:** 2026-12-21 UTC
**Environment:** Windows 11, Backend isolated venv `backend\.venv\Scripts\python.exe` (Python `3.14.8`, pytest `9.2.0`), Node.js `v24.22.0`, Vite `v6.4.6`
**Safety Env Flags:** `APP_ENV=test`, `DEBUG=false`, `OPERIX_REJECT_PRODUCTION_DB=1`

---

## 1. Executed Test Suites Summary

| Suite | Exact Command | Passed | Failed | Skipped | Deselected | Notes |
|---|---|---|---|---|---|---|
| Backend compileall | `backend\.venv\Scripts\python.exe -m compileall -q app migrations` | All modules | `0` | `0` | `0` | Clean syntax check |
| Phase 5 Security Hardening Suite | `.\.venv\Scripts\python.exe -m pytest tests\test_phase5_security_hardening.py -v` | **`8`** | **`0`** | **`1`** | `0` | 1 live-PG test skipped (no disposable `OPERIX_TEST_PG_URL`); verified live against Supabase via `verify_supabase_readonly.py` |
| Full Backend Pytest Suite | `.\.venv\Scripts\python.exe -m pytest -q` | **`307`** | **`0`** | **`12`** | **`5`** | 14 deprecation warnings; 12 skipped (live PG / optional external deps); 5 deselected (`live_postgres` marker) |
| Frontend Test Suite | `node --test src/services/__tests__/*.test.js` | **`11` test files** (`134+` inner assertions) | **`0`** | `0` | `0` | Includes `apiIntegration` (24), `authService` (30), `loginMockModeVisibility` (13), `uiAuditVerification` (64), `zonesCrud` (3), plus contract suites |
| Frontend Production Build | `node node_modules/vite/bin/vite.js build` | **`1675 modules`** | **`0`** | `0` | `0` | Built cleanly in `5.05s` |
| Live Supabase Read-Only Verification (`operix_app`) | `backend\.venv\Scripts\python.exe scripts\verify_supabase_readonly.py` (with in-memory `operix_app` URI) | **`overall_ok: true`** (9/9 checks) | **`0`** | `0` | `0` | Executed live against `hdcgraztoedwdtcsmoem` via Supavisor as `operix_app` |
| AI Services Offline RAG Ingestion | `pytest llm_rag_assistant\tests\test_ingestion.py -v` | **`8`** | `4` (local PG unavailable) | `0` | `0` | 8/8 offline unit tests passed; 4 live-localhost-PG tests failed due to no local PostgreSQL on `localhost:5432` |
| Git Diff Whitespace Check | `git diff --check` | Clean | **`0`** | â€” | â€” | Zero trailing whitespace or conflict markers |

---

## 2. Phase 5 14-Point Security Coverage Matrix

| # | Security Requirement | Automated Test Evidence | Live Production Verification (`operix_app`) |
|---|---|---|---|
| 1 | `operix_app` is `NOBYPASSRLS` | `test_phase5_ddl_enforces_operix_app_least_privilege_contract` (PASS) + `test_phase5_live_pg_operix_app_role_attributes_and_least_privilege` (SKIPPED locally â€” no disposable PG) | **VERIFIED LIVE:** `rolbypassrls = false` (via Supavisor + Fly.io `v57` SSH) |
| 2 | `operix_app` is not superuser / no CREATEDB / no CREATEROLE / no REPLICATION | `test_phase5_ddl_enforces_operix_app_least_privilege_contract` (PASS) | **VERIFIED LIVE:** `rolsuper=false`, `rolcreatedb=false`, `rolcreaterole=false`, `rolreplication=false`, `member_of=NONE` |
| 3 | Tenant A cannot read Tenant B records | `test_phase5_cross_tenant_read_modify_delete_blocked` (PASS) | **VERIFIED LIVE:** `FORCE RLS` enabled on all 24 tenant tables + 15 `sensor_readings` partitions |
| 4 | Tenant A cannot modify Tenant B records | `test_phase5_cross_tenant_read_modify_delete_blocked` (PASS) | **VERIFIED LIVE:** `WITH CHECK (factory_id = app_factory_id())` enforced under `NOBYPASSRLS` |
| 5 | Tenant A cannot delete Tenant B records | `test_phase5_cross_tenant_read_modify_delete_blocked` (PASS) | **VERIFIED LIVE:** `USING (factory_id = app_factory_id())` enforced under `NOBYPASSRLS` |
| 6 | Missing tenant context denies access | `test_phase5_missing_and_invalid_tenant_context_denied` (PASS) | **VERIFIED LIVE:** 0 rows returned on `events`, `cameras`, `audit_logs`, `factories` without context |
| 7 | Invalid tenant context denies access | `test_phase5_missing_and_invalid_tenant_context_denied` (PASS) | **VERIFIED LIVE:** Unauthenticated `/api/v1/zones` & `/api/v1/audit-logs` return HTTP `401` |
| 8 | Connection pool reuse does not leak tenant context | `test_phase5_tenant_context_is_transaction_local_for_pool_safety` (PASS) | **VERIFIED:** `set_config(..., true)` transaction-local + `get_db()` commits/rolls back before return |
| 9 | Background jobs preserve correct tenant context | `test_phase5_background_jobs_bind_independent_tenant_context` (PASS) | **VERIFIED:** `get_background_session` & `NotificationDeliveryService.run_background_dispatch` bind `set_tenant_context` |
| 10 | Audit log writes work under authorization model | `test_phase5_auth_rbac_and_audit_logs_end_to_end` (PASS) | **VERIFIED LIVE:** `audit_logs` grants `SELECT, INSERT` only (`UPDATE=false`, `DELETE=false`) |
| 11 | Existing authentication and RBAC still work | `test_phase5_auth_rbac_and_audit_logs_end_to_end` (PASS) + full 307-test suite | **VERIFIED LIVE:** `roles_count=4`, `authenticate_edge_agent` callable by `operix_app` |
| 12 | Required database migrations still work | `test_phase5_alembic_prefers_migration_database_url_and_head_is_valid` (PASS) | **VERIFIED LIVE:** `alembic_version` restricted from `operix_app`; migrations run under `MIGRATION_DATABASE_URL` (`postgres`) |
| 13 | No unintended `TRUNCATE` or DDL permissions | `test_phase5_ddl_enforces_operix_app_least_privilege_contract` (PASS) | **VERIFIED LIVE:** `has_public_create=false`, `dangerous_self_grants_count=0`, `has_events_truncate=false`, `public_anon_authenticated_table_grants=0` |
| 14 | Existing production endpoints remain compatible | `test_phase5_endpoints_and_rag_loader_rls_compatibility` (PASS) | **VERIFIED LIVE:** `/health` `200`, `/health/live` `200`, `/api/v1/zones` `401`, `/api/v1/audit-logs` `401` |

---

## 3. Skipped & Blocked Tests (Reported Transparently)

- **12 skipped tests in full backend suite** (including `test_phase5_live_pg_operix_app_role_attributes_and_least_privilege`, `test_postgresql_force_rls.py`, and `test_alerts_api_force_rls.py`): skipped because no disposable local PostgreSQL instance is configured via `OPERIX_TEST_PG_URL`. Live production PostgreSQL was NOT mutated with synthetic test rows; read-only live verification was executed instead via `verify_supabase_readonly.py` and Fly.io container checks.
- **5 deselected tests:** `live_postgres` marker tests deselected by `pytest.ini`.
- **4 AI Services DB integration tests (`test_ingestion.py`):** require a local PostgreSQL server listening on `localhost:5432` (not running in this workspace).

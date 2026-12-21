# OPERIX — FINAL SECURITY ACCEPTANCE REPORT

**Verified:** 2026-12-21 UTC
**Production Database:** Supabase `hdcgraztoedwdtcsmoem` (PostgreSQL 17)
**Production Backend:** Fly.io `operix-backend` (`https://operix-backend.fly.dev`)
**Disposable PostgreSQL Verification:** Isolated ephemeral PostgreSQL 18 (`operix_app` with `NOBYPASSRLS`)

---

## 1. Security Control Acceptance Matrix

| Security Domain | Requirement | Verification Evidence | Status |
|---|---|---|---|
| Database Least Privilege | Runtime role `operix_app` has `NOBYPASSRLS`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOREPLICATION`, `NOINHERIT`, `member_of = NONE` | Verified live on Supabase `hdcgraztoedwdtcsmoem`, inside Fly.io container via `app.core.database.engine`, and on disposable PG18 | **PASS** |
| Row-Level Security | `ENABLE` and `FORCE ROW LEVEL SECURITY` on all tenant tables & `sensor_readings` partitions | **39 `FORCE RLS` tables** verified live on production Supabase; 19/19 PG18 RLS tests passed | **PASS** |
| Tenant Isolation (Read/Update/Delete) | Factory A cannot read, modify, or delete Factory B records | Verified across Events, Incidents, Alerts, Zones, Notification Targets, Audit Logs, and Reports on real PostgreSQL 18 (`operix_app`) | **PASS** |
| Missing & Invalid Context Fail-Closed | Missing/malformed `app.factory_id` returns 0 rows; `set_tenant_context` raises `TenantAccessDeniedException` when `DEBUG=false` | Verified live on Supabase (`events=0, cameras=0, audit_logs=0, factories=0` without context) + automated tests | **PASS** |
| Connection Pool Isolation | Transaction-local `set_config(..., true)` cleared on `COMMIT`/`ROLLBACK` | Verified in `test_pg_rls_cross_factory_isolation_and_no_context_leak` (PG18) and `test_phase5_tenant_context_is_transaction_local_for_pool_safety` | **PASS** |
| Public API / PostgREST Lockdown | Zero `PUBLIC`, `anon`, or `authenticated` table/function privileges in `public` | Verified live on Supabase: `public_anon_auth_grants = 0`, `postgres` default ACLs cleaned | **PASS** |
| Dangerous Privileges Absent | Zero `TRUNCATE`, `REFERENCES`, `TRIGGER`, `CREATE` on `public`, and zero `alembic_version` access for `operix_app` | Verified live on Supabase (`has_public_create=false`, `events_truncate=false`, `alembic_select=false`) and disposable PG18 | **PASS** |
| Migration Role Separation | Alembic prefers `MIGRATION_DATABASE_URL` (`postgres`) over runtime `DATABASE_URL` (`operix_app`) | Verified in `backend/migrations/env.py` and executed live during disposable PG18 `alembic upgrade head` | **PASS** |
| Authentication & Password Security | bcrypt (12 rounds, 72-byte check), HS256 JWT with separate `WS_TICKET_KEY`, opaque SHA-256 refresh tokens with replay revocation & logout | Verified across `test_auth_endpoints.py`, `test_stage2_security_remediation.py`, `test_final_e2e_graduation_scenario.py` (PG18) | **PASS** |
| RBAC Enforcement | Role checks on Zones, Rules, Users, Factory Settings, Notification Targets, Audit Logs, Reports, Evidence, AI sensitive data | Verified viewer=403, admin=200/201 across all protected routes | **PASS** |
| Edge Agent Auth & Log Hygiene | `SECURITY DEFINER` `public.authenticate_edge_agent(uuid, varchar)` executable only by `postgres`/`service_role`/`operix_app`; logger redacts URL credentials in `msg` & `args`, `opx_edge_*` keys, and `Bearer` tokens | Verified live on Supabase + PG18 + `test_credential_redacting_filter_masks_args_and_tokens` | **PASS** |
| Secret Hygiene | Zero hardcoded API keys, DB passwords, JWT secrets, recovery codes, or `.env` files in Git | Verified via staged diff regex scan + `.gitignore` audit | **PASS** |

---

## 2. Critical Security Fixes Validated in This Final Phase

1. **7 Post-Commit ORM Expiration Fixes Under `NOBYPASSRLS` (`factories.py`, `incidents.py`, `zone_service.py`):** Ensured ORM serialization and `db.refresh()` occur strictly *before* `db.commit()` while transaction-local `app.factory_id` is active — preserving strict `NOBYPASSRLS` without ever weakening RLS.
2. **Edge Agent Log Credential Redaction (`EdgeAgent/app/logging/logger.py`):** Closed log-argument redaction gap so RTSP passwords in `logger.info("%s", url)` and `opx_edge_*`/`Bearer` tokens can never leak into Edge Agent logs.
3. **Protected Download Token Refresh (`Frontend/src/services/apiClient.js`):** Added 401 refresh-token rotation and timeout protection to `downloadBlob()`.

---

## 3. Security Acceptance Conclusion

**No unresolved critical or high security vulnerabilities remain.** Production database isolation is enforced at the PostgreSQL engine layer via `operix_app` (`NOBYPASSRLS`) and `FORCE ROW LEVEL SECURITY` and has been independently verified against both production Supabase (read-only) and an isolated disposable PostgreSQL 18 cluster (full read/write cross-tenant tests).

# Operix — Database Compatibility & Alembic Migration Report

**Date:** 2026-12-21  
**Target Engine:** PostgreSQL 16+ (Verified locally on PostgreSQL 19.0; SQLite test dialect compatibility documented below).

---

## 1. Classification Summary

| Check / Capability | Status | Evidence |
| :--- | :--- | :--- |
| Full Alembic Chain `0000` -> `0004` on Clean PostgreSQL 19.0 (`FORCE RLS`) | **Implemented & Tested (Passed)** | `run_pg_tests.py` initialized clean PG 19 cluster, ran `alembic upgrade head`, verified `operix_app` (`NOSUPERUSER NOBYPASSRLS`) across **9/9 tests**. |
| Offline SQL DDL Generation (`alembic upgrade head --sql`) | **Implemented & Tested (Passed)** | Fixed `0000` & `0004` offline `context.is_offline_mode()` branches; command exited `0`, emitting `33` `CREATE TABLE` and `7` `FORCE ROW LEVEL SECURITY` statements. |
| Browser E2E Under PG 19 + Alembic + `FORCE RLS` | **Implemented & Tested (Passed)** | `scratch/e2e_orchestrator.py` passed **7/7 scenarios** (`TC-B01`..`TC-B07`) against clean PG 19 database. |
| SQLAlchemy `Incident` mapper relationship overlap fix | **Implemented & Tested (Passed)** | `backend/app/models/incidents.py` added `overlaps="reviewer"` / `overlaps="resolver"` clearing SQLAlchemy mapper warnings. |
| `pgvector` Extension Optional Fallback | **Implemented & Tested (Passed)** | `0004_ai_rag_and_reconciliation.py` detects `pgvector` availability; PG 19 without `pgvector` falls back cleanly while storing `TEXT` JSON embeddings via `HybridRAGService`. |
| Production Neon Database State & Migration Application | **Not Tested / Requires Manual Approval** | Production Neon database was never touched per strict safety rules; `alembic current` must be checked before any manual production rollout. |

---

## 2. Key Migration Chain & Tenant Policies

- **`0000_core_mvp_baseline.py`**: Provisioned core multi-tenant tables, enums, indexes, RLS policies, and canonical role seeds.
- **`0001_smart_camera_edge_ai.py`**: Added Edge Agent, discovery sessions, discovered cameras, and AI metadata columns.
- **`0002_edge_rls_auth_fn.py`**: Enabled `FORCE ROW LEVEL SECURITY` on edge/discovery tables and created `SECURITY DEFINER` authentication lookup function for `operix_edge_auth`.
- **`0003_edge_pairing_requests.py`**: Added `edge_pairing_requests` with tenant RLS for zero-config Edge Agent auto-pairing.
- **`0004_ai_rag_and_reconciliation.py`**: Reconciled `ai_documents`, `ai_document_chunks`, `ai_conversations`, `ai_messages`, `ai_action_logs`, `sensor_readings` default partition, and conditional `pgvector` extension.

## 3. SQLite Test Dialect vs PostgreSQL Production Fidelity

Isolated unit tests (`backend/tests/conftest.py` and test fixtures) compile PostgreSQL column types (`UUID`, `JSONB`, `CITEXT`, `ARRAY`) to SQLite equivalents and shim `num_nonnulls`, `jsonb_typeof`, `jsonb_array_length`. Because SQLite does **not** enforce PostgreSQL `FORCE RLS`, tenant isolation claims rest specifically on our **9/9 PostgreSQL 19 `FORCE RLS`** suite and **7/7 Playwright PG 19** suite rather than SQLite tests alone.

# Operix Database & Multi-Tenant RLS Guide

## Engine & Security Model

- **Target Database:** PostgreSQL 16+ (verified locally on PostgreSQL 19.0; production hosted on Supabase Managed PostgreSQL).
- **Driver:** SQLAlchemy 2.x with `psycopg` v3 (`postgresql+psycopg://...`).
- **Application DB Role:** Must connect as a non-superuser role **without `BYPASSRLS`** (e.g., `operix_app`) so Row-Level Security policies are enforced on every query, even for table owners (`FORCE ROW LEVEL SECURITY`).
- **Edge Auth DB Role:** Dedicated `operix_edge_auth` role invokes `SECURITY DEFINER` authentication lookup functions across edge agent credentials without exposing tenant rows directly.

---

## Production Database Safety Guard

In [`backend/app/core/database.py`](backend/app/core/database.py), `normalize_database_url()` + `validate_production_database_url()` enforce Supabase/PgBouncer compatibility (`sslmode=require`, `prepare_threshold=None`, `pool_recycle=300`) and unconditional startup rejection when `APP_ENV=production` (never bypassed by `OPERIX_REJECT_PRODUCTION_DB`):
- Rejects empty DSNs.
- Rejects `sqlite://` URLs.
- Rejects default localhost development DSNs (`localhost` / `127.0.0.1`).

---

## Alembic Migration History

Located under `backend/migrations/versions/`:

| Revision | Down Revision | Summary |
| :--- | :--- | :--- |
| `0000_core_mvp_baseline` | `None` | Core multi-tenant tables (`factories`, `users`, `roles`, `permissions`, `factory_memberships`, `departments`, `monitoring_zones`, `cameras`, `sensors`, `safety_rules`, `events`, `incidents`, `alerts`, `alert_deliveries`, `evidence_files`, `audit_logs`, `sensor_readings` partitioned), indexes, RBAC role seeds (`viewer`..`factory_admin`), and RLS policies. |
| `0001_smart_camera_edge_ai` | `0000_core_mvp_baseline` | Edge Agents (`edge_agents`), camera discovery sessions (`camera_discovery_sessions`, `discovered_cameras`), and AI camera/event metadata columns. |
| `0002_edge_rls_auth_fn` | `0001_smart_camera_edge_ai` | Enables `FORCE ROW LEVEL SECURITY` on edge/discovery tables and provisions `SECURITY DEFINER` helper `fn_authenticate_edge_agent` / role grants. |
| `0003_edge_pairing_requests` | `0002_edge_rls_auth_fn` | Adds `edge_pairing_requests` table and RLS policy for zero-config Edge Agent auto-pairing (`OPX-...`). |
| `0004_ai_rag_and_reconciliation` | `0003_edge_pairing_requests` | Reconciles AI/RAG tables (`ai_documents`, `ai_document_chunks`, `ai_conversations`, `ai_messages`, `ai_audit_logs`), conditional `pgvector` extension, and `sensor_readings` default partition. |
| `0005_fix_discovered_camera_fk` | `0004_ai_rag_and_reconciliation` | Updates `fk_discovered_matched_camera` on `discovered_cameras` to `ON DELETE SET NULL (matched_camera_id)` so deleting matched cameras never nullifies `factory_id`. |

Verified offline SQL rendering (`alembic upgrade head --sql`): exits `0`, produces `676` lines cleanly (`0000` through `0005`). Also verified `DataBase/DDL/Operix_Supabase_Setup.sql` against isolated PG 19.0 (`29` ORM tables present / `44` total tables including `sensor_readings` partitions; requires `pgvector` extension installed natively as on Supabase).

---

## Transaction-Local Tenant Context (`FORCE RLS`)

- `set_tenant_context(db, factory_id=..., user_id=...)` sets PostgreSQL transaction-local settings (`set_config('app.factory_id', ..., true)` / `is_local=true`).
- Because `is_local=true` resets automatically on `COMMIT` or `ROLLBACK`:
  - `get_tenant_db` in [`backend/app/api/deps.py`](backend/app/api/deps.py) derives `factory_id` and `user_id` directly from the authenticated `AuthenticatedUser` token context (preventing `X-Factory-Id` header omission from silently falling back to `DEFAULT_FACTORY_ID`).
  - `EventService` and `auth.py` (`/register`) explicitly re-establish `set_tenant_context` before reads/writes inside the active transaction, and session teardown runs `reset_tenant_context` to avoid pooled connection context leakage.
- Verified on PostgreSQL 19.0 under `operix_app` (`NOSUPERUSER NOBYPASSRLS`) across 10 integration tests (`backend/tests/test_postgresql_force_rls.py`, `backend/tests/test_alerts_api_force_rls.py`, `backend/tests/test_phase_4_2_e2e.py`), including matched camera deletion with `discovered_cameras`.

---

## Production Schema Status & Known Nuances

- **Supabase Production DB:** **NOT VERIFIED LIVE** in this audit/remediation session due to strict read-only/no-production-access safety rules. See `SUPABASE_SETUP.md` for verifying `alembic_version`, `NOBYPASSRLS` role privileges, and applying the non-destructive `fk_discovered_matched_camera` SQL update on pre-`0005` Supabase databases.
- **ORM / Migration Minor Differences (Documented in `OPERIX_DATABASE_COMPATIBILITY_REPORT.md`):**
  - `pgvector` extension is optional at runtime (`0004_ai_rag_and_reconciliation` detects availability; fallback stores `TEXT` JSON embeddings when `pgvector` is absent, while `HybridRAGService` indexes/queries chunks safely across PostgreSQL/SQLite).
  - SQLite unit tests register deterministic shims (`num_nonnulls`, `jsonb_typeof`, `jsonb_array_length`) via SQLAlchemy dialect listeners for CI portability; always validate production isolation against PostgreSQL 16+/19 with `FORCE RLS`.

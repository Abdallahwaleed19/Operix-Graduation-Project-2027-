# Operix Supabase PostgreSQL Setup Guide

## Architecture & Connection Compatibility

Operix runs on **Supabase Managed PostgreSQL** (`postgresql+psycopg://...`) with Row-Level Security (`FORCE ROW LEVEL SECURITY`) across all tenant-scoped tables.

### Database Driver & Pooler Handling (`backend/app/core/database.py`)
`normalize_database_url()` and `_build_postgres_connect_args()` handle Supabase direct and PgBouncer pooled connections automatically:
- Normalizes `postgres://` and `postgresql://` URIs to `postgresql+psycopg://`.
- Strips query params incompatible with direct libpq/psycopg or enforces `sslmode=require` for Supabase / non-local hosts.
- Disables psycopg server-side prepared statements (`prepare_threshold=None`) when using PgBouncer transaction poolers (port `6543` / `pooler.supabase.com`) to prevent `DuplicatePreparedStatement` errors.
- Configures `pool_recycle=300` and `pool_pre_ping=True` (`pool_size` / `max_overflow` driven by `backend/fly.toml` and `Settings`).

---

## Schema Initialization Options

### Option A — Complete SQL Setup (`DataBase/DDL/Operix_Supabase_Setup.sql`)
Run `DataBase/DDL/Operix_Supabase_Setup.sql` once in a clean Supabase SQL Editor / `psql` session as project owner. It creates:
- `citext` and `vector` (`pgvector`) extensions.
- Core enums, tenant/auth tables, operational tables, incidents/events/alerts, Edge Agent discovery & pairing tables, `ai_conversations`, `ai_messages`, `ai_documents`, `ai_document_chunks` (`vector(1536)`), and `ai_audit_logs`.
- Helper functions (`app_factory_id()`, `app_user_id()`, `authenticate_edge_agent(...) SECURITY DEFINER`).
- RLS + `FORCE ROW LEVEL SECURITY` policies and initial role/permission/default factory seeds.

### Option B — Alembic Migrations (`backend/migrations/`)
Apply sequential migrations `0000` through `0006`:
```powershell
cd backend
python -m alembic upgrade head
```

---

## Required Non-Destructive SQL Fix on Pre-Existing Supabase Instances

During isolated PostgreSQL 19 verification (`verify_supabase_ddl.py`), composite foreign key `fk_discovered_matched_camera` on `discovered_cameras` originally declared `ON DELETE SET NULL` instead of column-scoped `ON DELETE SET NULL (matched_camera_id)`. Deleting a matched `cameras` row would attempt to set `factory_id = NULL`, violating the `NOT NULL` constraint.

If your Supabase database was provisioned before migration `0005_fix_discovered_camera_fk`, run this non-destructive adjustment as the database owner in Supabase SQL Editor (without dropping any data):
```sql
ALTER TABLE discovered_cameras
    DROP CONSTRAINT IF EXISTS fk_discovered_matched_camera;
ALTER TABLE discovered_cameras
    ADD CONSTRAINT fk_discovered_matched_camera
    FOREIGN KEY (factory_id, matched_camera_id)
    REFERENCES cameras (factory_id, id)
    ON DELETE SET NULL (matched_camera_id);
```

---

## Strictly Read-Only Verification (`scripts/verify_supabase_readonly.py`)

Before promoting schema changes, inspect any Supabase or PostgreSQL target in explicit `SET TRANSACTION READ ONLY` mode (zero writes/mutations):
```powershell
$env:DATABASE_URL="postgresql://operix_app:<password>@db.<project-ref>.supabase.co:5432/postgres?sslmode=require"
python scripts/verify_supabase_readonly.py
```
This script verifies:
1. Runtime role (`rolsuper = false` and `rolbypassrls = false`).
2. Schema parity against all `30` SQLAlchemy ORM tables.
3. Applied `alembic_version` (`0006_alerts_lifecycle_audit` after owner approval; `0005_fix_discovered_camera_fk` prior to 0006).
4. Required PostgreSQL extensions (`citext` and `vector`).
5. `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY` and policies across all `22` tenant tables (including `audit_logs`).
6. Helper functions (`app_factory_id`, `app_user_id`, `authenticate_edge_agent`).
7. Read-only zero-leak tenant isolation when `app.factory_id` is unset.
8. `fk_discovered_matched_camera` definition (`ON DELETE SET NULL (matched_camera_id)`).

---

## Security & Role Checklist

1. **Application DB Role (`DATABASE_URL`):** Connect with a restricted role **without `SUPERUSER` or `BYPASSRLS`** (e.g., `operix_app`) rather than the `postgres` owner role so `FORCE ROW LEVEL SECURITY` applies on every API query.
2. **Production Validation (`APP_ENV=production`):** Empty DSNs, `sqlite://`, `localhost`/`127.0.0.1`, and `operix_db` defaults are rejected at startup (`validate_production_database_url()` + `reject_operix_db()`).
3. **Never Commit Credentials:** Never store real Supabase hostnames, pooler URLs, or passwords in `.env.example`, Git, or documentation.

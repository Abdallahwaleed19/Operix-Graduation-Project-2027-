"""
scripts/verify_supabase_readonly.py
Strictly READ-ONLY Supabase / PostgreSQL verification script for Operix.

Safety guarantees:
  - Uses explicit PostgreSQL READ ONLY transaction mode (`SET TRANSACTION READ ONLY`).
  - Executes SELECT queries against catalog & system metadata only.
  - Never modifies tables, extensions, roles, policies, migrations, or data.
  - Never prints passwords or full connection strings.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any, Dict, List
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from sqlalchemy import create_engine, text

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.models  # noqa: F401, E402
from app.models.base import Base  # noqa: E402


def normalize_database_url(raw: str) -> str:
    url = raw.strip()
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    elif url.startswith("postgresql+psycopg2://"):
        url = "postgresql+psycopg://" + url[len("postgresql+psycopg2://") :]
    elif url.startswith("postgresql+asyncpg://"):
        url = "postgresql+psycopg://" + url[len("postgresql+asyncpg://") :]

    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    is_local = host in ("", "localhost", "127.0.0.1", "::1")
    query_items = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True) if k.lower() != "pgbouncer"]
    if not is_local and not any(k.lower() == "sslmode" for k, _ in query_items):
        query_items.append(("sslmode", "require"))
    return urlunparse(parsed._replace(query=urlencode(query_items)))


def _build_postgres_connect_args(url: str) -> Dict[str, Any]:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    args: Dict[str, Any] = {"connect_timeout": 10, "prepare_threshold": None}
    if host not in ("", "localhost", "127.0.0.1", "::1"):
        args["sslmode"] = "require"
    return args

REQUIRED_RLS_TABLES = (
    "departments",
    "cameras",
    "sensors",
    "monitoring_zones",
    "safety_rules",
    "unobserved_gaps",
    "sensor_readings",
    "incidents",
    "events",
    "evidence_files",
    "alerts",
    "notification_targets",
    "alert_deliveries",
    "edge_agents",
    "camera_discovery_sessions",
    "discovered_cameras",
    "ai_conversations",
    "ai_messages",
    "ai_documents",
    "ai_document_chunks",
    "ai_audit_logs",
    "audit_logs",
)


def _redact_url(raw: str) -> str:
    parsed = urlparse(raw)
    host = parsed.hostname or "<unknown-host>"
    port = f":{parsed.port}" if parsed.port else ""
    db = parsed.path or ""
    return f"{parsed.scheme}://{parsed.username or '<user>'}:***@{host}{port}{db}"


def inspect_readonly(raw_url: str, *, require_vector: bool = True) -> Dict[str, Any]:
    if not raw_url:
        raise ValueError("Database URL is required via --url or DATABASE_URL environment variable.")
    norm_url = normalize_database_url(raw_url)
    if not norm_url.startswith("postgresql"):
        raise ValueError("verify_supabase_readonly.py only inspects PostgreSQL / Supabase targets.")

    engine = create_engine(
        norm_url,
        connect_args=_build_postgres_connect_args(norm_url),
        pool_pre_ping=True,
    )
    report: Dict[str, Any] = {
        "target": _redact_url(norm_url),
        "checks": {},
        "overall_ok": True,
    }
    try:
        with engine.connect() as conn:
            conn.execute(text("BEGIN TRANSACTION READ ONLY"))

            # 1. Runtime database role check
            role_row = conn.execute(
                text(
                    "SELECT current_user AS role_name, rolsuper, rolbypassrls "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            ).mappings().one()
            rls_safe_role = (not bool(role_row["rolsuper"])) and (not bool(role_row["rolbypassrls"]))
            report["checks"]["runtime_role"] = {
                "current_user": role_row["role_name"],
                "rolsuper": bool(role_row["rolsuper"]),
                "rolbypassrls": bool(role_row["rolbypassrls"]),
                "enforces_rls": rls_safe_role,
                "ok": rls_safe_role,
            }
            if not rls_safe_role:
                report["overall_ok"] = False

            # 2. Schema tables vs ORM metadata
            orm_tables = set(Base.metadata.tables.keys())
            pg_tables = {
                r[0]
                for r in conn.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
                ).fetchall()
            }
            missing_tables = sorted(orm_tables - pg_tables)
            report["checks"]["schema_tables"] = {
                "orm_table_count": len(orm_tables),
                "public_pg_table_count": len(pg_tables),
                "missing_tables": missing_tables,
                "ok": len(missing_tables) == 0,
            }
            if missing_tables:
                report["overall_ok"] = False

            # 3. Alembic revision (if alembic_version exists and role has SELECT)
            has_alembic = "alembic_version" in pg_tables
            alembic_rev = None
            alembic_restricted = False
            if has_alembic:
                try:
                    conn.execute(text("SAVEPOINT sp_alembic_check"))
                    alembic_rev = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar_one_or_none()
                    conn.execute(text("RELEASE SAVEPOINT sp_alembic_check"))
                except Exception:
                    conn.execute(text("ROLLBACK TO SAVEPOINT sp_alembic_check"))
                    alembic_restricted = True
            report["checks"]["alembic_revision"] = {
                "alembic_table_present": has_alembic,
                "alembic_version_restricted_for_app_role": alembic_restricted,
                "version_num": alembic_rev,
                "at_head_0005": alembic_rev == "0005_fix_discovered_camera_fk",
                "at_head_0006": alembic_rev == "0006_alerts_lifecycle_audit",
            }

            # 3b. Least-privilege audit (no TRUNCATE, no public CREATE, no anon/authenticated table grants)
            has_public_create = bool(
                conn.execute(text("SELECT has_schema_privilege(current_user, 'public', 'CREATE')")).scalar_one()
            )
            dangerous_self_grants = int(
                conn.execute(
                    text(
                        "SELECT count(*) FROM information_schema.role_table_grants "
                        "WHERE table_schema = 'public' AND grantee = current_user "
                        "AND privilege_type IN ('TRUNCATE', 'REFERENCES', 'TRIGGER')"
                    )
                ).scalar_one()
            )
            public_anon_auth_grants = int(
                conn.execute(
                    text(
                        "SELECT count(*) FROM information_schema.role_table_grants "
                        "WHERE table_schema = 'public' AND grantee IN ('PUBLIC', 'anon', 'authenticated')"
                    )
                ).scalar_one()
            )
            least_priv_ok = (not has_public_create) and (dangerous_self_grants == 0) and (public_anon_auth_grants == 0)
            report["checks"]["least_privilege"] = {
                "has_public_create": has_public_create,
                "dangerous_self_grants_count": dangerous_self_grants,
                "public_anon_authenticated_table_grants": public_anon_auth_grants,
                "ok": least_priv_ok,
            }
            if not least_priv_ok:
                report["overall_ok"] = False

            # 4. Required extensions (citext, vector)
            exts = {
                r[0]: r[1]
                for r in conn.execute(
                    text("SELECT extname, extversion FROM pg_extension WHERE extname IN ('citext', 'vector')")
                ).fetchall()
            }
            ext_ok = ("citext" in exts) and (("vector" in exts) if require_vector else True)
            report["checks"]["extensions"] = {
                "installed": exts,
                "citext_installed": "citext" in exts,
                "vector_installed": "vector" in exts,
                "ok": ext_ok,
            }
            if not ext_ok:
                report["overall_ok"] = False

            # 5. FORCE RLS + tenant policies across required tables
            rls_issues: List[str] = []
            rls_details: Dict[str, Dict[str, Any]] = {}
            for tbl in REQUIRED_RLS_TABLES:
                cls_row = conn.execute(
                    text("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = :t AND relnamespace = 'public'::regnamespace"),
                    {"t": tbl},
                ).mappings().first()
                policies = [
                    r[0]
                    for r in conn.execute(
                        text("SELECT policyname FROM pg_policies WHERE schemaname = 'public' AND tablename = :t"),
                        {"t": tbl},
                    ).fetchall()
                ]
                enabled = bool(cls_row and cls_row["relrowsecurity"])
                forced = bool(cls_row and cls_row["relforcerowsecurity"])
                rls_details[tbl] = {"rls": enabled, "force_rls": forced, "policies": policies}
                if not (enabled and forced and policies):
                    rls_issues.append(tbl)
            report["checks"]["force_rls"] = {
                "checked_tables": len(REQUIRED_RLS_TABLES),
                "issues": rls_issues,
                "ok": len(rls_issues) == 0,
            }
            if rls_issues:
                report["overall_ok"] = False

            # 6. Helper functions (`app_factory_id`, `app_user_id`)
            fns = {
                r[0]
                for r in conn.execute(
                    text(
                        "SELECT proname FROM pg_proc "
                        "WHERE pronamespace = 'public'::regnamespace "
                        "AND proname IN ('app_factory_id', 'app_user_id', 'authenticate_edge_agent', 'fn_authenticate_edge_agent')"
                    )
                ).fetchall()
            }
            report["checks"]["rls_functions"] = {
                "present": sorted(fns),
                "ok": {"app_factory_id", "app_user_id"}.issubset(fns),
            }
            if not report["checks"]["rls_functions"]["ok"]:
                report["overall_ok"] = False

            # 7. Tenant isolation live read-only sanity (no app.factory_id -> 0 rows visible when role enforces RLS)
            ctx_val = conn.execute(text("SELECT current_setting('app.factory_id', true)")).scalar()
            visible_events_no_ctx = conn.execute(text("SELECT count(*) FROM events")).scalar_one()
            visible_cameras_no_ctx = conn.execute(text("SELECT count(*) FROM cameras")).scalar_one()
            iso_ok = (ctx_val in (None, "")) and (not rls_safe_role or (visible_events_no_ctx == 0 and visible_cameras_no_ctx == 0))
            report["checks"]["tenant_isolation_no_context"] = {
                "app_factory_id_setting": ctx_val,
                "visible_events_without_context": int(visible_events_no_ctx),
                "visible_cameras_without_context": int(visible_cameras_no_ctx),
                "ok": iso_ok and rls_safe_role,
            }
            if not report["checks"]["tenant_isolation_no_context"]["ok"]:
                report["overall_ok"] = False

            # 8. Migration 0005 / fk_discovered_matched_camera ON DELETE SET NULL (matched_camera_id) check
            fk_row = conn.execute(
                text(
                    "SELECT conname, pg_get_constraintdef(oid) AS condef "
                    "FROM pg_constraint "
                    "WHERE conrelid = 'public.discovered_cameras'::regclass "
                    "AND conname = 'fk_discovered_matched_camera'"
                )
            ).mappings().first()
            condef = fk_row["condef"] if fk_row else None
            fk_ok = bool(condef and "ON DELETE SET NULL (matched_camera_id)" in condef)
            report["checks"]["discovered_cameras_fk_0005"] = {
                "constraint_name": fk_row["conname"] if fk_row else None,
                "definition": condef,
                "ok": fk_ok,
            }
            if not fk_ok:
                report["overall_ok"] = False

            conn.rollback()
    finally:
        engine.dispose()

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Strictly read-only Supabase/PostgreSQL readiness audit for Operix.")
    parser.add_argument("--url", default="", help="Target PostgreSQL connection URI (defaults to $env:DATABASE_URL)")
    parser.add_argument("--allow-missing-vector", action="store_true", help="Do not fail if local PG lacks pgvector extension.")
    args = parser.parse_args()

    raw_url = args.url.strip() or os.environ.get("DATABASE_URL", "").strip()
    report = inspect_readonly(raw_url, require_vector=not args.allow_missing_vector)
    print(json.dumps(report, indent=2))
    return 0 if report["overall_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

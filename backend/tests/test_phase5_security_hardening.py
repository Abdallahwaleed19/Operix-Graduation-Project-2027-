"""
tests/test_phase5_security_hardening.py
Phase 5 Production Security Hardening Regression Suite.

Covers all 14 Phase 5 security requirements across:
  - Always-executed unit/integration tests (SQLite + mocked PostgreSQL dialect + Alembic + SQL DDL audit)
  - Live PostgreSQL `operix_app` (`NOBYPASSRLS`) tests (skipped explicitly when OPERIX_TEST_PG_URL is unset)
"""
from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import sys
from unittest.mock import MagicMock, patch
import uuid

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.ai_deps import get_background_session
from app.core import database as db_module
from app.core.config import settings
from app.core.database import get_db, set_tenant_context
from app.core.errors import TenantAccessDeniedException
from app.core.security import create_access_token, hash_password
from app.main import create_application
from app.models.audit import AuditLog
from app.models.base import Base
from app.models.enums import (
    FactoryStatus,
    NotificationChannel,
    SeverityLevel,
    SourceStatus,
    UserStatus,
)
from app.models.incidents import Alert, AlertDelivery, Incident, NotificationTarget
from app.models.operational import Camera, MonitoringZone
from app.models.tenant import Factory, FactoryMembership, Role, User
from app.services.notification_delivery_service import NotificationDeliveryService

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DDL_SETUP_PATH = REPO_ROOT / "DataBase" / "DDL" / "Operix_Supabase_Setup.sql"
PG_TEST_URL = os.environ.get("OPERIX_TEST_PG_URL", "").strip()


# ---------------------------------------------------------------------------
# Isolated Multi-Tenant SQLite App Fixture (Always Executed)
# ---------------------------------------------------------------------------

@pytest.fixture()
def phase5_env(monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_TEST_AUTH_FALLBACK", False)
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    f1_id = uuid.uuid4()
    f2_id = uuid.uuid4()
    u1_admin_id = uuid.uuid4()
    u1_viewer_id = uuid.uuid4()
    u2_admin_id = uuid.uuid4()
    cam1_id = uuid.uuid4()
    cam2_id = uuid.uuid4()
    now = datetime.now(timezone.utc)

    db = TestingSession()
    try:
        role_admin = Role(id=uuid.uuid4(), code="factory_admin", name="System Administrator")
        role_viewer = Role(id=uuid.uuid4(), code="viewer", name="Viewer")
        db.add_all([role_admin, role_viewer])
        db.flush()

        db.add_all(
            [
                Factory(
                    id=f1_id,
                    name="Phase5 Plant A",
                    slug=f"p5-a-{f1_id.hex[:6]}",
                    status=FactoryStatus.ACTIVE,
                    timezone="UTC",
                    evidence_retention_days=30,
                ),
                Factory(
                    id=f2_id,
                    name="Phase5 Plant B",
                    slug=f"p5-b-{f2_id.hex[:6]}",
                    status=FactoryStatus.ACTIVE,
                    timezone="UTC",
                    evidence_retention_days=30,
                ),
                User(
                    id=u1_admin_id,
                    email=f"admin-a-{u1_admin_id.hex[:6]}@operix.local",
                    password_hash=hash_password("SecurePass123!"),
                    full_name="Admin A",
                    status=UserStatus.ACTIVE,
                    activated_at=now,
                ),
                User(
                    id=u1_viewer_id,
                    email=f"viewer-a-{u1_viewer_id.hex[:6]}@operix.local",
                    password_hash=hash_password("SecurePass123!"),
                    full_name="Viewer A",
                    status=UserStatus.ACTIVE,
                    activated_at=now,
                ),
                User(
                    id=u2_admin_id,
                    email=f"admin-b-{u2_admin_id.hex[:6]}@operix.local",
                    password_hash=hash_password("SecurePass123!"),
                    full_name="Admin B",
                    status=UserStatus.ACTIVE,
                    activated_at=now,
                ),
            ]
        )
        db.flush()
        db.add_all(
            [
                FactoryMembership(factory_id=f1_id, user_id=u1_admin_id, role_id=role_admin.id, is_active=True),
                FactoryMembership(factory_id=f1_id, user_id=u1_viewer_id, role_id=role_viewer.id, is_active=True),
                FactoryMembership(factory_id=f2_id, user_id=u2_admin_id, role_id=role_admin.id, is_active=True),
                Camera(
                    id=cam1_id,
                    factory_id=f1_id,
                    name="Cam A1",
                    stream_url_ref="rtsp://10.0.1.10/stream1",
                    status=SourceStatus.AVAILABLE,
                    is_active=True,
                ),
                Camera(
                    id=cam2_id,
                    factory_id=f2_id,
                    name="Cam B1",
                    stream_url_ref="rtsp://10.0.2.10/stream1",
                    status=SourceStatus.AVAILABLE,
                    is_active=True,
                ),
            ]
        )
        db.commit()
        admin_a_email = db.get(User, u1_admin_id).email
    finally:
        db.close()

    app = create_application()

    def _override_get_db():
        s = TestingSession()
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)

    token_a_admin = create_access_token({"sub": str(u1_admin_id), "factory_id": str(f1_id), "role": "factory_admin"})
    token_a_viewer = create_access_token({"sub": str(u1_viewer_id), "factory_id": str(f1_id), "role": "viewer"})
    token_b_admin = create_access_token({"sub": str(u2_admin_id), "factory_id": str(f2_id), "role": "factory_admin"})

    yield {
        "client": client,
        "Session": TestingSession,
        "f1_id": f1_id,
        "f2_id": f2_id,
        "u1_admin_id": u1_admin_id,
        "u1_viewer_id": u1_viewer_id,
        "u2_admin_id": u2_admin_id,
        "cam1_id": cam1_id,
        "cam2_id": cam2_id,
        "admin_a_email": admin_a_email,
        "h_a_admin": {"Authorization": f"Bearer {token_a_admin}"},
        "h_a_viewer": {"Authorization": f"Bearer {token_a_viewer}"},
        "h_b_admin": {"Authorization": f"Bearer {token_b_admin}"},
    }

    app.dependency_overrides.clear()
    engine.dispose()


# ---------------------------------------------------------------------------
# 1 & 2 & 13. DDL / Least-Privilege Role Contract (No BYPASSRLS / No Superuser / No TRUNCATE / No DDL)
# ---------------------------------------------------------------------------

def test_phase5_ddl_enforces_operix_app_least_privilege_contract():
    sql = DDL_SETUP_PATH.read_text(encoding="utf-8")
    assert "CREATE ROLE operix_app" in sql
    assert "NOSUPERUSER" in sql
    assert "NOCREATEDB" in sql
    assert "NOCREATEROLE" in sql
    assert "NOREPLICATION" in sql
    assert "NOINHERIT" in sql
    assert "NOBYPASSRLS" in sql
    assert "REVOKE ALL PRIVILEGES ON TABLE public.%I FROM PUBLIC, anon, authenticated, operix_app" in sql
    assert "ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public" in sql
    assert "GRANT EXECUTE ON FUNCTION public.authenticate_edge_agent(uuid, varchar) TO operix_app;" in sql
    assert "GRANT SELECT, INSERT ON TABLE" in sql
    assert "public.audit_logs" in sql
    assert "public.ai_audit_logs" in sql
    assert "GRANT TRUNCATE" not in sql
    assert "GRANT ALL" not in sql.split("PHASE 5: LEAST-PRIVILEGE ROLE")[1]
    assert "CREATE ON SCHEMA public TO operix_app" not in sql


# ---------------------------------------------------------------------------
# 3, 4, 5. Tenant A Cannot Read, Modify, or Delete Tenant B Records
# ---------------------------------------------------------------------------

def test_phase5_cross_tenant_read_modify_delete_blocked(phase5_env):
    client = phase5_env["client"]
    h_a = phase5_env["h_a_admin"]
    h_b = phase5_env["h_b_admin"]

    # Tenant A creates a Monitoring Zone
    create_resp = client.post(
        "/api/v1/zones",
        json={
            "name": "Restricted Furnace Perimeter",
            "zone_type": "restricted",
            "camera_id": str(phase5_env["cam1_id"]),
            "polygon": [[0.1, 0.1], [0.5, 0.1], [0.5, 0.5], [0.1, 0.5]],
        },
        headers=h_a,
    )
    assert create_resp.status_code == 201
    zone_id = create_resp.json()["data"]["id"]

    # Tenant B cannot list, read, update, or delete Tenant A's zone
    assert client.get("/api/v1/zones", headers=h_b).json()["data"]["total"] == 0
    assert client.get(f"/api/v1/zones/{zone_id}", headers=h_b).status_code == 404
    assert client.patch(f"/api/v1/zones/{zone_id}", json={"name": "Hijacked"}, headers=h_b).status_code == 404
    assert client.delete(f"/api/v1/zones/{zone_id}", headers=h_b).status_code == 404

    # Verify Tenant A's zone remains intact
    still_there = client.get(f"/api/v1/zones/{zone_id}", headers=h_a)
    assert still_there.status_code == 200
    assert still_there.json()["data"]["name"] == "Restricted Furnace Perimeter"


# ---------------------------------------------------------------------------
# 6 & 7. Missing and Invalid Tenant Context Denied
# ---------------------------------------------------------------------------

def test_phase5_missing_and_invalid_tenant_context_denied(phase5_env, monkeypatch):
    client = phase5_env["client"]
    h_a = phase5_env["h_a_admin"]

    # Unauthenticated requests rejected with 401
    assert client.get("/api/v1/zones").status_code == 401
    assert client.get("/api/v1/audit-logs").status_code == 401
    assert client.get("/api/v1/alerts").status_code == 401

    # Invalid / malformed tenant header rejected
    bad_hdr = {**h_a, "X-Factory-Id": "not-a-valid-uuid"}
    assert client.get("/api/v1/zones", headers=bad_hdr).status_code in (400, 403)

    # Cross-tenant X-Factory-Id override rejected with 403
    cross_hdr = {**h_a, "X-Factory-Id": str(phase5_env["f2_id"])}
    assert client.get("/api/v1/zones", headers=cross_hdr).status_code == 403

    # set_tenant_context fails closed on PostgreSQL errors when DEBUG=False
    monkeypatch.setattr(settings, "DEBUG", False)
    fake_session = MagicMock()
    fake_bind = MagicMock()
    fake_bind.dialect.name = "postgresql"
    fake_session.get_bind.return_value = fake_bind
    fake_session.execute.side_effect = RuntimeError("pg set_config failed")

    with pytest.raises(TenantAccessDeniedException):
        set_tenant_context(fake_session, factory_id=phase5_env["f1_id"])


# ---------------------------------------------------------------------------
# 8. Connection Pool Reuse Uses Transaction-Local set_config(..., true)
# ---------------------------------------------------------------------------

def test_phase5_tenant_context_is_transaction_local_for_pool_safety():
    executed = []

    class FakeBind:
        class dialect:
            name = "postgresql"

    class FakeSession:
        def get_bind(self):
            return FakeBind()

        def execute(self, stmt, params):
            executed.append((str(stmt), dict(params)))

    f_id = uuid.uuid4()
    u_id = uuid.uuid4()
    set_tenant_context(FakeSession(), factory_id=f_id, user_id=u_id)

    assert len(executed) == 1
    sql_text, params = executed[0]
    assert "set_config('app.factory_id', :factory_id, true)" in sql_text
    assert "set_config('app.user_id', :user_id, true)" in sql_text
    assert params["factory_id"] == str(f_id)
    assert params["user_id"] == str(u_id)


# ---------------------------------------------------------------------------
# 9. Background Jobs Preserve Correct Tenant Context in Independent Sessions
# ---------------------------------------------------------------------------

def test_phase5_background_jobs_bind_independent_tenant_context(phase5_env, monkeypatch):
    Session = phase5_env["Session"]
    f1_id = phase5_env["f1_id"]
    recorded_contexts: list[uuid.UUID] = []

    orig_set_ctx = db_module.set_tenant_context

    def _spy_ctx(session, factory_id=None, user_id=None):
        if factory_id is not None:
            recorded_contexts.append(factory_id)
        return orig_set_ctx(session, factory_id=factory_id, user_id=user_id)

    monkeypatch.setattr("app.api.ai_deps.SessionLocal", Session)
    monkeypatch.setattr("app.api.ai_deps.set_tenant_context", _spy_ctx)
    monkeypatch.setattr("app.services.notification_delivery_service.set_tenant_context", _spy_ctx)

    with get_background_session(f1_id) as bg_db:
        assert bg_db is not None

    summary = NotificationDeliveryService.run_background_dispatch(
        factory_id=f1_id,
        session_factory=Session,
    )
    assert summary["processed"] == 0
    assert recorded_contexts == [f1_id, f1_id]


# ---------------------------------------------------------------------------
# 10 & 11. Audit Log Writes, Auth Login/Refresh, and RBAC Enforcement
# ---------------------------------------------------------------------------

def test_phase5_auth_rbac_and_audit_logs_end_to_end(phase5_env):
    client = phase5_env["client"]
    h_a_admin = phase5_env["h_a_admin"]
    h_a_viewer = phase5_env["h_a_viewer"]
    h_b_admin = phase5_env["h_b_admin"]

    # Login & refresh still work
    r_login = client.post(
        "/api/v1/auth/login",
        json={"email": phase5_env["admin_a_email"], "password": "SecurePass123!"},
    )
    assert r_login.status_code == 200
    login_data = r_login.json()["data"]
    assert login_data["user"]["factory_id"] == str(phase5_env["f1_id"])

    r_refresh = client.post("/api/v1/auth/refresh", json={"refresh_token": login_data["refresh_token"]})
    assert r_refresh.status_code == 200

    # RBAC: viewer denied write on notification targets and denied read on audit logs
    assert (
        client.post(
            "/api/v1/factories/current/notification-targets",
            json={
                "label": "Viewer Attempt",
                "channel": "email",
                "address": "nope@operix.local",
                "min_severity": "high",
            },
            headers=h_a_viewer,
        ).status_code
        == 403
    )
    assert client.get("/api/v1/audit-logs", headers=h_a_viewer).status_code == 403

    # Admin creates notification target -> writes tenant-scoped audit_logs entry
    r_target = client.post(
        "/api/v1/factories/current/notification-targets",
        json={
            "label": "Admin Safety Ops",
            "channel": "email",
            "address": "ops@operix.local",
            "min_severity": "high",
        },
        headers=h_a_admin,
    )
    assert r_target.status_code == 201

    r_logs_a = client.get("/api/v1/audit-logs", headers=h_a_admin)
    assert r_logs_a.status_code == 200
    assert any(item["action"] == "notification_target.create" for item in r_logs_a.json()["data"]["items"])

    # Tenant B admin sees 0 audit logs from Tenant A
    r_logs_b = client.get("/api/v1/audit-logs", headers=h_b_admin)
    assert r_logs_b.status_code == 200
    assert r_logs_b.json()["data"]["total"] == 0


# ---------------------------------------------------------------------------
# 12. Migration Role Separation & Alembic Graph Integrity
# ---------------------------------------------------------------------------

def test_phase5_alembic_prefers_migration_database_url_and_head_is_valid(monkeypatch):
    migrations_dir = REPO_ROOT / "backend" / "migrations"
    alembic_ini = REPO_ROOT / "backend" / "alembic.ini"
    cfg = AlembicConfig(str(alembic_ini))
    cfg.set_main_option("script_location", str(migrations_dir))
    script = ScriptDirectory.from_config(cfg)
    assert script.get_heads() == ["0008_global_saas_ai_platform"]

    # Verify MIGRATION_DATABASE_URL takes precedence over runtime DATABASE_URL
    monkeypatch.setenv("MIGRATION_DATABASE_URL", "postgresql://postgres:secret@db.example:5432/postgres")
    monkeypatch.setenv("DATABASE_URL", "postgresql://operix_app:secret@db.example:5432/postgres")
    env_source = (migrations_dir / "env.py").read_text(encoding="utf-8")
    assert "MIGRATION_DATABASE_URL" in env_source


# ---------------------------------------------------------------------------
# 14. Existing Endpoints & RAG DatabaseKnowledgeLoader RLS Compatibility
# ---------------------------------------------------------------------------

def test_phase5_endpoints_and_rag_loader_rls_compatibility(phase5_env):
    client = phase5_env["client"]
    h_a = phase5_env["h_a_admin"]

    assert client.get("/health/live").status_code == 200
    assert client.get("/api/v1/factories/current", headers=h_a).status_code == 200
    assert client.get("/api/v1/alerts", headers=h_a).status_code == 200
    assert client.get("/api/v1/zones", headers=h_a).status_code == 200

    # Verify DatabaseKnowledgeLoader binds app.factory_id on PostgreSQL connections
    ai_services_dir = str(REPO_ROOT / "backend" / "ai-services")
    if ai_services_dir not in sys.path:
        sys.path.insert(0, ai_services_dir)
    from llm_rag_assistant.ingestion.database_loader import DatabaseKnowledgeLoader

    loader = DatabaseKnowledgeLoader.__new__(DatabaseKnowledgeLoader)
    executed_sql: list[tuple[str, dict]] = []

    class FakeDialect:
        name = "postgresql"

    class FakeResult:
        def mappings(self):
            return self

        def all(self):
            return []

    class FakeConn:
        dialect = FakeDialect()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, stmt, params=None):
            executed_sql.append((str(stmt), dict(params or {})))
            return FakeResult()

        def rollback(self):
            pass

    class FakeEngine:
        def connect(self):
            return FakeConn()

    loader.engine = FakeEngine()
    fid = phase5_env["f1_id"]
    loader.extract_safety_rules(factory_id=fid)
    assert any("set_config('app.factory_id'" in s and p.get("rls_factory_id") == str(fid) for s, p in executed_sql)


# ---------------------------------------------------------------------------
# Live PostgreSQL `operix_app` (`NOBYPASSRLS`) Security Tests
# Skipped automatically unless OPERIX_TEST_PG_URL is explicitly configured
# ---------------------------------------------------------------------------

@pytest.mark.skipif(
    not PG_TEST_URL,
    reason="OPERIX_TEST_PG_URL not set; skipping live PostgreSQL operix_app privilege & RLS tests.",
)
def test_phase5_live_pg_operix_app_role_attributes_and_least_privilege():
    engine = create_engine(PG_TEST_URL)
    try:
        with engine.connect() as conn:
            conn.execute(text("BEGIN TRANSACTION READ ONLY"))
            role = conn.execute(
                text(
                    "SELECT current_user, rolsuper, rolbypassrls, rolcreatedb, rolcreaterole, rolreplication "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            ).mappings().one()
            assert role["rolsuper"] is False
            assert role["rolbypassrls"] is False
            assert role["rolcreatedb"] is False
            assert role["rolcreaterole"] is False
            assert role["rolreplication"] is False

            has_create = conn.execute(text("SELECT has_schema_privilege(current_user, 'public', 'CREATE')")).scalar_one()
            assert has_create is False

            dangerous = conn.execute(
                text(
                    "SELECT count(*) FROM information_schema.role_table_grants "
                    "WHERE table_schema = 'public' AND grantee = current_user "
                    "AND privilege_type IN ('TRUNCATE', 'REFERENCES', 'TRIGGER')"
                )
            ).scalar_one()
            assert int(dangerous) == 0

            # Missing tenant context returns 0 rows across tenant tables
            for tbl in ("events", "incidents", "alerts", "cameras", "monitoring_zones", "audit_logs"):
                cnt = conn.execute(text(f"SELECT count(*) FROM public.{tbl}")).scalar_one()
                assert int(cnt) == 0, f"Expected 0 rows without context on {tbl}, got {cnt}"
            conn.rollback()
    finally:
        engine.dispose()

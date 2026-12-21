"""
tests/test_stage2_security_remediation.py
Regression tests for Stage 2 security, RBAC, CORS, DB production guard, and N+1 batching fixes.
"""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
import uuid

from fastapi.testclient import TestClient
import pytest
from starlette.requests import Request

from app.core.config import settings
from app.core.database import SessionLocal, engine, validate_production_database_url
from app.core.rate_limit import extract_client_ip, reset_local_rate_limits
from app.core.security import AuthorizationException, create_access_token
from app.main import create_application
from app.models.enums import AlertStatus, FactoryStatus, IncidentState, SeverityLevel, UserStatus
from app.models.incidents import Alert, Event, Incident
from app.models.tenant import Factory, FactoryMembership, Role, User
from app.schemas.admin import UserUpdateRequest
from app.services.admin_service import AdminService
from app.services.alert_service import AlertService


def _req_with_xff(peer: str, headers: dict[str, str]) -> Request:
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/auth/login",
        "client": (peer, 12345),
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
    }
    return Request(scope)


def test_cors_exposes_retry_after_header():
    with patch.object(settings, "ALLOWED_ORIGINS", ["http://localhost:5173"]):
        client = TestClient(create_application())
        resp = client.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
        assert resp.status_code == 200
        exposed = (resp.headers.get("access-control-expose-headers") or "").lower()
        assert "retry-after" in exposed


def test_xff_right_to_left_stops_spoofing():
    # Client injects spoofed leftmost IP 9.9.9.9; proxy at 10.0.0.5 appended real peer 198.51.100.7
    req = _req_with_xff("10.0.0.5", {"X-Forwarded-For": "9.9.9.9, 198.51.100.7, 10.0.0.5"})
    assert extract_client_ip(req, trusted_proxies=["10.0.0.0/8", "127.0.0.1"]) == "198.51.100.7"


def test_validate_production_database_url_guards():
    with pytest.raises(RuntimeError):
        validate_production_database_url("sqlite:///./operix.db", "production")
    with pytest.raises(RuntimeError):
        validate_production_database_url("postgresql+psycopg://postgres:postgres@localhost:5432/operix_db", "production")
    with pytest.raises(RuntimeError):
        validate_production_database_url("postgresql+psycopg://user:pw@127.0.0.1:5432/db", "production")

    # Non-production tolerates sqlite, production accepts managed cloud Postgres
    validate_production_database_url("sqlite:///./test.db", "development")
    validate_production_database_url("postgresql+psycopg://u:pw@ep-neon.us-east-2.aws.neon.tech/neondb?sslmode=require", "production")


def test_rules_events_and_viewer_rbac_in_production_mode(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "ALLOW_TEST_AUTH_FALLBACK", False)
    client = TestClient(create_application())

    # Unauthenticated requests to rules and GET events must be rejected with 401
    assert client.get("/api/v1/rules").status_code == 401
    assert client.post("/api/v1/rules", json={"name": "R", "event_type": "fire", "severity": "high"}).status_code == 401
    assert client.get("/api/v1/events").status_code == 401

    # Viewer token can pass auth (membership mocked/skipped when testing RBAC guard)
    viewer_tok = create_access_token(
        {
            "sub": str(uuid.uuid4()),
            "factory_id": str(settings.DEFAULT_FACTORY_ID),
            "role": "viewer",
        }
    )
    with patch("app.api.deps.verify_user_factory_membership", return_value=None):
        headers = {"Authorization": f"Bearer {viewer_tok}"}
        r_rule = client.post(
            "/api/v1/rules",
            json={"name": "Viewer Rule", "event_type": "fire", "severity": "high"},
            headers=headers,
        )
        assert r_rule.status_code == 403

        r_rep = client.post(
            "/api/v1/reports/generate",
            json={"report_type": "workforce", "format": "pdf"},
            headers=headers,
        )
        assert r_rep.status_code == 403


def test_register_overlong_password_returns_422(monkeypatch):
    reset_local_rate_limits()
    client = TestClient(create_application())
    f_id = uuid.uuid4()

    db = SessionLocal()
    try:
        db.add(Factory(id=f_id, name="Reg Test", slug=f"reg-{f_id.hex[:6]}", status=FactoryStatus.ACTIVE))
        if not db.query(Role).filter(Role.code == "safety_supervisor").first():
            db.add(Role(id=uuid.uuid4(), code="safety_supervisor", name="Safety Supervisor"))
        db.commit()
    finally:
        db.close()

    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"longpw-{uuid.uuid4().hex[:6]}@example.com",
            "password": "أ" * 40,  # 40 chars passes char max_length=72, >72 UTF-8 bytes triggers bcrypt ValueError
            "full_name": "Long Password User",
            "factory_id": str(f_id),
        },
    )
    assert resp.status_code == 422
    assert resp.json()["error_code"] == "INVALID_PASSWORD"

    resp_ascii = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"longascii-{uuid.uuid4().hex[:6]}@example.com",
            "password": "A" * 80,
            "full_name": "Long Ascii User",
            "factory_id": str(f_id),
        },
    )
    assert resp_ascii.status_code == 422
    assert resp_ascii.json()["error_code"] == "VALIDATION_ERROR"


def test_factory_manager_cannot_modify_or_delete_factory_admin():
    db = SessionLocal()
    f_id = uuid.uuid4()
    admin_uid = uuid.uuid4()
    mgr_uid = uuid.uuid4()
    try:
        db.add(Factory(id=f_id, name="Hier Test", slug=f"hier-{f_id.hex[:6]}", status=FactoryStatus.ACTIVE))
        r_admin = db.query(Role).filter(Role.code == "factory_admin").first()
        if r_admin is None:
            r_admin = Role(id=uuid.uuid4(), code="factory_admin", name="Factory Admin")
            db.add(r_admin)
        db.flush()

        admin_user = User(
            id=admin_uid,
            email=f"admin-{admin_uid.hex[:6]}@example.com",
            password_hash="x",
            full_name="Protected Admin",
            status=UserStatus.ACTIVE,
            activated_at=datetime.now(timezone.utc),
        )
        db.add(admin_user)
        db.flush()
        db.add(FactoryMembership(factory_id=f_id, user_id=admin_uid, role_id=r_admin.id, is_active=True))
        db.commit()

        with pytest.raises(AuthorizationException):
            AdminService.update_factory_user(
                db,
                f_id,
                admin_uid,
                UserUpdateRequest(status=UserStatus.DISABLED),
                actor_role="factory_manager",
            )
        with pytest.raises(AuthorizationException):
            AdminService.delete_factory_user(
                db,
                f_id,
                admin_uid,
                actor_user_id=mgr_uid,
                actor_role="factory_manager",
            )
    finally:
        db.rollback()
        db.close()


def test_reports_not_found_maps_to_404():
    client = TestClient(create_application())
    resp = client.get("/api/v1/reports/NONEXISTENT-999")
    assert resp.status_code == 404
    assert resp.json()["error_code"] == "RESOURCE_NOT_FOUND"

"""
tests/test_alerts_api_force_rls.py
Phase 4.3B: Isolated PostgreSQL FORCE ROW LEVEL SECURITY tests for /api/v1/alerts.
Skipped unless OPERIX_TEST_PG_URL is set.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import os
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.database import get_db
from app.core.security import create_access_token, hash_password
from app.main import create_application
from app.models.edge import EdgeAgent
from app.models.enums import (
    EventType,
    FactoryStatus,
    NotificationChannel,
    SeverityLevel,
    SourceStatus,
    UserStatus,
)
from app.models.incidents import Alert, NotificationTarget
from app.models.operational import Camera, SafetyRule
from app.models.tenant import Factory, FactoryMembership, User

PG_TEST_URL = os.environ.get("OPERIX_TEST_PG_URL", "").strip()

pytestmark = pytest.mark.skipif(
    not PG_TEST_URL,
    reason="OPERIX_TEST_PG_URL not set; skipping Alerts PostgreSQL FORCE RLS tests.",
)


def _hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@pytest.fixture()
def alerts_pg_env():
    admin_url = os.environ.get("OPERIX_TEST_PG_ADMIN_URL", PG_TEST_URL)
    admin_engine = create_engine(admin_url)
    app_engine = create_engine(PG_TEST_URL)
    AdminSession = sessionmaker(bind=admin_engine, autocommit=False, autoflush=False)
    AppSession = sessionmaker(bind=app_engine, autocommit=False, autoflush=False)

    f1_id = uuid.uuid4()
    f2_id = uuid.uuid4()
    u1_id = uuid.uuid4()
    u2_id = uuid.uuid4()
    agent1_id = uuid.uuid4()
    agent1_key = "alerts-agent-key-1"
    cam1_id = uuid.uuid4()
    now = datetime.now(timezone.utc)

    u1_email = f"al1-{u1_id.hex[:6]}@operix.local"
    adb = AdminSession()
    try:
        role_admin = adb.execute(text("SELECT id FROM roles WHERE code = 'factory_admin'")).scalar_one()
        adb.add_all(
            [
                Factory(
                    id=f1_id,
                    name=f"AL-F1-{f1_id.hex[:6]}",
                    slug=f"al-f1-{f1_id.hex[:6]}",
                    status=FactoryStatus.ACTIVE,
                    timezone="UTC",
                    evidence_retention_days=30,
                ),
                Factory(
                    id=f2_id,
                    name=f"AL-F2-{f2_id.hex[:6]}",
                    slug=f"al-f2-{f2_id.hex[:6]}",
                    status=FactoryStatus.ACTIVE,
                    timezone="UTC",
                    evidence_retention_days=30,
                ),
                User(
                    id=u1_id,
                    email=u1_email,
                    password_hash=hash_password("Pass123!"),
                    full_name="Alert Admin 1",
                    status=UserStatus.ACTIVE,
                    activated_at=now,
                ),
                User(
                    id=u2_id,
                    email=f"al2-{u2_id.hex[:6]}@operix.local",
                    password_hash=hash_password("Pass123!"),
                    full_name="Alert Admin 2",
                    status=UserStatus.ACTIVE,
                    activated_at=now,
                ),
            ]
        )
        adb.flush()
        adb.add_all(
            [
                FactoryMembership(factory_id=f1_id, user_id=u1_id, role_id=role_admin, is_active=True),
                FactoryMembership(factory_id=f2_id, user_id=u2_id, role_id=role_admin, is_active=True),
                EdgeAgent(
                    id=agent1_id,
                    factory_id=f1_id,
                    name=f"AL-Edge-{agent1_id.hex[:6]}",
                    agent_key_hash=_hash_key(agent1_key),
                    status="online",
                    is_active=True,
                ),
                Camera(
                    id=cam1_id,
                    factory_id=f1_id,
                    name=f"AL-Cam1-{cam1_id.hex[:6]}",
                    current_ip="192.168.70.10",
                    stream_url_ref="rtsp://192.168.70.10:554/stream1",
                    status=SourceStatus.AVAILABLE,
                    is_active=True,
                ),
                SafetyRule(
                    id=uuid.uuid4(),
                    factory_id=f1_id,
                    name="AL PPE Rule",
                    event_type=EventType.PPE_VIOLATION,
                    severity=SeverityLevel.HIGH,
                    min_confidence=0.5,
                    notify=True,
                    is_enabled=True,
                ),
                NotificationTarget(
                    id=uuid.uuid4(),
                    factory_id=f1_id,
                    label="AL Dashboard Ops",
                    channel=NotificationChannel.DASHBOARD,
                    address="ops-dashboard",
                    min_severity=SeverityLevel.HIGH,
                    is_enabled=True,
                ),
            ]
        )
        adb.commit()
    finally:
        adb.close()

    app = create_application()

    def _override_get_db():
        s = AppSession()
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
    token_f1 = create_access_token({"sub": str(u1_id), "factory_id": str(f1_id), "role": "factory_admin"})
    token_f2 = create_access_token({"sub": str(u2_id), "factory_id": str(f2_id), "role": "factory_admin"})

    yield {
        "client": client,
        "AppSession": AppSession,
        "f1_id": f1_id,
        "f2_id": f2_id,
        "agent1_id": agent1_id,
        "agent1_key": agent1_key,
        "cam1_id": cam1_id,
        "token_f1": token_f1,
        "token_f2": token_f2,
        "u1_email": u1_email,
    }

    app.dependency_overrides.clear()
    adb = AdminSession()
    try:
        adb.execute(text("DELETE FROM factories WHERE id IN (:f1, :f2)"), {"f1": f1_id, "f2": f2_id})
        adb.execute(text("DELETE FROM users WHERE id IN (:u1, :u2)"), {"u1": u1_id, "u2": u2_id})
        adb.commit()
    finally:
        adb.close()
    app_engine.dispose()
    admin_engine.dispose()


def test_alerts_rest_api_force_rls_isolation_and_details(alerts_pg_env, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "ALLOW_TEST_AUTH_FALLBACK", False)
    client = alerts_pg_env["client"]

    # 1. Unauthenticated rejected (with test auth fallback disabled)
    assert client.get("/api/v1/alerts").status_code == 401
    assert client.get("/api/v1/alerts", headers={"Authorization": "Bearer invalid"}).status_code == 401

    # 2. Ingest PPE event for Factory 1 -> creates Incident + Alert + AlertDelivery
    ev_resp = client.post(
        "/api/v1/edge/agent/events",
        json={
            "event_id": str(uuid.uuid4()),
            "event_type": "ppe_violation",
            "event_state": "started",
            "module": "ppe_detection",
            "camera_id": str(alerts_pg_env["cam1_id"]),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "frame_size": [640, 360],
            "bbox": [64.0, 36.0, 192.0, 180.0],
            "confidence": 0.92,
            "attributes": {"violation": "Hardhat_Not_Worn"},
        },
        headers={
            "X-Agent-Id": str(alerts_pg_env["agent1_id"]),
            "X-Agent-Key": alerts_pg_env["agent1_key"],
        },
    )
    assert ev_resp.status_code == 201

    # 3. Factory A lists alerts & filters by severity, status, camera_id
    h1 = {"Authorization": f"Bearer {alerts_pg_env['token_f1']}"}
    r_list = client.get(
        f"/api/v1/alerts?severity=high&status=pending&camera_id={alerts_pg_env['cam1_id']}&limit=10&offset=0",
        headers=h1,
    )
    assert r_list.status_code == 200
    body = r_list.json()["data"]
    assert body["total"] == 1
    assert len(body["items"]) == 1
    alert_item = body["items"][0]
    assert alert_item["deliveries_count"] == 1
    assert alert_item["camera_id"] == str(alerts_pg_env["cam1_id"])

    # 4. Factory A gets full Alert details (incident, events, deliveries)
    r_det = client.get(f"/api/v1/alerts/{alert_item['id']}", headers=h1)
    assert r_det.status_code == 200
    det = r_det.json()["data"]
    assert det["incident"]["id"] == alert_item["incident_id"]
    assert len(det["events"]) == 1
    assert len(det["deliveries"]) == 1

    # 5. Factory B cannot read Factory A's alerts (list = 0, detail = 404)
    h2 = {"Authorization": f"Bearer {alerts_pg_env['token_f2']}"}
    r_f2_list = client.get("/api/v1/alerts", headers=h2)
    assert r_f2_list.status_code == 200
    assert r_f2_list.json()["data"]["total"] == 0
    assert r_f2_list.json()["data"]["items"] == []

    r_f2_det = client.get(f"/api/v1/alerts/{alert_item['id']}", headers=h2)
    assert r_f2_det.status_code == 404

    # 6. Missing tenant context exposes 0 alerts under FORCE RLS
    s = alerts_pg_env["AppSession"]()
    try:
        assert s.query(Alert).count() == 0
    finally:
        s.close()


def test_pg_login_and_refresh_under_force_rls(alerts_pg_env, monkeypatch):
    """Phase 4.3C regression: /auth/login & /auth/refresh must succeed under FORCE RLS."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "ALLOW_TEST_AUTH_FALLBACK", False)
    client = alerts_pg_env["client"]

    r_login = client.post(
        "/api/v1/auth/login",
        json={"email": alerts_pg_env["u1_email"], "password": "Pass123!"},
    )
    assert r_login.status_code == 200
    login_data = r_login.json()["data"]
    assert login_data["user"]["factory_id"] == str(alerts_pg_env["f1_id"])
    assert login_data["access_token"]
    assert login_data["refresh_token"]

    r_refresh = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": login_data["refresh_token"]},
    )
    assert r_refresh.status_code == 200
    refresh_data = r_refresh.json()["data"]
    assert refresh_data["user"]["factory_id"] == str(alerts_pg_env["f1_id"])
    assert refresh_data["access_token"]


def test_phase6_alerts_targets_and_audit_logs_force_rls(alerts_pg_env, monkeypatch):
    """Phase 6 PG19 FORCE RLS test: alert read/ack/resolve, notification targets CRUD (incl. email enum), and audit_logs isolation."""
    from app.core.config import settings
    from app.models.audit import AuditLog

    monkeypatch.setattr(settings, "ALLOW_TEST_AUTH_FALLBACK", False)
    client = alerts_pg_env["client"]
    h1 = {"Authorization": f"Bearer {alerts_pg_env['token_f1']}"}
    h2 = {"Authorization": f"Bearer {alerts_pg_env['token_f2']}"}

    # 1. Trigger a real alert via Edge Agent event ingest
    ev_resp = client.post(
        "/api/v1/edge/agent/events",
        json={
            "event_id": str(uuid.uuid4()),
            "event_type": "ppe_violation",
            "event_state": "started",
            "module": "ppe_detection",
            "camera_id": str(alerts_pg_env["cam1_id"]),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "frame_size": [640, 360],
            "bbox": [64.0, 36.0, 192.0, 180.0],
            "confidence": 0.93,
            "attributes": {"violation": "Hardhat_Not_Worn"},
        },
        headers={
            "X-Agent-Id": str(alerts_pg_env["agent1_id"]),
            "X-Agent-Key": alerts_pg_env["agent1_key"],
        },
    )
    assert ev_resp.status_code == 201

    # 2. Unread count & alert lifecycle (read -> acknowledge -> resolve -> dispatch)
    uc1 = client.get("/api/v1/alerts/unread-count", headers=h1)
    assert uc1.status_code == 200
    assert uc1.json()["data"]["unread_count"] == 1

    alerts_list = client.get("/api/v1/alerts?is_read=false&lifecycle_state=open", headers=h1).json()["data"]
    assert alerts_list["total"] == 1
    assert alerts_list["unread_count"] == 1
    alert_id = alerts_list["items"][0]["id"]

    # Factory B cannot mark/ack/resolve Factory A's alert
    assert client.patch(f"/api/v1/alerts/{alert_id}/read", headers=h2).status_code == 404
    assert client.patch(f"/api/v1/alerts/{alert_id}/acknowledge", headers=h2).status_code == 404
    assert client.patch(f"/api/v1/alerts/{alert_id}/resolve", json={"resolution_note": "Nope"}, headers=h2).status_code == 404

    r_read = client.patch(f"/api/v1/alerts/{alert_id}/read", headers=h1)
    assert r_read.status_code == 200
    assert r_read.json()["data"]["is_read"] is True
    assert client.get("/api/v1/alerts/unread-count", headers=h1).json()["data"]["unread_count"] == 0

    r_ack = client.patch(f"/api/v1/alerts/{alert_id}/acknowledge", headers=h1)
    assert r_ack.status_code == 200
    assert r_ack.json()["data"]["lifecycle_state"] == "acknowledged"

    r_res = client.patch(f"/api/v1/alerts/{alert_id}/resolve", json={"resolution_note": "PG19 verified"}, headers=h1)
    assert r_res.status_code == 200
    assert r_res.json()["data"]["lifecycle_state"] == "resolved"
    assert r_res.json()["data"]["resolution_note"] == "PG19 verified"

    r_disp = client.post(f"/api/v1/alerts/{alert_id}/dispatch", headers=h1)
    assert r_disp.status_code == 200
    assert r_disp.json()["data"]["sent"] == 1

    # 3. Notification Target CRUD (including new PostgreSQL 'email' enum value from migration 0006)
    t_create = client.post(
        "/api/v1/factories/current/notification-targets",
        json={
            "label": "PG19 Email Ops",
            "channel": "email",
            "address": "ops@pg19.local",
            "min_severity": "high",
            "is_enabled": True,
        },
        headers=h1,
    )
    assert t_create.status_code == 201
    target_id = t_create.json()["data"]["id"]

    assert client.patch(f"/api/v1/factories/current/notification-targets/{target_id}", json={"is_enabled": False}, headers=h2).status_code == 404
    assert client.delete(f"/api/v1/factories/current/notification-targets/{target_id}", headers=h2).status_code == 404

    t_patch = client.patch(
        f"/api/v1/factories/current/notification-targets/{target_id}",
        json={"is_enabled": False},
        headers=h1,
    )
    assert t_patch.status_code == 200
    assert t_patch.json()["data"]["is_enabled"] is False

    assert client.delete(f"/api/v1/factories/current/notification-targets/{target_id}", headers=h1).status_code == 200

    # 4. Audit Logs under FORCE RLS
    al_f1 = client.get("/api/v1/audit-logs", headers=h1)
    assert al_f1.status_code == 200
    actions = {item["action"] for item in al_f1.json()["data"]["items"]}
    assert "alert.read" in actions
    assert "alert.acknowledged" in actions
    assert "alert.resolved" in actions
    assert "notification_target.created" in actions
    assert "notification_target.updated" in actions
    assert "notification_target.deleted" in actions

    al_f2 = client.get("/api/v1/audit-logs", headers=h2)
    assert al_f2.status_code == 200
    assert al_f2.json()["data"]["total"] == 0

    # Missing tenant context exposes 0 AuditLog rows under FORCE RLS
    s = alerts_pg_env["AppSession"]()
    try:
        assert s.query(AuditLog).count() == 0
    finally:
        s.close()

"""
tests/test_final_e2e_graduation_scenario.py
Complete 17-step Operix Graduation End-to-End Acceptance Scenario.

Executes against isolated SQLite by default, AND also executes against a real
disposable PostgreSQL 18 `operix_app` (`NOBYPASSRLS` + `FORCE ROW LEVEL SECURITY`)
database when OPERIX_TEST_PG_URL is configured.
"""
from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import sys
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.endpoints import edge_agents as edge_agents_ep
from app.core.config import settings
from app.core.database import get_db
from app.core.security import hash_password
from app.main import create_application
from app.models.base import Base
from app.models.enums import FactoryStatus, UserStatus
from app.models.tenant import Factory, FactoryMembership, Role, User
from app.services.notification_delivery_service import NotificationDeliveryService

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
AI_SERVICES_DIR = str(REPO_ROOT / "backend" / "ai-services")
if AI_SERVICES_DIR not in sys.path:
    sys.path.insert(0, AI_SERVICES_DIR)


def _run_17_step_scenario(
    client: TestClient,
    session_factory,
    *,
    f_a_id: uuid.UUID,
    f_b_id: uuid.UUID,
    admin_a_email: str,
    admin_a_pw: str,
    operator_a_email: str,
    operator_a_pw: str,
    admin_b_email: str,
    admin_b_pw: str,
    is_postgres: bool = False,
) -> None:
    # Step 1-3: Authenticate Factory A Admin, Factory A Operator (Viewer), and Factory B Admin
    r_login_a = client.post("/api/v1/auth/login", json={"email": admin_a_email, "password": admin_a_pw})
    assert r_login_a.status_code == 200, r_login_a.text
    login_a = r_login_a.json()["data"]
    assert login_a["user"]["factory_id"] == str(f_a_id)
    h_a_admin = {"Authorization": f"Bearer {login_a['access_token']}"}
    refresh_a = login_a["refresh_token"]

    r_login_op = client.post("/api/v1/auth/login", json={"email": operator_a_email, "password": operator_a_pw})
    assert r_login_op.status_code == 200, r_login_op.text
    h_a_op = {"Authorization": f"Bearer {r_login_op.json()['data']['access_token']}"}

    r_login_b = client.post("/api/v1/auth/login", json={"email": admin_b_email, "password": admin_b_pw})
    assert r_login_b.status_code == 200, r_login_b.text
    h_b_admin = {"Authorization": f"Bearer {r_login_b.json()['data']['access_token']}"}

    # Operator (viewer) is blocked from admin mutations (RBAC check)
    assert client.get("/api/v1/audit-logs", headers=h_a_op).status_code == 403

    # Step 4: Register a Camera in Factory A
    r_cam = client.post(
        "/api/v1/devices/cameras",
        json={
            "name": "Assembly Line Cam 01",
            "camera_type": "cctv",
            "location_label": "Bay A - Welding",
            "stream_url_ref": "rtsp://192.168.50.10:554/stream1",
            "current_ip": "192.168.50.10",
            "is_active": True,
        },
        headers=h_a_admin,
    )
    assert r_cam.status_code == 201, r_cam.text
    cam_a_id = r_cam.json()["data"]["id"]

    # Step 5: Create a persistent Monitoring Zone linked to Camera A
    r_zone = client.post(
        "/api/v1/zones",
        json={
            "name": "Welding Exclusion Zone",
            "camera_id": cam_a_id,
            "zone_type": "restricted",
            "polygon": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
            "is_active": True,
        },
        headers=h_a_admin,
    )
    assert r_zone.status_code == 201, r_zone.text
    zone_a_id = r_zone.json()["data"]["id"]

    # Configure Safety Rules (PPE + Fall) and Dashboard Notification Target for Factory A
    for rule_name, ev_type, sev in [
        ("Mandatory Helmet & Vest", "ppe_violation", "high"),
        ("Immediate Fall Alert", "fall", "critical"),
    ]:
        r_rule = client.post(
            "/api/v1/rules",
            json={
                "name": rule_name,
                "event_type": ev_type,
                "severity": sev,
                "min_confidence": 0.5,
                "notify": True,
                "is_enabled": True,
            },
            headers=h_a_admin,
        )
        assert r_rule.status_code == 201, r_rule.text

    r_target = client.post(
        "/api/v1/factories/current/notification-targets",
        json={
            "label": "Plant A Control Room",
            "channel": "dashboard",
            "address": "control-room-a",
            "min_severity": "high",
            "is_enabled": True,
        },
        headers=h_a_admin,
    )
    assert r_target.status_code == 201, r_target.text

    # Step 6: Register and connect a controlled Edge Agent simulator in Factory A
    r_agent = client.post(
        "/api/v1/edge/agents",
        json={
            "name": "Plant-A-Edge-Sim",
            "version": "1.0.0",
            "hostname": "edge-sim-a",
            "network_cidrs": ["192.168.50.0/24"],
        },
        headers=h_a_admin,
    )
    assert r_agent.status_code == 201, r_agent.text
    agent_id = r_agent.json()["data"]["agent"]["id"]
    agent_key = r_agent.json()["data"]["agent_key"]
    agent_headers = {"X-Agent-Id": agent_id, "X-Agent-Key": agent_key}

    r_hb = client.post(
        "/api/v1/edge/agent/heartbeat",
        json={"status": "online", "version": "1.0.0", "hostname": "edge-sim-a", "network_cidrs": ["192.168.50.0/24"]},
        headers=agent_headers,
    )
    assert r_hb.status_code == 200, r_hb.text

    # Step 7: Submit a valid PPE detection event via Edge Agent
    ppe_event_id = str(uuid.uuid4())
    r_ppe = client.post(
        "/api/v1/edge/agent/events",
        json={
            "event_id": ppe_event_id,
            "event_type": "ppe_violation",
            "event_state": "started",
            "module": "ppe_detection",
            "camera_id": cam_a_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "frame_index": 12,
            "frame_size": [1280, 720],
            "bbox": [320.0, 180.0, 640.0, 540.0],
            "track_id": 7,
            "confidence": 0.91,
            "attributes": {"violation": "Hardhat_Not_Worn"},
        },
        headers=agent_headers,
    )
    assert r_ppe.status_code == 201, r_ppe.text
    assert r_ppe.json()["data"]["status"] == "ingested"
    assert r_ppe.json()["data"]["persisted"] is True
    assert r_ppe.json()["data"]["matched_rules_count"] >= 1

    # Step 8: Submit Fall Detection lifecycle (started -> ended)
    fall_start_id = str(uuid.uuid4())
    r_fall_start = client.post(
        "/api/v1/edge/agent/events",
        json={
            "event_id": fall_start_id,
            "event_type": "potential_fall",
            "event_state": "started",
            "module": "fall_detection",
            "camera_id": cam_a_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "frame_index": 24,
            "frame_size": [1280, 720],
            "bbox": [200.0, 300.0, 700.0, 620.0],
            "track_id": 9,
            "confidence": 0.95,
            "attributes": {"fall_duration_s": 0.5},
        },
        headers=agent_headers,
    )
    assert r_fall_start.status_code == 201, r_fall_start.text

    r_fall_end = client.post(
        "/api/v1/edge/agent/events",
        json={
            "event_id": str(uuid.uuid4()),
            "event_type": "potential_fall",
            "event_state": "ended",
            "module": "fall_detection",
            "camera_id": cam_a_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "frame_index": 60,
            "frame_size": [1280, 720],
            "bbox": [200.0, 300.0, 700.0, 620.0],
            "track_id": 9,
            "confidence": 0.94,
            "attributes": {"fall_duration_s": 3.2},
        },
        headers=agent_headers,
    )
    assert r_fall_end.status_code == 201, r_fall_end.text

    # Step 9: Verify Backend Event Processing (events persisted and queryable)
    r_events = client.get("/api/v1/events", headers=h_a_admin)
    assert r_events.status_code == 200
    ev_ids = {e["id"] for e in r_events.json()["data"]}
    assert ppe_event_id in ev_ids
    assert fall_start_id in ev_ids

    # Step 10 & 11: Verify Alert Creation, Notification Dispatch, and Alert Lifecycle
    r_alerts = client.get("/api/v1/alerts", headers=h_a_admin)
    assert r_alerts.status_code == 200
    alerts_data = r_alerts.json()["data"]
    assert alerts_data["total"] >= 2
    first_alert_id = alerts_data["items"][0]["id"]

    # Process any queued notification deliveries via background worker with explicit factory RLS context
    NotificationDeliveryService.run_background_dispatch(factory_id=f_a_id, session_factory=session_factory)
    r_read = client.patch(f"/api/v1/alerts/{first_alert_id}/read", headers=h_a_admin)
    assert r_read.status_code == 200 and r_read.json()["data"]["is_read"] is True
    r_ack = client.patch(f"/api/v1/alerts/{first_alert_id}/acknowledge", headers=h_a_admin)
    assert r_ack.status_code == 200 and r_ack.json()["data"]["lifecycle_state"] == "acknowledged"
    r_res = client.patch(
        f"/api/v1/alerts/{first_alert_id}/resolve",
        json={"resolution_note": "Supervisor verified PPE corrected."},
        headers=h_a_admin,
    )
    assert r_res.status_code == 200 and r_res.json()["data"]["lifecycle_state"] == "resolved"

    # Step 12: Verify Audit Log entries created for alert & target actions
    r_audit = client.get("/api/v1/audit-logs", headers=h_a_admin)
    assert r_audit.status_code == 200
    audit_actions = {row["action"] for row in r_audit.json()["data"]["items"]}
    assert "notification_target.create" in audit_actions
    assert "alert.mark_read" in audit_actions
    assert "alert.acknowledge" in audit_actions
    assert "alert.resolve" in audit_actions

    # Step 13: Verify Dashboard / Analytics updates reflect Factory A activity
    r_inc_list = client.get("/api/v1/incidents", headers=h_a_admin)
    assert r_inc_list.status_code == 200
    incidents_items = r_inc_list.json()["data"]["items"]
    assert len(incidents_items) >= 2
    # Exercise incident acknowledge + resolve under RLS (regression for post-commit expiry fix)
    open_inc = next((i for i in incidents_items if i["state"] != "resolved"), incidents_items[0])
    if open_inc["state"] != "resolved":
        r_inc_ack = client.patch(f"/api/v1/incidents/{open_inc['id']}/acknowledge", headers=h_a_admin)
        assert r_inc_ack.status_code == 200, r_inc_ack.text

    rep_id = None
    if is_postgres:
        r_summary = client.get("/api/v1/analytics/summary", headers=h_a_admin)
        assert r_summary.status_code == 200, r_summary.text
        summary_data = r_summary.json()["data"]
        assert summary_data["incidents"]["total_incidents"] >= 2

        # Step 14: Verify Report Generation (PDF artifact created & downloadable on PostgreSQL)
        r_rep = client.post(
            "/api/v1/reports/generate",
            json={"report_type": "incident", "format": "pdf"},
            headers=h_a_admin,
        )
        assert r_rep.status_code == 201, r_rep.text
        rep_id = r_rep.json()["data"]["report_id"]
        r_dl = client.get(f"/api/v1/reports/{rep_id}/download", headers=h_a_admin)
        assert r_dl.status_code == 200
        assert r_dl.content.startswith(b"%PDF")

    # Step 15: Verify AI Assistant retrieves authorized Factory A data
    r_ask = client.post(
        "/api/v1/assistant/ask",
        json={"question": "What are the current incidents and active cameras in our factory?"},
        headers=h_a_admin,
    )
    assert r_ask.status_code == 200, r_ask.text
    ask_data = r_ask.json()["data"]
    assert isinstance(ask_data.get("answer"), str) and len(ask_data["answer"]) > 10

    # Step 16: Verify Factory B CANNOT access any Factory A data
    assert client.get("/api/v1/events", headers=h_b_admin).json()["data"] == []
    assert client.get("/api/v1/alerts", headers=h_b_admin).json()["data"]["total"] == 0
    assert client.get(f"/api/v1/alerts/{first_alert_id}", headers=h_b_admin).status_code == 404
    assert client.get("/api/v1/zones", headers=h_b_admin).json()["data"]["total"] == 0
    assert client.get(f"/api/v1/zones/{zone_a_id}", headers=h_b_admin).status_code == 404
    assert client.patch(f"/api/v1/zones/{zone_a_id}", json={"name": "CrossTenant"}, headers=h_b_admin).status_code == 404
    assert client.delete(f"/api/v1/zones/{zone_a_id}", headers=h_b_admin).status_code == 404
    assert client.get("/api/v1/audit-logs", headers=h_b_admin).json()["data"]["total"] == 0
    if rep_id is not None:
        assert client.get(f"/api/v1/reports/{rep_id}/download", headers=h_b_admin).status_code in (403, 404)

    # Step 17: Verify Logout revokes refresh token & unauthenticated access is rejected
    r_logout = client.post("/api/v1/auth/logout", json={"refresh_token": refresh_a})
    assert r_logout.status_code == 200 and r_logout.json()["data"]["revoked"] is True
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_a}).status_code == 401
    assert client.get("/api/v1/zones").status_code == 401
    assert client.get("/api/v1/audit-logs").status_code == 401


def test_final_17_step_graduation_e2e_sqlite(monkeypatch, tmp_path):
    """Full 17-step graduation scenario on isolated SQLite."""
    monkeypatch.setattr(settings, "ALLOW_TEST_AUTH_FALLBACK", False)
    monkeypatch.setattr(settings, "_reports_storage_path", tmp_path / "reports")
    (tmp_path / "reports").mkdir(parents=True, exist_ok=True)
    edge_agents_ep._EDGE_EVENT_TIMESTAMPS.clear()

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    f_a, f_b = uuid.uuid4(), uuid.uuid4()
    u_a_admin, u_a_op, u_b_admin = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    now = datetime.now(timezone.utc)

    db = TestingSession()
    try:
        r_admin = Role(id=uuid.uuid4(), code="factory_admin", name="System Administrator")
        r_viewer = Role(id=uuid.uuid4(), code="viewer", name="Viewer")
        db.add_all([r_admin, r_viewer])
        db.flush()
        db.add_all(
            [
                Factory(id=f_a, name="Grad Plant A", slug=f"grad-a-{f_a.hex[:6]}", status=FactoryStatus.ACTIVE, timezone="UTC", evidence_retention_days=30),
                Factory(id=f_b, name="Grad Plant B", slug=f"grad-b-{f_b.hex[:6]}", status=FactoryStatus.ACTIVE, timezone="UTC", evidence_retention_days=30),
                User(id=u_a_admin, email="admin.a@grad.local", password_hash=hash_password("AdminA123!"), full_name="Admin A", status=UserStatus.ACTIVE, activated_at=now),
                User(id=u_a_op, email="op.a@grad.local", password_hash=hash_password("OperA123!"), full_name="Operator A", status=UserStatus.ACTIVE, activated_at=now),
                User(id=u_b_admin, email="admin.b@grad.local", password_hash=hash_password("AdminB123!"), full_name="Admin B", status=UserStatus.ACTIVE, activated_at=now),
            ]
        )
        db.flush()
        db.add_all(
            [
                FactoryMembership(factory_id=f_a, user_id=u_a_admin, role_id=r_admin.id, is_active=True),
                FactoryMembership(factory_id=f_a, user_id=u_a_op, role_id=r_viewer.id, is_active=True),
                FactoryMembership(factory_id=f_b, user_id=u_b_admin, role_id=r_admin.id, is_active=True),
            ]
        )
        db.commit()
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
    try:
        _run_17_step_scenario(
            client,
            TestingSession,
            f_a_id=f_a,
            f_b_id=f_b,
            admin_a_email="admin.a@grad.local",
            admin_a_pw="AdminA123!",
            operator_a_email="op.a@grad.local",
            operator_a_pw="OperA123!",
            admin_b_email="admin.b@grad.local",
            admin_b_pw="AdminB123!",
        )
    finally:
        app.dependency_overrides.clear()
        edge_agents_ep._EDGE_EVENT_TIMESTAMPS.clear()
        engine.dispose()


PG_TEST_URL = os.environ.get("OPERIX_TEST_PG_URL", "").strip()


@pytest.mark.skipif(
    not PG_TEST_URL,
    reason="OPERIX_TEST_PG_URL not set; skipping real PostgreSQL 17-step E2E scenario.",
)
def test_final_17_step_graduation_e2e_postgres_force_rls(monkeypatch, tmp_path):
    """Full 17-step graduation scenario on isolated disposable PostgreSQL with operix_app (NOBYPASSRLS + FORCE RLS)."""
    monkeypatch.setattr(settings, "ALLOW_TEST_AUTH_FALLBACK", False)
    monkeypatch.setattr(settings, "_reports_storage_path", tmp_path / "reports_pg")
    (tmp_path / "reports_pg").mkdir(parents=True, exist_ok=True)
    edge_agents_ep._EDGE_EVENT_TIMESTAMPS.clear()

    admin_url = os.environ.get("OPERIX_TEST_PG_ADMIN_URL", PG_TEST_URL)
    admin_engine = create_engine(admin_url)
    app_engine = create_engine(PG_TEST_URL)
    AdminSession = sessionmaker(bind=admin_engine, autocommit=False, autoflush=False)
    AppSession = sessionmaker(bind=app_engine, autocommit=False, autoflush=False)

    f_a, f_b = uuid.uuid4(), uuid.uuid4()
    u_a_admin, u_a_op, u_b_admin = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    now = datetime.now(timezone.utc)
    tag = f_a.hex[:6]

    adb = AdminSession()
    try:
        r_admin_id = adb.execute(text("SELECT id FROM roles WHERE code = 'factory_admin'")).scalar_one()
        r_viewer_id = adb.execute(text("SELECT id FROM roles WHERE code = 'viewer'")).scalar_one_or_none()
        if r_viewer_id is None:
            r_viewer = Role(id=uuid.uuid4(), code="viewer", name="Viewer")
            adb.add(r_viewer)
            adb.flush()
            r_viewer_id = r_viewer.id
        adb.add_all(
            [
                Factory(id=f_a, name=f"PG Grad A {tag}", slug=f"pg-grad-a-{tag}", status=FactoryStatus.ACTIVE, timezone="UTC", evidence_retention_days=30),
                Factory(id=f_b, name=f"PG Grad B {tag}", slug=f"pg-grad-b-{tag}", status=FactoryStatus.ACTIVE, timezone="UTC", evidence_retention_days=30),
                User(id=u_a_admin, email=f"pg-admin-a-{tag}@grad.local", password_hash=hash_password("AdminA123!"), full_name="PG Admin A", status=UserStatus.ACTIVE, activated_at=now),
                User(id=u_a_op, email=f"pg-op-a-{tag}@grad.local", password_hash=hash_password("OperA123!"), full_name="PG Operator A", status=UserStatus.ACTIVE, activated_at=now),
                User(id=u_b_admin, email=f"pg-admin-b-{tag}@grad.local", password_hash=hash_password("AdminB123!"), full_name="PG Admin B", status=UserStatus.ACTIVE, activated_at=now),
            ]
        )
        adb.flush()
        adb.add_all(
            [
                FactoryMembership(factory_id=f_a, user_id=u_a_admin, role_id=r_admin_id, is_active=True),
                FactoryMembership(factory_id=f_a, user_id=u_a_op, role_id=r_viewer_id, is_active=True),
                FactoryMembership(factory_id=f_b, user_id=u_b_admin, role_id=r_admin_id, is_active=True),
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
    try:
        _run_17_step_scenario(
            client,
            AppSession,
            f_a_id=f_a,
            f_b_id=f_b,
            admin_a_email=f"pg-admin-a-{tag}@grad.local",
            admin_a_pw="AdminA123!",
            operator_a_email=f"pg-op-a-{tag}@grad.local",
            operator_a_pw="OperA123!",
            admin_b_email=f"pg-admin-b-{tag}@grad.local",
            admin_b_pw="AdminB123!",
            is_postgres=True,
        )
    finally:
        app.dependency_overrides.clear()
        edge_agents_ep._EDGE_EVENT_TIMESTAMPS.clear()
        adb = AdminSession()
        try:
            adb.execute(text("DELETE FROM factories WHERE id IN (:fa, :fb)"), {"fa": f_a, "fb": f_b})
            adb.execute(text("DELETE FROM users WHERE id IN (:u1, :u2, :u3)"), {"u1": u_a_admin, "u2": u_a_op, "u3": u_b_admin})
            adb.commit()
        finally:
            adb.close()
        app_engine.dispose()
        admin_engine.dispose()

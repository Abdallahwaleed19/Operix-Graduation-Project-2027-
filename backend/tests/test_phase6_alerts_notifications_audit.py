"""
tests/test_phase6_alerts_notifications_audit.py
Comprehensive verification of Phase 6:
  A. Alert read/unread, unread-count, mark-all-read
  B. Alert-level acknowledge & resolve distinct from AlertStatus and IncidentState + RBAC
  C. NotificationDeliveryService (dashboard, email, telegram, retries, idempotency, parent AlertStatus)
  D. Notification Target CRUD (/api/v1/factories/current/notification-targets) + RBAC + tenant isolation
  E. General Audit Logs (/api/v1/audit-logs) + RBAC + actor/action/resource recording
"""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import get_db
from app.core.security import create_access_token, hash_password
from app.main import create_application
from app.models.audit import AuditLog
from app.models.base import Base
from app.models.enums import (
    AlertStatus,
    DeliveryStatus,
    EventType,
    FactoryStatus,
    IncidentState,
    NotificationChannel,
    SeverityLevel,
    UserStatus,
)
from app.models.incidents import Alert, AlertDelivery, Event, Incident, NotificationTarget
from app.models.operational import Camera, Department, MonitoringZone, SafetyRule, Sensor
from app.models.tenant import Factory, FactoryMembership, Role, User
from app.services.notification_delivery_service import NotificationDeliveryService


@pytest.fixture()
def phase6_env(tmp_path):
    db_file = tmp_path / "phase6_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(
        bind=engine,
        tables=[
            Factory.__table__,
            Role.__table__,
            User.__table__,
            FactoryMembership.__table__,
            Department.__table__,
            Camera.__table__,
            Sensor.__table__,
            MonitoringZone.__table__,
            SafetyRule.__table__,
            Incident.__table__,
            Event.__table__,
            Alert.__table__,
            NotificationTarget.__table__,
            AlertDelivery.__table__,
            AuditLog.__table__,
        ],
    )
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    f1_id = uuid.uuid4()
    f2_id = uuid.uuid4()
    admin1_id = uuid.uuid4()
    viewer1_id = uuid.uuid4()
    sup1_id = uuid.uuid4()
    admin2_id = uuid.uuid4()
    now = datetime.now(timezone.utc)

    db = SessionLocal()
    try:
        r_admin = Role(id=uuid.uuid4(), code="factory_admin", name="Factory Admin")
        r_sup = Role(id=uuid.uuid4(), code="safety_supervisor", name="Safety Supervisor")
        r_viewer = Role(id=uuid.uuid4(), code="viewer", name="Viewer")
        db.add_all([r_admin, r_sup, r_viewer])
        db.add_all([
            Factory(id=f1_id, name="Plant 1", slug="plant-1", status=FactoryStatus.ACTIVE),
            Factory(id=f2_id, name="Plant 2", slug="plant-2", status=FactoryStatus.ACTIVE),
            User(id=admin1_id, email="a1@p6.local", password_hash=hash_password("Pass123!"), full_name="Admin 1", status=UserStatus.ACTIVE, activated_at=now),
            User(id=sup1_id, email="s1@p6.local", password_hash=hash_password("Pass123!"), full_name="Sup 1", status=UserStatus.ACTIVE, activated_at=now),
            User(id=viewer1_id, email="v1@p6.local", password_hash=hash_password("Pass123!"), full_name="Viewer 1", status=UserStatus.ACTIVE, activated_at=now),
            User(id=admin2_id, email="a2@p6.local", password_hash=hash_password("Pass123!"), full_name="Admin 2", status=UserStatus.ACTIVE, activated_at=now),
        ])
        db.flush()
        db.add_all([
            FactoryMembership(factory_id=f1_id, user_id=admin1_id, role_id=r_admin.id, is_active=True),
            FactoryMembership(factory_id=f1_id, user_id=sup1_id, role_id=r_sup.id, is_active=True),
            FactoryMembership(factory_id=f1_id, user_id=viewer1_id, role_id=r_viewer.id, is_active=True),
            FactoryMembership(factory_id=f2_id, user_id=admin2_id, role_id=r_admin.id, is_active=True),
        ])
        inc1_id = uuid.uuid4()
        inc2_id = uuid.uuid4()
        a1_id = uuid.uuid4()
        a2_id = uuid.uuid4()
        a_other_id = uuid.uuid4()
        inc1 = Incident(id=inc1_id, factory_id=f1_id, incident_type=EventType.PPE_VIOLATION, severity=SeverityLevel.HIGH, state=IncidentState.DETECTED)
        inc2 = Incident(id=inc2_id, factory_id=f2_id, incident_type=EventType.FALL, severity=SeverityLevel.CRITICAL, state=IncidentState.DETECTED)
        db.add_all([inc1, inc2])
        db.flush()
        a1 = Alert(id=a1_id, factory_id=f1_id, incident_id=inc1_id, severity=SeverityLevel.HIGH, message="Missing helmet alert", status=AlertStatus.PENDING)
        a2 = Alert(id=a2_id, factory_id=f1_id, incident_id=inc1_id, severity=SeverityLevel.MEDIUM, message="Missing vest alert", status=AlertStatus.PENDING)
        a_other = Alert(id=a_other_id, factory_id=f2_id, incident_id=inc2_id, severity=SeverityLevel.CRITICAL, message="Factory 2 secret alert", status=AlertStatus.PENDING)
        db.add_all([a1, a2, a_other])
        db.commit()
    finally:
        db.close()

    app = create_application()

    def _override_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)

    def _hdr(uid: uuid.UUID, fid: uuid.UUID, role: str) -> dict:
        tok = create_access_token({"sub": str(uid), "factory_id": str(fid), "role": role})
        return {"Authorization": f"Bearer {tok}", "X-Factory-Id": str(fid)}

    yield {
        "client": client,
        "SessionLocal": SessionLocal,
        "f1_id": f1_id,
        "f2_id": f2_id,
        "inc1_id": inc1_id,
        "a1_id": a1_id,
        "a2_id": a2_id,
        "a_other_id": a_other_id,
        "admin1_hdr": _hdr(admin1_id, f1_id, "factory_admin"),
        "sup1_hdr": _hdr(sup1_id, f1_id, "safety_supervisor"),
        "viewer1_hdr": _hdr(viewer1_id, f1_id, "viewer"),
        "admin2_hdr": _hdr(admin2_id, f2_id, "factory_admin"),
    }
    engine.dispose()


def test_alert_read_unread_lifecycle_rbac_and_audit(phase6_env):
    c = phase6_env["client"]
    a1 = str(phase6_env["a1_id"])
    a2 = str(phase6_env["a2_id"])
    a_other = str(phase6_env["a_other_id"])

    # Unread count starts at 2 for Factory 1
    r = c.get("/api/v1/alerts/unread-count", headers=phase6_env["viewer1_hdr"])
    assert r.status_code == 200
    assert r.json()["data"]["unread_count"] == 2

    # Viewer can mark alert read, but CANNOT acknowledge or resolve
    r_read = c.patch(f"/api/v1/alerts/{a1}/read", headers=phase6_env["viewer1_hdr"])
    assert r_read.status_code == 200
    assert r_read.json()["data"]["is_read"] is True
    assert r_read.json()["data"]["lifecycle_state"] == "open"

    assert c.patch(f"/api/v1/alerts/{a1}/acknowledge", headers=phase6_env["viewer1_hdr"]).status_code == 403
    assert c.patch(f"/api/v1/alerts/{a1}/resolve", headers=phase6_env["viewer1_hdr"]).status_code == 403

    # Supervisor acknowledges and resolves alert without altering parent incident state
    r_ack = c.patch(f"/api/v1/alerts/{a1}/acknowledge", headers=phase6_env["sup1_hdr"])
    assert r_ack.status_code == 200
    assert r_ack.json()["data"]["lifecycle_state"] == "acknowledged"
    assert r_ack.json()["data"]["status"] == "pending"  # delivery status remains distinct

    r_res = c.patch(
        f"/api/v1/alerts/{a1}/resolve",
        json={"resolution_note": "Operator notified on floor"},
        headers=phase6_env["sup1_hdr"],
    )
    assert r_res.status_code == 200
    assert r_res.json()["data"]["lifecycle_state"] == "resolved"
    assert r_res.json()["data"]["resolution_note"] == "Operator notified on floor"

    # Cannot acknowledge already resolved alert
    assert c.patch(f"/api/v1/alerts/{a1}/acknowledge", headers=phase6_env["sup1_hdr"]).status_code == 400

    # Cross-factory alert mutation rejected with 404
    assert c.patch(f"/api/v1/alerts/{a_other}/read", headers=phase6_env["admin1_hdr"]).status_code == 404

    # Mark all read closes remaining unread alert a2
    r_all = c.post("/api/v1/alerts/mark-all-read", headers=phase6_env["admin1_hdr"])
    assert r_all.status_code == 200
    assert r_all.json()["data"]["updated_count"] == 1
    assert c.get("/api/v1/alerts/unread-count", headers=phase6_env["admin1_hdr"]).json()["data"]["unread_count"] == 0

    # Filter list by is_read & lifecycle_state
    r_filt = c.get("/api/v1/alerts?lifecycle_state=resolved", headers=phase6_env["admin1_hdr"])
    assert r_filt.status_code == 200
    assert r_filt.json()["data"]["total"] == 1
    assert r_filt.json()["data"]["items"][0]["id"] == a1

    # Audit logs recorded actions; Viewer/Supervisor denied 403, Admin allowed 200
    assert c.get("/api/v1/audit-logs", headers=phase6_env["viewer1_hdr"]).status_code == 403
    assert c.get("/api/v1/audit-logs", headers=phase6_env["sup1_hdr"]).status_code == 403
    r_audit = c.get("/api/v1/audit-logs", headers=phase6_env["admin1_hdr"])
    assert r_audit.status_code == 200
    actions = {item["action"] for item in r_audit.json()["data"]["items"]}
    assert {"alert.mark_read", "alert.acknowledge", "alert.resolve", "alert.mark_all_read"}.issubset(actions)
    # Factory 2 sees 0 Factory 1 audit logs
    assert c.get("/api/v1/audit-logs", headers=phase6_env["admin2_hdr"]).json()["data"]["total"] == 0


def test_notification_targets_crud_and_isolation(phase6_env):
    c = phase6_env["client"]

    # Viewer/Supervisor cannot create targets
    payload = {
        "label": "Safety Ops Telegram",
        "channel": "telegram",
        "address": "123456789",
        "min_severity": "high",
        "is_enabled": True,
    }
    assert c.post("/api/v1/factories/current/notification-targets", json=payload, headers=phase6_env["viewer1_hdr"]).status_code == 403
    assert c.post("/api/v1/factories/current/notification-targets", json=payload, headers=phase6_env["sup1_hdr"]).status_code == 403

    # Admin creates target
    r_create = c.post("/api/v1/factories/current/notification-targets", json=payload, headers=phase6_env["admin1_hdr"])
    assert r_create.status_code == 201
    tid = r_create.json()["data"]["id"]

    # List returns target for F1, empty for F2
    assert c.get("/api/v1/factories/current/notification-targets", headers=phase6_env["admin1_hdr"]).json()["data"]["total"] == 1
    assert c.get("/api/v1/factories/current/notification-targets", headers=phase6_env["admin2_hdr"]).json()["data"]["total"] == 0

    # Cross-factory update/delete returns 404
    assert c.patch(f"/api/v1/factories/current/notification-targets/{tid}", json={"is_enabled": False}, headers=phase6_env["admin2_hdr"]).status_code == 404
    assert c.delete(f"/api/v1/factories/current/notification-targets/{tid}", headers=phase6_env["admin2_hdr"]).status_code == 404

    # Admin updates and deletes target
    r_upd = c.patch(f"/api/v1/factories/current/notification-targets/{tid}", json={"is_enabled": False, "label": "Ops TG Updated"}, headers=phase6_env["admin1_hdr"])
    assert r_upd.status_code == 200
    assert r_upd.json()["data"]["is_enabled"] is False
    assert r_upd.json()["data"]["label"] == "Ops TG Updated"

    r_del = c.delete(f"/api/v1/factories/current/notification-targets/{tid}", headers=phase6_env["admin1_hdr"])
    assert r_del.status_code == 200
    assert c.get("/api/v1/factories/current/notification-targets", headers=phase6_env["admin1_hdr"]).json()["data"]["total"] == 0


def test_notification_delivery_idempotency_retries_smtp_and_telegram(phase6_env, monkeypatch):
    db = phase6_env["SessionLocal"]()
    f1 = phase6_env["f1_id"]
    a1 = phase6_env["a1_id"]
    try:
        t_dash = NotificationTarget(id=uuid.uuid4(), factory_id=f1, label="Dash", channel=NotificationChannel.DASHBOARD, address="dashboard", min_severity=SeverityLevel.LOW)
        t_email = NotificationTarget(id=uuid.uuid4(), factory_id=f1, label="Safety Email", channel=NotificationChannel.EMAIL, address="ops@factory.local", min_severity=SeverityLevel.HIGH)
        t_tg = NotificationTarget(id=uuid.uuid4(), factory_id=f1, label="Safety TG", channel=NotificationChannel.TELEGRAM, address="-100999", min_severity=SeverityLevel.HIGH)
        db.add_all([t_dash, t_email, t_tg])
        db.flush()

        d_dash = AlertDelivery(id=uuid.uuid4(), factory_id=f1, alert_id=a1, target_id=t_dash.id, channel=NotificationChannel.DASHBOARD, status=DeliveryStatus.QUEUED)
        d_email = AlertDelivery(id=uuid.uuid4(), factory_id=f1, alert_id=a1, target_id=t_email.id, channel=NotificationChannel.EMAIL, status=DeliveryStatus.QUEUED)
        d_tg = AlertDelivery(id=uuid.uuid4(), factory_id=f1, alert_id=a1, target_id=t_tg.id, channel=NotificationChannel.TELEGRAM, status=DeliveryStatus.QUEUED)
        db.add_all([d_dash, d_email, d_tg])
        db.commit()

        from app.core.config import settings
        monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "fake-bot-token")

        fake_tg_resp = MagicMock(status_code=200)
        fake_tg_resp.json.return_value = {"ok": True, "result": {"message_id": 777}}

        # First attempt: dashboard succeeds, email fails (retryable), telegram succeeds
        with patch("app.services.notification_delivery_service.EmailService.is_configured", return_value=True), \
             patch("app.services.notification_delivery_service.EmailService.send_email", return_value=False) as mock_email, \
             patch("app.services.notification_delivery_service.httpx.post", return_value=fake_tg_resp) as mock_tg:
            s1 = NotificationDeliveryService.dispatch_pending_for_factory(db, factory_id=f1, alert_id=a1, max_retries=2)
            assert s1 == {"processed": 3, "sent": 2, "failed": 1, "abandoned": 0}
            assert mock_email.call_count == 1
            assert mock_tg.call_count == 1

            # Second attempt: only failed email retries -> reaches max_retries=2 -> ABANDONED; sent rows NOT resent (idempotent)
            s2 = NotificationDeliveryService.dispatch_pending_for_factory(db, factory_id=f1, alert_id=a1, max_retries=2)
            assert s2 == {"processed": 1, "sent": 0, "failed": 0, "abandoned": 1}
            assert mock_tg.call_count == 1  # idempotent: Telegram was NOT re-sent

            # Third attempt: nothing pending/retryable left
            s3 = NotificationDeliveryService.dispatch_pending_for_factory(db, factory_id=f1, alert_id=a1, max_retries=2)
            assert s3 == {"processed": 0, "sent": 0, "failed": 0, "abandoned": 0}

        db.refresh(d_dash)
        db.refresh(d_email)
        db.refresh(d_tg)
        alert_obj = db.get(Alert, a1)
        assert d_dash.status == DeliveryStatus.SENT
        assert d_tg.status == DeliveryStatus.SENT and d_tg.provider_ref == "tg:777"
        assert d_email.status == DeliveryStatus.ABANDONED and d_email.attempt_count == 2
        assert alert_obj.status == AlertStatus.DISPATCHED
        assert alert_obj.dispatched_at is not None
    finally:
        db.close()


def test_automatic_background_dispatch_on_event_ingest(phase6_env, monkeypatch):
    """Verify EventService automatically schedules NotificationDeliveryService.run_background_dispatch post-commit."""
    from sqlalchemy import select
    from app.core.config import settings
    from app.services import notification_delivery_service as nds_mod

    monkeypatch.setattr(nds_mod, "SessionLocal", phase6_env["SessionLocal"])
    f1 = phase6_env["f1_id"]
    f2 = phase6_env["f2_id"]

    db = phase6_env["SessionLocal"]()
    try:
        rule = SafetyRule(
            id=uuid.uuid4(),
            factory_id=f1,
            name="Auto Dispatch Fall Rule",
            event_type=EventType.FALL,
            severity=SeverityLevel.CRITICAL,
            notify=True,
            is_enabled=True,
        )
        target = NotificationTarget(
            id=uuid.uuid4(),
            factory_id=f1,
            label="Control Room Dashboard",
            channel=NotificationChannel.DASHBOARD,
            address="dashboard",
            min_severity=SeverityLevel.HIGH,
            is_enabled=True,
        )
        db.add_all([rule, target])
        db.commit()
    finally:
        db.close()

    # Override DEFAULT_FACTORY_ID so CV camera key scopes to f1
    monkeypatch.setattr(settings, "DEFAULT_FACTORY_ID", f1)
    c = phase6_env["client"]
    ev_id = str(uuid.uuid4())
    resp = c.post(
        "/api/v1/events/ingest",
        json={
            "event_id": ev_id,
            "event_type": "potential_fall",
            "event_state": "started",
            "module": "fall_detection",
            "camera_id": "cam_auto_dispatch",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "confidence": 0.94,
        },
        headers={"X-Camera-Key": settings.DEFAULT_CV_API_KEY},
    )
    assert resp.status_code == 201
    assert resp.json()["data"]["should_notify"] is True

    # TestClient executes FastAPI BackgroundTasks before returning: delivery must already be SENT
    db_verify = phase6_env["SessionLocal"]()
    try:
        alerts = db_verify.execute(
            select(Alert).where(Alert.factory_id == f1, Alert.message.like("%fall detected%"))
        ).scalars().all()
        assert len(alerts) == 1
        assert alerts[0].status == AlertStatus.DISPATCHED
        assert alerts[0].dispatched_at is not None

        deliveries = db_verify.execute(
            select(AlertDelivery).where(AlertDelivery.factory_id == f1, AlertDelivery.alert_id == alerts[0].id)
        ).scalars().all()
        assert len(deliveries) == 1
        assert deliveries[0].status == DeliveryStatus.SENT
        assert deliveries[0].attempt_count == 1

        # Tenant isolation: Factory 2 has zero deliveries
        f2_deliveries = db_verify.execute(
            select(AlertDelivery).where(AlertDelivery.factory_id == f2)
        ).scalars().all()
        assert len(f2_deliveries) == 0
    finally:
        db_verify.close()


def test_telegram_transport_error_redacts_bot_token(phase6_env, monkeypatch):
    """Verify Telegram bot token never leaks into AlertDelivery.error_detail on transport failures."""
    from app.core.config import settings

    secret_token = "999999:SUPER-SECRET-TG-TOKEN-XYZ"
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", secret_token)

    db = phase6_env["SessionLocal"]()
    f1 = phase6_env["f1_id"]
    a2 = phase6_env["a2_id"]
    try:
        target = NotificationTarget(
            id=uuid.uuid4(),
            factory_id=f1,
            label="Ops TG",
            channel=NotificationChannel.TELEGRAM,
            address="-100123",
            min_severity=SeverityLevel.LOW,
            is_enabled=True,
        )
        db.add(target)
        db.flush()
        delivery = AlertDelivery(
            id=uuid.uuid4(),
            factory_id=f1,
            alert_id=a2,
            target_id=target.id,
            channel=NotificationChannel.TELEGRAM,
            status=DeliveryStatus.QUEUED,
        )
        db.add(delivery)
        db.commit()

        with patch(
            "app.services.notification_delivery_service.httpx.post",
            side_effect=RuntimeError(f"Connection failed for https://api.telegram.org/bot{secret_token}/sendMessage"),
        ):
            NotificationDeliveryService.dispatch_pending_for_factory(db, factory_id=f1, alert_id=a2, max_retries=2)
            db.commit()

        db.refresh(delivery)
        assert delivery.status == DeliveryStatus.FAILED
        assert delivery.error_detail is not None
        assert secret_token not in delivery.error_detail
        assert "[REDACTED]" in delivery.error_detail
    finally:
        db.close()

"""
tests/test_postgresql_force_rls.py
Phase 4.1A.1: Isolated PostgreSQL FORCE ROW LEVEL SECURITY & Event Lifecycle Verification.

Skipped automatically unless OPERIX_TEST_PG_URL is set to an isolated PostgreSQL
test database (using a NOSUPERUSER / NOBYPASSRLS role) with Operix_Core_MVP_schema.sql
and Alembic migrations applied.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import os
from unittest.mock import AsyncMock, patch
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.api.v1.endpoints import edge_agents as edge_agents_ep
from app.core.database import get_db, set_tenant_context
from app.main import create_application
from app.models.edge import CameraDiscoverySession, DiscoveredCamera, EdgeAgent
from app.models.enums import AlertStatus, DeliveryStatus, EventType, FactoryStatus, IncidentState, NotificationChannel, SeverityLevel, SourceStatus
from app.models.incidents import Alert, AlertDelivery, Event, Incident, NotificationTarget
from app.models.operational import Camera, SafetyRule
from app.models.tenant import Factory

PG_TEST_URL = os.environ.get("OPERIX_TEST_PG_URL", "").strip()

pytestmark = pytest.mark.skipif(
    not PG_TEST_URL,
    reason="OPERIX_TEST_PG_URL not set; skipping live PostgreSQL FORCE RLS tests.",
)


def _hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@pytest.fixture()
def pg_rls_env():
    # Admin engine (table owner / superuser) ONLY for seeding & cleanup
    admin_url = os.environ.get("OPERIX_TEST_PG_ADMIN_URL", PG_TEST_URL)
    admin_engine = create_engine(admin_url)
    app_engine = create_engine(PG_TEST_URL)
    AppSession = sessionmaker(bind=app_engine, autocommit=False, autoflush=False)
    AdminSession = sessionmaker(bind=admin_engine, autocommit=False, autoflush=False)

    f1_id = uuid.uuid4()
    f2_id = uuid.uuid4()
    agent1_id = uuid.uuid4()
    agent1_key = "pg-rls-agent-key-1"
    agent2_id = uuid.uuid4()
    agent2_key = "pg-rls-agent-key-2"
    cam1_id = uuid.uuid4()
    cam2_id = uuid.uuid4()
    rule1_id = uuid.uuid4()
    fall_rule_id = uuid.uuid4()
    target1_id = uuid.uuid4()

    adb = AdminSession()
    try:
        adb.add_all(
            [
                Factory(
                    id=f1_id,
                    name=f"PG-Plant-1-{f1_id.hex[:6]}",
                    slug=f"pg-plant-1-{f1_id.hex[:6]}",
                    status=FactoryStatus.ACTIVE,
                    timezone="UTC",
                    evidence_retention_days=30,
                ),
                Factory(
                    id=f2_id,
                    name=f"PG-Plant-2-{f2_id.hex[:6]}",
                    slug=f"pg-plant-2-{f2_id.hex[:6]}",
                    status=FactoryStatus.ACTIVE,
                    timezone="UTC",
                    evidence_retention_days=30,
                ),
            ]
        )
        adb.flush()
        adb.add_all(
            [
                EdgeAgent(
                    id=agent1_id,
                    factory_id=f1_id,
                    name=f"PG-Edge-1-{f1_id.hex[:6]}",
                    agent_key_hash=_hash_key(agent1_key),
                    status="online",
                    is_active=True,
                ),
                EdgeAgent(
                    id=agent2_id,
                    factory_id=f2_id,
                    name=f"PG-Edge-2-{f2_id.hex[:6]}",
                    agent_key_hash=_hash_key(agent2_key),
                    status="online",
                    is_active=True,
                ),
                Camera(
                    id=cam1_id,
                    factory_id=f1_id,
                    name=f"PG-Cam-1-{cam1_id.hex[:6]}",
                    current_ip="192.168.10.10",
                    stream_url_ref="rtsp://192.168.10.10:554/stream1",
                    status=SourceStatus.AVAILABLE,
                    is_active=True,
                ),
                Camera(
                    id=cam2_id,
                    factory_id=f2_id,
                    name=f"PG-Cam-2-{cam2_id.hex[:6]}",
                    current_ip="192.168.20.10",
                    stream_url_ref="rtsp://192.168.20.10:554/stream1",
                    status=SourceStatus.AVAILABLE,
                    is_active=True,
                ),
                SafetyRule(
                    id=rule1_id,
                    factory_id=f1_id,
                    name="PG PPE Rule",
                    event_type=EventType.PPE_VIOLATION,
                    severity=SeverityLevel.HIGH,
                    min_confidence=0.5,
                    notify=True,
                    is_enabled=True,
                ),
                SafetyRule(
                    id=fall_rule_id,
                    factory_id=f1_id,
                    name="PG Fall Rule",
                    event_type=EventType.FALL,
                    severity=SeverityLevel.CRITICAL,
                    min_confidence=0.4,
                    notify=True,
                    is_enabled=True,
                ),
                NotificationTarget(
                    id=target1_id,
                    factory_id=f1_id,
                    label="PG Safety Ops",
                    channel=NotificationChannel.DASHBOARD,
                    address="pg-ops",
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
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_get_db
    edge_agents_ep._EDGE_EVENT_TIMESTAMPS.clear()
    client = TestClient(app)

    yield {
        "client": client,
        "AppSession": AppSession,
        "AdminSession": AdminSession,
        "f1_id": f1_id,
        "f2_id": f2_id,
        "agent1_id": agent1_id,
        "agent1_key": agent1_key,
        "agent2_id": agent2_id,
        "agent2_key": agent2_key,
        "cam1_id": cam1_id,
        "cam2_id": cam2_id,
        "rule1_id": rule1_id,
    }

    edge_agents_ep._EDGE_EVENT_TIMESTAMPS.clear()
    app.dependency_overrides.clear()

    # Clean up test factories (cascades to all factory-scoped rows)
    adb = AdminSession()
    try:
        adb.execute(text("DELETE FROM factories WHERE id IN (:f1, :f2)"), {"f1": f1_id, "f2": f2_id})
        adb.commit()
    finally:
        adb.close()
    app_engine.dispose()
    admin_engine.dispose()


def _agent_headers(agent_id: uuid.UUID, key: str) -> dict[str, str]:
    return {"X-Agent-Id": str(agent_id), "X-Agent-Key": key}


def _sample_event(camera_id: uuid.UUID, event_type: str = "ppe_violation", **overrides) -> dict:
    payload = {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "event_state": "started",
        "module": "ppe_detection",
        "camera_id": str(camera_id),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "frame_index": 5,
        "frame_size": [1920, 1080],
        "bbox": [480.0, 270.0, 960.0, 540.0],
        "track_id": 1,
        "confidence": 0.92,
        "attributes": {"violation": "Hardhat_Not_Worn"},
    }
    payload.update(overrides)
    return payload


def test_pg_force_rls_enabled_and_non_bypass_role(pg_rls_env):
    s = pg_rls_env["AppSession"]()
    try:
        role_row = s.execute(
            text("SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        ).fetchone()
        assert role_row is not None
        assert role_row.rolsuper is False, "Test role must not be SUPERUSER"
        assert role_row.rolbypassrls is False, "Test role must not have BYPASSRLS"

        for tbl in ("events", "incidents", "alerts", "alert_deliveries", "safety_rules", "cameras", "edge_agents"):
            rls_row = s.execute(
                text("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = :t"),
                {"t": tbl},
            ).fetchone()
            assert rls_row is not None, f"Missing table {tbl}"
            assert rls_row.relrowsecurity is True, f"RLS not enabled on {tbl}"
            assert rls_row.relforcerowsecurity is True, f"FORCE RLS not enabled on {tbl}"
    finally:
        s.close()


def test_pg_rls_cross_factory_isolation_and_no_context_leak(pg_rls_env):
    client = pg_rls_env["client"]
    f1_id = pg_rls_env["f1_id"]
    f2_id = pg_rls_env["f2_id"]

    payload = _sample_event(pg_rls_env["cam1_id"])
    r = client.post(
        "/api/v1/edge/agent/events",
        json=payload,
        headers=_agent_headers(pg_rls_env["agent1_id"], pg_rls_env["agent1_key"]),
    )
    assert r.status_code == 201
    ev_id = payload["event_id"]

    # 1. Factory A sees its own event via GET /events and GET /events/{id}
    r_f1_list = client.get("/api/v1/events", headers={"X-Factory-Id": str(f1_id)})
    assert r_f1_list.status_code == 200
    assert any(item["id"] == ev_id for item in r_f1_list.json()["data"])

    r_f1_one = client.get(f"/api/v1/events/{ev_id}", headers={"X-Factory-Id": str(f1_id)})
    assert r_f1_one.status_code == 200
    assert r_f1_one.json()["data"]["id"] == ev_id

    # 2. Factory B cannot see Factory A's event
    r_f2_list = client.get("/api/v1/events", headers={"X-Factory-Id": str(f2_id)})
    assert r_f2_list.status_code == 200
    assert not any(item["id"] == ev_id for item in r_f2_list.json()["data"])

    r_f2_one = client.get(f"/api/v1/events/{ev_id}", headers={"X-Factory-Id": str(f2_id)})
    assert r_f2_one.status_code == 404

    # 3. Missing tenant context exposes 0 rows and commit/rollback clear is_local=true context
    s = pg_rls_env["AppSession"]()
    try:
        # No context -> 0 rows
        assert s.query(Event).count() == 0

        # Set context for f1 -> visible in same transaction
        set_tenant_context(s, factory_id=f1_id)
        assert s.query(Event).filter(Event.id == uuid.UUID(ev_id)).count() == 1

        # Commit ends transaction -> context must NOT leak into next transaction
        s.commit()
        assert s.execute(text("SELECT current_setting('app.factory_id', true)")).scalar() in (None, "")
        assert s.query(Event).count() == 0

        # Rollback also clears context cleanly
        set_tenant_context(s, factory_id=f1_id)
        assert s.query(Event).filter(Event.id == uuid.UUID(ev_id)).count() == 1
        s.rollback()
        assert s.execute(text("SELECT current_setting('app.factory_id', true)")).scalar() in (None, "")
        assert s.query(Event).count() == 0
    finally:
        s.close()


def test_pg_event_lifecycle_incident_alert_dedup_and_fall_states(pg_rls_env):
    client = pg_rls_env["client"]
    f1_id = pg_rls_env["f1_id"]
    headers = _agent_headers(pg_rls_env["agent1_id"], pg_rls_env["agent1_key"])

    # Fall started -> ongoing -> ended -> duplicate
    ev_start = _sample_event(
        pg_rls_env["cam1_id"],
        event_type="potential_fall",
        event_state="started",
        module="fall_detection",
        attributes={"fall_duration_s": 0.3},
    )
    ev_ongoing = _sample_event(
        pg_rls_env["cam1_id"],
        event_type="potential_fall",
        event_state="ongoing",
        module="fall_detection",
        attributes={"fall_duration_s": 1.5},
    )
    ev_ended = _sample_event(
        pg_rls_env["cam1_id"],
        event_type="potential_fall",
        event_state="ended",
        module="fall_detection",
        attributes={"fall_duration_s": 3.0},
    )

    with patch("app.services.event_service.ws_manager.broadcast_to_factory", new_callable=AsyncMock) as mock_ws:
        mock_ws.return_value = 1
        r1 = client.post("/api/v1/edge/agent/events", json=ev_start, headers=headers)
        r_dup = client.post("/api/v1/edge/agent/events", json=ev_start, headers=headers)
        r2 = client.post("/api/v1/edge/agent/events", json=ev_ongoing, headers=headers)
        r3 = client.post("/api/v1/edge/agent/events", json=ev_ended, headers=headers)

    assert r1.status_code == 201 and r1.json()["data"]["status"] == "ingested"
    assert r_dup.status_code == 201 and r_dup.json()["data"]["status"] == "duplicate_ignored"
    assert r2.status_code == 201 and r2.json()["data"]["status"] == "ingested"
    assert r3.status_code == 201 and r3.json()["data"]["status"] == "ingested"

    # Non-matching confidence creates Event only, 0 Incidents / Alerts
    ev_low = _sample_event(pg_rls_env["cam1_id"], confidence=0.1)
    r_low = client.post("/api/v1/edge/agent/events", json=ev_low, headers=headers)
    assert r_low.status_code == 201
    assert r_low.json()["data"]["matched_rules_count"] == 0

    s = pg_rls_env["AppSession"]()
    try:
        set_tenant_context(s, factory_id=f1_id)
        fall_events = s.query(Event).filter(Event.event_type == EventType.FALL).all()
        assert len(fall_events) == 3
        inc_ids = {e.incident_id for e in fall_events}
        assert len(inc_ids) == 1 and None not in inc_ids

        incidents = s.query(Incident).filter(Incident.incident_type == EventType.FALL).all()
        assert len(incidents) == 1
        assert incidents[0].state == IncidentState.RESOLVED
        assert incidents[0].resolved_at is not None
        alerts = s.query(Alert).filter(Alert.incident_id == incidents[0].id).all()
        assert len(alerts) == 1
        assert alerts[0].status == AlertStatus.PENDING
        deliveries = s.query(AlertDelivery).filter(AlertDelivery.alert_id == alerts[0].id).all()
        assert len(deliveries) == 1
        assert deliveries[0].status == DeliveryStatus.QUEUED

        # Non-matching event has no incident
        low_ev = s.get(Event, uuid.UUID(ev_low["event_id"]))
        assert low_ev is not None
        assert low_ev.incident_id is None
        assert s.query(Incident).count() == 1
        assert s.query(Alert).count() == 1
    finally:
        s.close()


def test_pg_rollback_and_no_ws_on_failure(pg_rls_env, monkeypatch):
    from app.services.event_service import EventService

    client = pg_rls_env["client"]
    f1_id = pg_rls_env["f1_id"]
    headers = _agent_headers(pg_rls_env["agent1_id"], pg_rls_env["agent1_key"])

    def _fail_lifecycle(*args, **kwargs):
        raise RuntimeError("forced lifecycle rollback")

    monkeypatch.setattr(EventService, "_process_matched_rule_lifecycle", _fail_lifecycle)

    with patch("app.services.event_service.ws_manager.broadcast_to_factory", new_callable=AsyncMock) as mock_ws:
        with pytest.raises(RuntimeError, match="forced lifecycle rollback"):
            client.post("/api/v1/edge/agent/events", json=_sample_event(pg_rls_env["cam1_id"]), headers=headers)
        assert mock_ws.call_count == 0

    s = pg_rls_env["AppSession"]()
    try:
        set_tenant_context(s, factory_id=f1_id)
        assert s.query(Event).count() == 0
        assert s.query(Incident).count() == 0
        assert s.query(Alert).count() == 0
        assert s.query(AlertDelivery).count() == 0
    finally:
        s.close()


def test_pg_delete_matched_camera_preserves_discovered_row_tenant(pg_rls_env):
    """Deleting a camera referenced by discovered_cameras must nullify matched_camera_id only, not factory_id."""
    f1_id = pg_rls_env["f1_id"]
    cam_id = uuid.uuid4()
    sess_id = uuid.uuid4()
    disc_id = uuid.uuid4()

    s = pg_rls_env["AppSession"]()
    try:
        set_tenant_context(s, factory_id=f1_id)
        s.add(
            Camera(
                id=cam_id,
                factory_id=f1_id,
                name="Temp Matched Cam",
                stream_url_ref="rtsp://127.0.0.1:554/temp",
                status=SourceStatus.CONFIGURED,
                is_active=True,
            )
        )
        s.add(CameraDiscoverySession(id=sess_id, factory_id=f1_id, status="completed"))
        s.add(
            DiscoveredCamera(
                id=disc_id,
                factory_id=f1_id,
                session_id=sess_id,
                matched_camera_id=cam_id,
                ip_address="192.168.1.99",
                match_status="confirmed",
            )
        )
        s.flush()
        s.execute(text("DELETE FROM cameras WHERE id = :cid"), {"cid": str(cam_id)})
        s.commit()

        set_tenant_context(s, factory_id=f1_id)
        row = s.get(DiscoveredCamera, disc_id)
        assert row is not None
        assert row.factory_id == f1_id
        assert row.matched_camera_id is None
    finally:
        s.close()

"""
tests/test_edge_agent_events.py
Integration & security tests for Phase 3.0C:
POST /api/v1/edge/agent/events (Edge Agent authenticated AI event ingestion).
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.endpoints import edge_agents as edge_agents_ep
from app.core.database import get_db
from app.main import create_application
from app.models.base import Base
from app.models.edge import EdgeAgent
from app.models.enums import AlertStatus, DeliveryStatus, EventType, FactoryStatus, IncidentState, NotificationChannel, SeverityLevel, SourceStatus, ZoneType
from app.models.incidents import Alert, AlertDelivery, Event, Incident, NotificationTarget
from app.models.operational import Camera, Department, MonitoringZone, SafetyRule
from app.models.tenant import Factory


def _hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@pytest.fixture()
def edge_event_env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        bind=engine,
        tables=[
            Factory.__table__,
            Department.__table__,
            Camera.__table__,
            MonitoringZone.__table__,
            SafetyRule.__table__,
            EdgeAgent.__table__,
            Event.__table__,
            Incident.__table__,
            Alert.__table__,
            NotificationTarget.__table__,
            AlertDelivery.__table__,
        ],
    )
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    f1_id = uuid.UUID("aaaaaaaa-0001-0001-0001-000000000001")
    f2_id = uuid.UUID("bbbbbbbb-0002-0002-0002-000000000002")
    agent1_id = uuid.uuid4()
    agent1_key = "edge-agent-secret-key-1"
    agent2_id = uuid.uuid4()
    agent2_key = "edge-agent-secret-key-2"

    cam1_id = uuid.uuid4()
    cam1_disabled_id = uuid.uuid4()
    cam2_id = uuid.uuid4()
    zone1_id = uuid.uuid4()
    rule1_id = uuid.uuid4()

    db = TestingSession()
    db.add_all(
        [
            Factory(
                id=f1_id,
                name="Plant 1",
                slug="plant-1",
                status=FactoryStatus.ACTIVE,
                timezone="UTC",
                evidence_retention_days=30,
            ),
            Factory(
                id=f2_id,
                name="Plant 2",
                slug="plant-2",
                status=FactoryStatus.ACTIVE,
                timezone="UTC",
                evidence_retention_days=30,
            ),
            EdgeAgent(
                id=agent1_id,
                factory_id=f1_id,
                name="Edge-1",
                agent_key_hash=_hash_key(agent1_key),
                status="online",
                is_active=True,
            ),
            EdgeAgent(
                id=agent2_id,
                factory_id=f2_id,
                name="Edge-2",
                agent_key_hash=_hash_key(agent2_key),
                status="online",
                is_active=True,
            ),
            Camera(
                id=cam1_id,
                factory_id=f1_id,
                name="Cam-1",
                current_ip="192.168.1.10",
                stream_url_ref="rtsp://192.168.1.10:554/stream1",
                status=SourceStatus.AVAILABLE,
                is_active=True,
            ),
            Camera(
                id=cam1_disabled_id,
                factory_id=f1_id,
                name="Cam-1-Disabled",
                current_ip="192.168.1.11",
                stream_url_ref="rtsp://192.168.1.11:554/stream1",
                status=SourceStatus.UNAVAILABLE,
                is_active=False,
            ),
            Camera(
                id=cam2_id,
                factory_id=f2_id,
                name="Cam-2",
                current_ip="192.168.2.10",
                stream_url_ref="rtsp://192.168.2.10:554/stream1",
                status=SourceStatus.AVAILABLE,
                is_active=True,
            ),
            SafetyRule(
                id=rule1_id,
                factory_id=f1_id,
                name="PPE Violation Rule",
                event_type=EventType.PPE_VIOLATION,
                severity=SeverityLevel.HIGH,
                notify=True,
                is_enabled=True,
                min_confidence=0.5,
            ),
        ]
    )
    db.commit()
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
    edge_agents_ep._EDGE_EVENT_TIMESTAMPS.clear()

    client = TestClient(app)
    yield {
        "client": client,
        "Session": TestingSession,
        "f1_id": f1_id,
        "f2_id": f2_id,
        "agent1_id": agent1_id,
        "agent1_key": agent1_key,
        "agent2_id": agent2_id,
        "agent2_key": agent2_key,
        "cam1_id": cam1_id,
        "cam1_disabled_id": cam1_disabled_id,
        "cam2_id": cam2_id,
        "rule1_id": rule1_id,
    }

    edge_agents_ep._EDGE_EVENT_TIMESTAMPS.clear()
    app.dependency_overrides.clear()
    engine.dispose()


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
        "frame_index": 12,
        "frame_size": [1920, 1080],
        "bbox": [480.0, 270.0, 960.0, 540.0],
        "track_id": 7,
        "confidence": 0.91,
        "attributes": {"violation": "Hardhat_Not_Worn"},
    }
    payload.update(overrides)
    return payload


def test_valid_edge_agent_ppe_event_and_rule_evaluation(edge_event_env):
    client = edge_event_env["client"]
    headers = _agent_headers(edge_event_env["agent1_id"], edge_event_env["agent1_key"])
    payload = _sample_event(edge_event_env["cam1_id"])

    resp = client.post("/api/v1/edge/agent/events", json=payload, headers=headers)
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "success"
    data = body["data"]
    assert data["persisted"] is True
    assert data["status"] == "ingested"
    assert data["event_id"] == payload["event_id"]

    db = edge_event_env["Session"]()
    try:
        ev = db.query(Event).filter(Event.id == uuid.UUID(payload["event_id"])).first()
        assert ev is not None
        assert ev.factory_id == edge_event_env["f1_id"]
        assert ev.camera_id == edge_event_env["cam1_id"]
        assert ev.event_type == EventType.PPE_VIOLATION
        assert ev.rule_id == edge_event_env["rule1_id"]
        assert ev.bbox_x == pytest.approx(0.25)
        assert ev.bbox_y == pytest.approx(0.25)
        assert ev.bbox_w == pytest.approx(0.25)
        assert ev.bbox_h == pytest.approx(0.25)

        assert data["matched_rules_count"] == 1
        assert data["should_notify"] is True
        assert data["rule_id"] == str(edge_event_env["rule1_id"])
        assert ev.details["rule_evaluation"]["matched_count"] == 1
        assert ev.incident_id is not None

        incidents = db.query(Incident).filter(Incident.factory_id == edge_event_env["f1_id"]).all()
        assert len(incidents) == 1
        assert incidents[0].id == ev.incident_id
        alerts = db.query(Alert).filter(Alert.factory_id == edge_event_env["f1_id"]).all()
        assert len(alerts) == 1
        assert alerts[0].incident_id == incidents[0].id
        assert alerts[0].status == AlertStatus.PENDING
    finally:
        db.close()


def test_invalid_agent_credentials_rejected(edge_event_env):
    client = edge_event_env["client"]
    payload = _sample_event(edge_event_env["cam1_id"])

    # Wrong key
    r1 = client.post(
        "/api/v1/edge/agent/events",
        json=payload,
        headers=_agent_headers(edge_event_env["agent1_id"], "wrong-key"),
    )
    assert r1.status_code == 401

    # Missing headers
    r2 = client.post("/api/v1/edge/agent/events", json=payload)
    assert r2.status_code == 401


def test_unauthorized_disabled_and_cross_factory_camera_rejected(edge_event_env):
    client = edge_event_env["client"]
    headers = _agent_headers(edge_event_env["agent1_id"], edge_event_env["agent1_key"])

    # Non-existent camera
    r_missing = client.post(
        "/api/v1/edge/agent/events",
        json=_sample_event(uuid.uuid4()),
        headers=headers,
    )
    assert r_missing.status_code == 403

    # Disabled camera
    r_disabled = client.post(
        "/api/v1/edge/agent/events",
        json=_sample_event(edge_event_env["cam1_disabled_id"]),
        headers=headers,
    )
    assert r_disabled.status_code == 403

    # Cross-factory camera (cam2 belongs to factory 2, agent1 belongs to factory 1)
    r_cross = client.post(
        "/api/v1/edge/agent/events",
        json=_sample_event(edge_event_env["cam2_id"]),
        headers=headers,
    )
    assert r_cross.status_code == 403


def test_duplicate_event_id_is_idempotent(edge_event_env):
    client = edge_event_env["client"]
    headers = _agent_headers(edge_event_env["agent1_id"], edge_event_env["agent1_key"])
    payload = _sample_event(edge_event_env["cam1_id"])

    r1 = client.post("/api/v1/edge/agent/events", json=payload, headers=headers)
    assert r1.status_code == 201
    assert r1.json()["data"]["persisted"] is True

    r2 = client.post("/api/v1/edge/agent/events", json=payload, headers=headers)
    assert r2.status_code == 201
    assert r2.json()["data"]["status"] == "duplicate_ignored"
    assert r2.json()["data"]["broadcast"] is False

    db = edge_event_env["Session"]()
    try:
        count = db.query(Event).filter(Event.id == uuid.UUID(payload["event_id"])).count()
        assert count == 1
    finally:
        db.close()


def test_fall_detection_started_and_ended_events(edge_event_env):
    client = edge_event_env["client"]
    headers = _agent_headers(edge_event_env["agent1_id"], edge_event_env["agent1_key"])

    db = edge_event_env["Session"]()
    try:
        fall_rule = SafetyRule(
            id=uuid.uuid4(),
            factory_id=edge_event_env["f1_id"],
            name="Fall Critical Rule",
            event_type=EventType.FALL,
            severity=SeverityLevel.CRITICAL,
            notify=True,
            is_enabled=True,
            min_confidence=0.4,
        )
        target = NotificationTarget(
            id=uuid.uuid4(),
            factory_id=edge_event_env["f1_id"],
            label="Safety Ops",
            channel=NotificationChannel.DASHBOARD,
            address="ops-dashboard",
            min_severity=SeverityLevel.HIGH,
            is_enabled=True,
        )
        db.add_all([fall_rule, target])
        db.commit()
    finally:
        db.close()

    ev_start = _sample_event(
        edge_event_env["cam1_id"],
        event_type="potential_fall",
        event_state="started",
        module="fall_detection",
        attributes={"fall_duration_s": 0.4},
    )
    ev_end = _sample_event(
        edge_event_env["cam1_id"],
        event_type="potential_fall",
        event_state="ended",
        module="fall_detection",
        attributes={"fall_duration_s": 3.2},
    )

    r1 = client.post("/api/v1/edge/agent/events", json=ev_start, headers=headers)
    r2 = client.post("/api/v1/edge/agent/events", json=ev_end, headers=headers)
    assert r1.status_code == 201
    assert r2.status_code == 201

    db = edge_event_env["Session"]()
    try:
        rows = db.query(Event).filter(Event.event_type == EventType.FALL).all()
        assert len(rows) == 2
        states = {r.details.get("event_state") for r in rows}
        assert states == {"started", "ended"}
        # Both started and ended link to the SAME single Incident and produce only 1 Alert + 1 AlertDelivery
        incident_ids = {r.incident_id for r in rows}
        assert len(incident_ids) == 1
        assert None not in incident_ids
        assert db.query(Incident).filter(Incident.incident_type == EventType.FALL).count() == 1
        inc = db.query(Incident).filter(Incident.incident_type == EventType.FALL).first()
        assert inc.state == IncidentState.RESOLVED
        assert inc.resolved_at is not None
        assert db.query(Alert).count() == 1
        assert db.query(AlertDelivery).count() == 1
    finally:
        db.close()


def test_fall_ended_edge_cases_and_isolation(edge_event_env):
    client = edge_event_env["client"]
    h1 = _agent_headers(edge_event_env["agent1_id"], edge_event_env["agent1_key"])
    h2 = _agent_headers(edge_event_env["agent2_id"], edge_event_env["agent2_key"])

    # Seed another camera in factory 1 + Fall rules in factory 1 & 2
    cam1b_id = uuid.uuid4()
    db = edge_event_env["Session"]()
    try:
        db.add_all(
            [
                Camera(
                    id=cam1b_id,
                    factory_id=edge_event_env["f1_id"],
                    name="Cam-1B",
                    current_ip="192.168.1.12",
                    stream_url_ref="rtsp://192.168.1.12:554/stream1",
                    status=SourceStatus.AVAILABLE,
                    is_active=True,
                ),
                SafetyRule(
                    id=uuid.uuid4(),
                    factory_id=edge_event_env["f1_id"],
                    name="Fall Rule F1",
                    event_type=EventType.FALL,
                    severity=SeverityLevel.CRITICAL,
                    notify=True,
                    is_enabled=True,
                ),
                SafetyRule(
                    id=uuid.uuid4(),
                    factory_id=edge_event_env["f2_id"],
                    name="Fall Rule F2",
                    event_type=EventType.FALL,
                    severity=SeverityLevel.CRITICAL,
                    notify=True,
                    is_enabled=True,
                ),
            ]
        )
        db.commit()
    finally:
        db.close()

    # Start fall on cam1 (factory 1)
    r_start = client.post(
        "/api/v1/edge/agent/events",
        json=_sample_event(edge_event_env["cam1_id"], event_type="potential_fall", event_state="started"),
        headers=h1,
    )
    assert r_start.status_code == 201

    # Ended on cam1b (different camera in factory 1) -> must NOT close cam1's incident
    r_other_cam = client.post(
        "/api/v1/edge/agent/events",
        json=_sample_event(cam1b_id, event_type="potential_fall", event_state="ended", attributes={}),
        headers=h1,
    )
    assert r_other_cam.status_code == 201

    # Ended on cam2 (factory 2) -> must NOT close cam1's incident
    r_other_fac = client.post(
        "/api/v1/edge/agent/events",
        json=_sample_event(edge_event_env["cam2_id"], event_type="potential_fall", event_state="ended", attributes={"fall_duration_s": "bad"}),
        headers=h2,
    )
    assert r_other_fac.status_code == 201

    db = edge_event_env["Session"]()
    try:
        inc = db.query(Incident).filter(Incident.factory_id == edge_event_env["f1_id"]).one()
        assert inc.state == IncidentState.DETECTED
    finally:
        db.close()

    # Ended on cam1 with malformed duration -> resolves cam1's incident safely
    ev_end_1 = _sample_event(
        edge_event_env["cam1_id"],
        event_type="potential_fall",
        event_state="ended",
        attributes={"fall_duration_s": "not-a-number"},
    )
    assert client.post("/api/v1/edge/agent/events", json=ev_end_1, headers=h1).status_code == 201

    # Duplicate ended AND new ended after already closed -> no new incident or alert
    assert client.post("/api/v1/edge/agent/events", json=ev_end_1, headers=h1).status_code == 201
    ev_end_2 = _sample_event(edge_event_env["cam1_id"], event_type="potential_fall", event_state="ended")
    assert client.post("/api/v1/edge/agent/events", json=ev_end_2, headers=h1).status_code == 201

    db = edge_event_env["Session"]()
    try:
        assert db.query(Incident).count() == 1
        assert db.query(Alert).count() == 1
        assert db.query(Incident).one().state == IncidentState.RESOLVED
    finally:
        db.close()


def test_no_incident_or_alert_for_nonmatching_rule(edge_event_env):
    client = edge_event_env["client"]
    headers = _agent_headers(edge_event_env["agent1_id"], edge_event_env["agent1_key"])

    # confidence 0.2 is below SafetyRule min_confidence=0.5 -> no match -> no Incident/Alert
    payload = _sample_event(edge_event_env["cam1_id"], confidence=0.2)
    resp = client.post("/api/v1/edge/agent/events", json=payload, headers=headers)
    assert resp.status_code == 201
    assert resp.json()["data"]["matched_rules_count"] == 0
    assert resp.json()["data"]["should_notify"] is False

    db = edge_event_env["Session"]()
    try:
        assert db.query(Event).count() == 1
        assert db.query(Incident).count() == 0
        assert db.query(Alert).count() == 0
    finally:
        db.close()


def test_tenant_context_called_once_per_transaction_in_ingest_and_list(edge_event_env, monkeypatch):
    from app.services import event_service as event_service_mod
    from app.api.v1.endpoints import events as events_ep

    calls = []
    monkeypatch.setattr(event_service_mod, "set_tenant_context", lambda db, factory_id, user_id=None: calls.append(("ingest", factory_id)))
    monkeypatch.setattr(events_ep, "set_tenant_context", lambda db, factory_id, user_id=None: calls.append(("endpoint", factory_id)))

    client = edge_event_env["client"]
    headers = _agent_headers(edge_event_env["agent1_id"], edge_event_env["agent1_key"])
    resp = client.post("/api/v1/edge/agent/events", json=_sample_event(edge_event_env["cam1_id"]), headers=headers)
    assert resp.status_code == 201

    r_list = client.get("/api/v1/events", headers={"X-Factory-Id": str(edge_event_env["f1_id"])})
    assert r_list.status_code == 200
    assert ("ingest", edge_event_env["f1_id"]) in calls
    assert ("endpoint", edge_event_env["f1_id"]) in calls


def test_rate_limit_enforced(edge_event_env, monkeypatch):
    client = edge_event_env["client"]
    headers = _agent_headers(edge_event_env["agent1_id"], edge_event_env["agent1_key"])
    monkeypatch.setattr(edge_agents_ep, "EDGE_EVENT_RATE_LIMIT", 2)

    r1 = client.post("/api/v1/edge/agent/events", json=_sample_event(edge_event_env["cam1_id"]), headers=headers)
    r2 = client.post("/api/v1/edge/agent/events", json=_sample_event(edge_event_env["cam1_id"]), headers=headers)
    r3 = client.post("/api/v1/edge/agent/events", json=_sample_event(edge_event_env["cam1_id"]), headers=headers)

    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r3.status_code == 429


def test_existing_cv_endpoints_unchanged(edge_event_env):
    client = edge_event_env["client"]
    payload = _sample_event(edge_event_env["cam1_id"])

    r_ingest = client.post("/api/v1/events/ingest", json=payload)
    assert r_ingest.status_code == 401
    assert r_ingest.json()["error_code"] == "MISSING_CAMERA_KEY"

    r_batch = client.post(
        "/api/v1/events/batch",
        json={"camera_id": str(edge_event_env["cam1_id"]), "timestamp": datetime.now(timezone.utc).isoformat()},
    )
    assert r_batch.status_code == 401
    assert r_batch.json()["error_code"] == "MISSING_CAMERA_KEY"


def test_database_rollback_on_service_error(edge_event_env, monkeypatch):
    client = edge_event_env["client"]
    headers = _agent_headers(edge_event_env["agent1_id"], edge_event_env["agent1_key"])
    payload = _sample_event(edge_event_env["cam1_id"])

    async def _boom(*args, **kwargs):
        raise RuntimeError("simulated db failure")

    monkeypatch.setattr(edge_agents_ep.EventService, "ingest_event", _boom)

    with pytest.raises(RuntimeError, match="simulated db failure"):
        client.post("/api/v1/edge/agent/events", json=payload, headers=headers)

    db = edge_event_env["Session"]()
    try:
        assert db.query(Event).count() == 0
    finally:
        db.close()


def test_edge_agent_live_detections_broadcast_non_persistent(edge_event_env, monkeypatch):
    client = edge_event_env["client"]
    h1 = _agent_headers(edge_event_env["agent1_id"], edge_event_env["agent1_key"])
    edge_agents_ep._EDGE_OVERLAY_TIMESTAMPS.clear()
    edge_agents_ep._EDGE_OVERLAY_CAM_CACHE.clear()

    broadcasts = []

    async def _fake_broadcast(factory_id, message):
        broadcasts.append((factory_id, message))
        return 1

    monkeypatch.setattr(edge_agents_ep.ws_manager, "broadcast_to_factory", _fake_broadcast)

    payload = {
        "camera_id": str(edge_event_env["cam1_id"]),
        "frame_size": [640, 360],
        "latency_ms": 64.5,
        "detections": [
            {
                "id": "p1",
                "kind": "person",
                "status": "ok",
                "label": "PPE OK · Helmet · Vest",
                "confidence": 0.92,
                "bbox_x": 0.25,
                "bbox_y": 0.1,
                "bbox_w": 0.3,
                "bbox_h": 0.8,
            }
        ],
        "summary": {"persons": 1, "compliant": 1, "violations": 0, "falls": 0},
    }

    r = client.post("/api/v1/edge/agent/detections", json=payload, headers=h1)
    assert r.status_code == 200
    assert r.json()["data"]["detections_count"] == 1
    assert r.json()["data"]["clients_notified"] == 1
    assert len(broadcasts) == 1
    assert broadcasts[0][0] == edge_event_env["f1_id"]
    assert broadcasts[0][1]["type"] == "live_detections"
    assert broadcasts[0][1]["data"]["detections"][0]["status"] == "ok"

    # Non-persistent: no Event/Incident/Alert rows created
    db = edge_event_env["Session"]()
    try:
        assert db.query(Event).count() == 0
        assert db.query(Incident).count() == 0
        assert db.query(Alert).count() == 0
    finally:
        db.close()

    # Cross-factory camera denied
    r_other = client.post(
        "/api/v1/edge/agent/detections",
        json={**payload, "camera_id": str(edge_event_env["cam2_id"])},
        headers=h1,
    )
    assert r_other.status_code == 403

    # Disabled camera denied
    r_disabled = client.post(
        "/api/v1/edge/agent/detections",
        json={**payload, "camera_id": str(edge_event_env["cam1_disabled_id"])},
        headers=h1,
    )
    assert r_disabled.status_code == 403

    # Unauthenticated denied
    r_unauth = client.post("/api/v1/edge/agent/detections", json=payload)
    assert r_unauth.status_code == 401


def test_camera_status_report_auto_rebinds_rtsp_and_mac_in_desired_streams(edge_event_env):
    client = edge_event_env["client"]
    h1 = _agent_headers(edge_event_env["agent1_id"], edge_event_env["agent1_key"])
    cam1_id = edge_event_env["cam1_id"]

    r = client.post(
        "/api/v1/edge/agent/cameras/status",
        json={
            "items": [
                {
                    "camera_id": str(cam1_id),
                    "status": "available",
                    "current_ip": "10.148.159.150",
                    "mac_address": "44-87-63-26-4b-f7",
                }
            ]
        },
        headers=h1,
    )
    assert r.status_code == 200
    assert r.json()["data"]["updated_count"] == 1

    r_desired = client.get("/api/v1/edge/agent/streams/desired", headers=h1)
    assert r_desired.status_code == 200
    items = r_desired.json()["data"]["items"]
    cam_item = next(i for i in items if i["camera_id"] == str(cam1_id))
    assert cam_item["current_ip"] == "10.148.159.150"
    assert cam_item["mac_address"] == "44:87:63:26:4B:F7"
    assert cam_item["rtsp_url"] == "rtsp://10.148.159.150:554/stream1"

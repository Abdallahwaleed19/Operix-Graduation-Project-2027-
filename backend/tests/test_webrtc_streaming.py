"""
tests/test_webrtc_streaming.py
End-to-end integration tests for automatic WebRTC live streaming:
Camera Accept -> Edge Agent Desired Streams -> MediaMTX Auth Webhook ->
Browser WHEP Stream Info -> Stream Status Separation -> Camera Disable Cleanup.
"""
from __future__ import annotations

from datetime import datetime, timezone
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import AuthenticatedUser, get_current_user_context
from app.core.database import get_db
from app.main import create_application
from app.models.base import Base
from app.models.edge import CameraDiscoverySession, DiscoveredCamera, EdgeAgent
from app.models.enums import FactoryStatus, UserStatus
from app.models.operational import Camera, Department, MonitoringZone, SafetyRule, Sensor
from app.models.tenant import Factory, FactoryMembership, Role, User


@pytest.fixture()
def webrtc_env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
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
            EdgeAgent.__table__,
            CameraDiscoverySession.__table__,
            DiscoveredCamera.__table__,
        ],
    )
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    f1_id = uuid.UUID("aaaaaaaa-0001-0001-0001-000000000001")
    f2_id = uuid.UUID("bbbbbbbb-0002-0002-0002-000000000002")
    admin1_id = uuid.uuid4()
    admin2_id = uuid.uuid4()
    role_admin_id = uuid.uuid4()
    now = datetime.now(timezone.utc)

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
            Role(id=role_admin_id, code="factory_admin", name="Factory Admin"),
            User(
                id=admin1_id,
                email="admin1@plant1.local",
                full_name="Admin 1",
                password_hash="x",
                status=UserStatus.ACTIVE,
                activated_at=now,
            ),
            User(
                id=admin2_id,
                email="admin2@plant2.local",
                full_name="Admin 2",
                password_hash="x",
                status=UserStatus.ACTIVE,
                activated_at=now,
            ),
            FactoryMembership(factory_id=f1_id, user_id=admin1_id, role_id=role_admin_id),
            FactoryMembership(factory_id=f2_id, user_id=admin2_id, role_id=role_admin_id),
        ]
    )
    db.commit()
    db.close()

    app = create_application()
    active_user = {"user_id": admin1_id, "factory_id": f1_id, "role": "factory_admin"}

    def _override_db():
        session = TestingSession()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def _override_user():
        return AuthenticatedUser(
            user_id=active_user["user_id"],
            factory_id=active_user["factory_id"],
            role=active_user["role"],
            full_name="Admin",
            email="admin@operix.local",
        )

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user_context] = _override_user

    client = TestClient(app)
    yield {"client": client, "f1_id": f1_id, "f2_id": f2_id, "admin1_id": admin1_id, "admin2_id": admin2_id, "active_user": active_user}
    engine.dispose()


def test_full_automatic_webrtc_lifecycle_and_security(webrtc_env):
    client = webrtc_env["client"]
    f1_id = webrtc_env["f1_id"]
    f2_id = webrtc_env["f2_id"]

    # 1. Register Edge Agent in Factory 1
    reg = client.post("/api/v1/edge/agents", json={"name": "Edge-1"})
    assert reg.status_code == 201
    agent_id = reg.json()["data"]["agent"]["id"]
    agent_key = reg.json()["data"]["agent_key"]
    agent_headers = {"X-Agent-Id": agent_id, "X-Agent-Key": agent_key}

    # Unauthenticated desired streams rejected
    assert client.get("/api/v1/edge/agent/streams/desired").status_code == 401

    # 2. Discover & Accept a camera with embedded RTSP password
    sess = client.post("/api/v1/edge/discovery/sessions", json={"agent_id": agent_id})
    sess_id = sess.json()["data"]["id"]
    sub = client.post(
        f"/api/v1/edge/agent/discovery/{sess_id}/results",
        headers=agent_headers,
        json={
            "status": "completed",
            "cameras": [
                {
                    "ip_address": "192.168.1.8",
                    "mac_address": "AA:BB:CC:DD:EE:08",
                    "mac_confidence": "confirmed",
                    "onvif_supported": True,
                    "rtsp_available": True,
                }
            ],
        },
    )
    disc_id = sub.json()["data"]["discovered_cameras"][0]["id"]
    confirm = client.post(
        f"/api/v1/edge/discovery/cameras/{disc_id}/confirm",
        json={
            "name": "Line-Cam-08",
            "stream_url_ref": "rtsp://camuser:SecretCamPass!@192.168.1.8:554/stream1",
        },
    )
    assert confirm.status_code == 200
    cam_id = confirm.json()["data"]["camera_id"]

    # 3. Edge Agent fetches desired streams -> sees new camera with WHIP URL & publish token
    desired = client.get("/api/v1/edge/agent/streams/desired", headers=agent_headers)
    assert desired.status_code == 200
    items = desired.json()["data"]["items"]
    assert len(items) == 1
    stream_item = items[0]
    expected_path = f"factory_{f1_id}/cam_{cam_id}"
    assert stream_item["stream_path"] == expected_path
    assert "SecretCamPass!" in stream_item["rtsp_url"]
    assert stream_item["whip_url"].endswith(f"/{expected_path}/whip")
    pub_token = stream_item["publish_token"]

    # 4. MediaMTX HTTP auth authorizes valid publish token (both body token and query="jwt=...")
    auth_pub = client.post(
        "/api/v1/edge/streams/authorize",
        json={"action": "publish", "path": expected_path, "token": pub_token},
    )
    assert auth_pub.status_code == 200
    auth_pub_qs = client.post(
        "/api/v1/edge/streams/authorize",
        json={"action": "publish", "path": expected_path, "query": f"jwt={pub_token}"},
    )
    assert auth_pub_qs.status_code == 200

    # Agent reports stream is live
    st_rep = client.post(
        "/api/v1/edge/agent/streams/status",
        headers=agent_headers,
        json={"items": [{"camera_id": cam_id, "stream_status": "live", "detail": "streaming"}]},
    )
    assert st_rep.status_code == 200

    # 5. Browser fetches stream-info -> gets WHEP URL & read token, NEVER RTSP password or publish token
    info_resp = client.get(f"/api/v1/devices/cameras/{cam_id}/stream-info")
    assert info_resp.status_code == 200
    info = info_resp.json()["data"]
    assert info["playback_mode"] == "webrtc_whep"
    assert info["stream_status"] == "live"
    assert info["whep_url"].endswith(f"/{expected_path}/whep")
    assert "SecretCamPass!" not in info["stream_url_masked"]
    read_token = info["stream_token"]
    assert read_token != pub_token

    # MediaMTX HTTP auth allows read with read_token, but rejects publish with read_token & cross-path
    assert (
        client.post(
            "/api/v1/edge/streams/authorize",
            json={"action": "read", "path": expected_path, "token": read_token},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/edge/streams/authorize",
            json={"action": "publish", "path": expected_path, "token": read_token},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/edge/streams/authorize",
            json={"action": "read", "path": f"factory_{f2_id}/cam_{cam_id}", "token": read_token},
        ).status_code
        == 401
    )

    # 6. Disable camera -> removed from desired streams & MediaMTX auth rejects further publish/read
    toggle = client.post(f"/api/v1/devices/cameras/{cam_id}/toggle")
    assert toggle.status_code == 200
    assert toggle.json()["data"]["is_active"] is False

    desired_after = client.get("/api/v1/edge/agent/streams/desired", headers=agent_headers)
    assert desired_after.json()["data"]["total"] == 0
    assert (
        client.post(
            "/api/v1/edge/streams/authorize",
            json={"action": "publish", "path": expected_path, "token": pub_token},
        ).status_code
        == 401
    )

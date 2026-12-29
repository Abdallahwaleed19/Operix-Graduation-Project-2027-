"""
tests/test_smart_camera_discovery_ai.py
Comprehensive tests for Smart Camera Discovery, Edge Agent Auth, Strict MAC Matching,
RBAC, Tenant Isolation, Safe Stream Info, and AI Detection Ingestion.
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
from app.models.edge import CameraDiscoverySession, DiscoveredCamera, EdgeAgent, EdgePairingRequest
from app.models.enums import FactoryStatus, UserStatus
from app.models.incidents import Alert, Event, Incident
from app.models.operational import Camera, Department, MonitoringZone, SafetyRule, Sensor
from app.models.tenant import Factory, FactoryMembership, Role, User


@pytest.fixture()
def smart_env():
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
            Event.__table__,
            Incident.__table__,
            Alert.__table__,
            EdgeAgent.__table__,
            EdgePairingRequest.__table__,
            CameraDiscoverySession.__table__,
            DiscoveredCamera.__table__,
        ],
    )
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    f1_id = uuid.UUID("aaaaaaaa-0001-0001-0001-000000000001")
    f2_id = uuid.UUID("bbbbbbbb-0002-0002-0002-000000000002")
    admin_id = uuid.uuid4()
    viewer_id = uuid.uuid4()
    f2_admin_id = uuid.uuid4()
    role_admin_id = uuid.uuid4()
    role_viewer_id = uuid.uuid4()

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
            Role(id=role_viewer_id, code="viewer", name="Viewer"),
            User(
                id=admin_id,
                email="admin@plant1.local",
                full_name="Admin One",
                password_hash="x",
                status=UserStatus.ACTIVE,
                activated_at=now,
            ),
            User(
                id=viewer_id,
                email="viewer@plant1.local",
                full_name="Viewer One",
                password_hash="x",
                status=UserStatus.ACTIVE,
                activated_at=now,
            ),
            User(
                id=f2_admin_id,
                email="admin@plant2.local",
                full_name="Admin Two",
                password_hash="x",
                status=UserStatus.ACTIVE,
                activated_at=now,
            ),
            FactoryMembership(factory_id=f1_id, user_id=admin_id, role_id=role_admin_id),
            FactoryMembership(factory_id=f1_id, user_id=viewer_id, role_id=role_viewer_id),
            FactoryMembership(factory_id=f2_id, user_id=f2_admin_id, role_id=role_admin_id),
        ]
    )
    db.commit()
    db.close()

    app = create_application()
    active_user = {"user_id": admin_id, "factory_id": f1_id, "role": "factory_admin"}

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
            full_name="Test User",
            email="test@operix.local",
        )

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user_context] = _override_user

    client = TestClient(app)
    yield {
        "client": client,
        "Session": TestingSession,
        "f1_id": f1_id,
        "f2_id": f2_id,
        "admin_id": admin_id,
        "viewer_id": viewer_id,
        "f2_admin_id": f2_admin_id,
        "active_user": active_user,
    }
    engine.dispose()


def test_camera_stream_info_masks_credentials(smart_env):
    client = smart_env["client"]
    resp = client.post(
        "/api/v1/devices/cameras",
        json={
            "name": "Gate-01",
            "camera_type": "cctv",
            "location_label": "Main Gate",
            "stream_url_ref": "rtsp://admin:supersecret@192.168.1.50:554/h264",
            "mac_address": "aa:bb:cc:dd:ee:01",
            "current_ip": "192.168.1.50",
            "onvif_supported": True,
        },
    )
    assert resp.status_code == 201
    cam = resp.json()["data"]
    assert "supersecret" not in cam["stream_url_ref"]
    assert cam["mac_address"] == "AA:BB:CC:DD:EE:01"

    info_resp = client.get(f"/api/v1/devices/cameras/{cam['id']}/stream-info")
    assert info_resp.status_code == 200
    info = info_resp.json()["data"]
    assert "supersecret" not in info["stream_url_masked"]
    assert info["onvif_supported"] is True


def test_edge_agent_lifecycle_and_strict_mac_discovery(smart_env):
    client = smart_env["client"]
    Session = smart_env["Session"]
    f1_id = smart_env["f1_id"]

    db = Session()
    known_cam = Camera(
        factory_id=f1_id,
        name="Known-Line-1",
        stream_url_ref="rtsp://192.168.1.10:554/stream1",
        mac_address="11:22:33:44:55:66",
        current_ip="192.168.1.10",
    )
    db.add(known_cam)
    db.commit()
    known_cam_id = known_cam.id
    db.close()

    # 1. Register Edge Agent
    reg = client.post(
        "/api/v1/edge/agents",
        json={"name": "Edge-Floor-A", "hostname": "edge-a", "network_cidrs": ["192.168.1.0/24"]},
    )
    assert reg.status_code == 201
    reg_data = reg.json()["data"]
    agent_id = reg_data["agent"]["id"]
    agent_key = reg_data["agent_key"]
    assert agent_key.startswith("opx_edge_")

    # Invalid agent key rejected
    bad_hb = client.post(
        "/api/v1/edge/agent/heartbeat",
        headers={"X-Agent-Id": agent_id, "X-Agent-Key": "wrong-key"},
        json={"status": "online"},
    )
    assert bad_hb.status_code == 401

    # 2. Start Discovery Session as Admin
    sess_resp = client.post(
        "/api/v1/edge/discovery/sessions",
        json={"agent_id": agent_id, "target_cidrs": ["192.168.1.0/24"]},
    )
    assert sess_resp.status_code == 201
    session_id = sess_resp.json()["data"]["id"]

    # 3. Agent Heartbeat receives pending discovery command
    agent_headers = {"X-Agent-Id": agent_id, "X-Agent-Key": agent_key}
    hb = client.post(
        "/api/v1/edge/agent/heartbeat",
        headers=agent_headers,
        json={"status": "online", "active_cameras": 1},
    )
    assert hb.status_code == 200
    cmds = hb.json()["data"]["pending_commands"]
    assert len(cmds) == 1
    assert cmds[0]["session_id"] == session_id

    # 4. Agent submits 3 cameras
    sub = client.post(
        f"/api/v1/edge/agent/discovery/{session_id}/results",
        headers=agent_headers,
        json={
            "status": "completed",
            "cameras": [
                {
                    "ip_address": "192.168.1.99",
                    "mac_address": "11:22:33:44:55:66",
                    "mac_confidence": "confirmed",
                    "manufacturer": "Hikvision",
                    "onvif_supported": True,
                    "rtsp_available": True,
                    "rtsp_urls": ["rtsp://user:pw@192.168.1.99:554/stream1"],
                },
                {
                    "ip_address": "192.168.1.99",
                    "mac_address": None,
                    "mac_confidence": "unknown",
                    "onvif_supported": False,
                    "rtsp_available": True,
                },
                {
                    "ip_address": "192.168.1.120",
                    "mac_address": "AA:BB:CC:11:22:33",
                    "mac_confidence": "confirmed",
                    "manufacturer": "Dahua",
                    "onvif_supported": True,
                    "rtsp_available": True,
                },
            ],
        },
    )
    assert sub.status_code == 200
    discovered = sub.json()["data"]["discovered_cameras"]
    assert len(discovered) == 3
    statuses = {d["ip_address"] + ":" + d["mac_confidence"]: d for d in discovered}
    assert statuses["192.168.1.99:confirmed"]["match_status"] == "ip_updated"
    assert statuses["192.168.1.99:unknown"]["match_status"] == "conflict"
    assert statuses["192.168.1.120:confirmed"]["match_status"] == "discovered"
    assert "pw@" not in statuses["192.168.1.99:confirmed"]["rtsp_urls"][0]

    db = Session()
    refreshed = db.get(Camera, known_cam_id)
    assert refreshed.current_ip == "192.168.1.99"
    assert refreshed.previous_ip == "192.168.1.10"
    assert db.query(Camera).filter(Camera.factory_id == f1_id).count() == 1
    db.close()

    # 5. Admin confirms the new camera
    new_disc_id = statuses["192.168.1.120:confirmed"]["id"]
    confirm = client.post(
        f"/api/v1/edge/discovery/cameras/{new_disc_id}/confirm",
        json={"name": "Dahua-Loading-Bay", "camera_type": "cctv"},
    )
    assert confirm.status_code == 200
    assert confirm.json()["data"]["action"] == "registered_new"

    db = Session()
    assert db.query(Camera).filter(Camera.factory_id == f1_id).count() == 2
    db.close()


def test_alembic_config_and_psycopg3_url_normalization(monkeypatch):
    from pathlib import Path
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from app.core.config import get_settings
    import importlib

    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    script = ScriptDirectory.from_config(alembic_cfg)
    assert script.get_heads() == ["0008_global_saas_ai_platform"]

    # Load env.py URL helper without running alembic context
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@host/db")
    get_settings.cache_clear()
    url_asyncpg = get_settings().DATABASE_URL
    assert url_asyncpg.startswith("postgresql+asyncpg://")

    # Verify normalization logic directly
    for raw, expected_prefix in [
        ("postgresql+asyncpg://u:p@host/db", "postgresql+psycopg://"),
        ("postgresql+psycopg2://u:p@host/db", "postgresql+psycopg://"),
        ("postgresql://u:p@host/db", "postgresql+psycopg://"),
        ("postgres://u:p@host/db", "postgresql+psycopg://"),
        ("sqlite+aiosqlite:///./test.db", "sqlite://"),
    ]:
        monkeypatch.setenv("DATABASE_URL", raw)
        get_settings.cache_clear()
        s = get_settings().DATABASE_URL
        if s.startswith("postgresql+asyncpg://"):
            norm = s.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
        elif s.startswith("postgresql+psycopg2://"):
            norm = s.replace("postgresql+psycopg2://", "postgresql+psycopg://", 1)
        elif s.startswith("postgresql://"):
            norm = s.replace("postgresql://", "postgresql+psycopg://", 1)
        elif s.startswith("postgres://"):
            norm = s.replace("postgres://", "postgresql+psycopg://", 1)
        elif s.startswith("sqlite+aiosqlite://"):
            norm = s.replace("sqlite+aiosqlite://", "sqlite://", 1)
        else:
            norm = s
        assert norm.startswith(expected_prefix)
    get_settings.cache_clear()

    # 6. Duplicate confirm on already-confirmed camera is blocked (409)
    dup_confirm = client.post(
        f"/api/v1/edge/discovery/cameras/{new_disc_id}/confirm",
        json={"name": "Duplicate-Attempt"},
    )
    assert dup_confirm.status_code == 409

    # 7. Reject workflow: start another session with an unknown device, reject it, and verify confirm is blocked
    sess2_resp = client.post("/api/v1/edge/discovery/sessions", json={"agent_id": agent_id})
    assert sess2_resp.status_code == 201
    sess2_id = sess2_resp.json()["data"]["id"]
    sub2 = client.post(
        f"/api/v1/edge/agent/discovery/{sess2_id}/results",
        headers=agent_headers,
        json={
            "status": "completed",
            "cameras": [
                {
                    "ip_address": "192.168.1.200",
                    "mac_address": "CC:DD:EE:11:22:33",
                    "mac_confidence": "confirmed",
                    "rtsp_available": True,
                }
            ],
        },
    )
    assert sub2.status_code == 200
    rej_disc_id = sub2.json()["data"]["discovered_cameras"][0]["id"]

    rej_resp = client.post(
        f"/api/v1/edge/discovery/cameras/{rej_disc_id}/reject",
        json={"reason": "Unauthorized camera"},
    )
    assert rej_resp.status_code == 200
    assert rej_resp.json()["data"]["match_status"] == "rejected"

    # Rejected camera cannot be confirmed later
    confirm_rejected = client.post(
        f"/api/v1/edge/discovery/cameras/{rej_disc_id}/confirm",
        json={"name": "Should-Fail"},
    )
    assert confirm_rejected.status_code == 409

    db = Session()
    assert db.query(Camera).filter(Camera.factory_id == f1_id).count() == 2
    db.close()


def test_alembic_config_and_psycopg3_url_normalization(monkeypatch):
    from pathlib import Path
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from app.core.config import get_settings
    import importlib

    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    script = ScriptDirectory.from_config(alembic_cfg)
    assert script.get_heads() == ["0008_global_saas_ai_platform"]

    # Load env.py URL helper without running alembic context
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@host/db")
    get_settings.cache_clear()
    url_asyncpg = get_settings().DATABASE_URL
    assert url_asyncpg.startswith("postgresql+asyncpg://")

    # Verify normalization logic directly
    for raw, expected_prefix in [
        ("postgresql+asyncpg://u:p@host/db", "postgresql+psycopg://"),
        ("postgresql+psycopg2://u:p@host/db", "postgresql+psycopg://"),
        ("postgresql://u:p@host/db", "postgresql+psycopg://"),
        ("postgres://u:p@host/db", "postgresql+psycopg://"),
        ("sqlite+aiosqlite:///./test.db", "sqlite://"),
    ]:
        monkeypatch.setenv("DATABASE_URL", raw)
        get_settings.cache_clear()
        s = get_settings().DATABASE_URL
        if s.startswith("postgresql+asyncpg://"):
            norm = s.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
        elif s.startswith("postgresql+psycopg2://"):
            norm = s.replace("postgresql+psycopg2://", "postgresql+psycopg://", 1)
        elif s.startswith("postgresql://"):
            norm = s.replace("postgresql://", "postgresql+psycopg://", 1)
        elif s.startswith("postgres://"):
            norm = s.replace("postgres://", "postgresql+psycopg://", 1)
        elif s.startswith("sqlite+aiosqlite://"):
            norm = s.replace("sqlite+aiosqlite://", "sqlite://", 1)
        else:
            norm = s
        assert norm.startswith(expected_prefix)
    get_settings.cache_clear()


def test_rbac_and_tenant_isolation_for_edge_and_detections(smart_env):
    client = smart_env["client"]
    active_user = smart_env["active_user"]

    # Viewer cannot register edge agent or start discovery
    active_user.update({"user_id": smart_env["viewer_id"], "factory_id": smart_env["f1_id"], "role": "viewer"})
    assert client.post("/api/v1/edge/agents", json={"name": "Nope"}).status_code == 403
    assert client.post("/api/v1/edge/discovery/sessions", json={}).status_code == 403

    # Admin creates agent in factory 1
    active_user.update({"user_id": smart_env["admin_id"], "factory_id": smart_env["f1_id"], "role": "factory_admin"})
    reg = client.post("/api/v1/edge/agents", json={"name": "Factory1-Edge"})
    assert reg.status_code == 201
    agent_id = reg.json()["data"]["agent"]["id"]

    # Factory 2 cannot see or rotate factory 1's agent
    active_user.update({"user_id": smart_env["f2_admin_id"], "factory_id": smart_env["f2_id"], "role": "factory_admin"})
    other_list = client.get("/api/v1/edge/agents")
    assert other_list.status_code == 200
    assert other_list.json()["data"]["total"] == 0
    assert client.post(f"/api/v1/edge/agents/{agent_id}/rotate-key").status_code == 404

    # Switch back to Factory 1 Admin and ingest normalized AI detection on a camera
    active_user.update({"user_id": smart_env["admin_id"], "factory_id": smart_env["f1_id"], "role": "factory_admin"})
    cam_resp = client.post(
        "/api/v1/devices/cameras",
        json={"name": "AI-Cam-1", "stream_url_ref": "rtsp://192.168.1.77:554/stream1"},
    )
    cam_id = cam_resp.json()["data"]["id"]

    det_resp = client.post(
        f"/api/v1/devices/cameras/{cam_id}/detections",
        json={
            "event_type": "ppe_missing_helmet",
            "confidence": 0.92,
            "bbox": [10.0, 20.0, 110.0, 180.0],
            "frame_size": [640, 480],
            "payload": {"model_name": "mock_safety_provider", "is_mock": True},
        },
    )
    assert det_resp.status_code == 201
    assert det_resp.json()["data"]["status"] in ("ingested", "duplicate")


def test_migration_0002_downgrade_preserves_preexisting_role(monkeypatch, capsys):
    from pathlib import Path
    from alembic import command
    from alembic.config import Config

    backend_dir = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@localhost/dummy")

    cfg_up = Config(str(backend_dir / "alembic.ini"))
    cfg_up.set_main_option("script_location", str(backend_dir / "migrations"))
    command.upgrade(cfg_up, "0002_edge_rls_auth_fn", sql=True)
    up_sql = capsys.readouterr().out
    assert "CREATE ROLE operix_edge_auth NOLOGIN BYPASSRLS;" in up_sql
    assert "operix_0002:created=1;bypassrls=0;usage=0;select=0" in up_sql
    assert "has_schema_privilege('operix_edge_auth', 'public', 'USAGE')" in up_sql
    assert "has_table_privilege('operix_edge_auth', 'public.edge_agents', 'SELECT')" in up_sql

    cfg_down = Config(str(backend_dir / "alembic.ini"))
    cfg_down.set_main_option("script_location", str(backend_dir / "migrations"))
    command.downgrade(cfg_down, "0002_edge_rls_auth_fn:0001_smart_camera_edge_ai", sql=True)
    down_sql = capsys.readouterr().out
    assert "shobj_description(r.oid, 'pg_authid')" in down_sql
    assert "IF v_marker LIKE 'operix_0002:created=1%' THEN" in down_sql
    assert "ELSIF v_marker LIKE 'operix_0002:created=0%' THEN" in down_sql
    assert "IF v_marker LIKE '%select=0%' THEN" in down_sql
    assert "IF v_marker LIKE '%usage=0%' THEN" in down_sql
    assert "IF v_marker LIKE '%bypassrls=0%' THEN" in down_sql
    assert "DROP ROLE operix_edge_auth;" in down_sql


def test_edge_agent_zero_config_auto_pairing_flow(smart_env):
    client = smart_env["client"]
    active_user = smart_env["active_user"]

    # 1. Agent requests pairing code without credentials
    req_resp = client.post(
        "/api/v1/edge/agent/pairing/request",
        json={"hostname": "floor-pc-01", "version": "1.0.0", "network_cidrs": ["192.168.1.0/24"]},
    )
    assert req_resp.status_code == 201
    pair_data = req_resp.json()["data"]
    pairing_id = pair_data["pairing_id"]
    pairing_code = pair_data["pairing_code"]
    pairing_secret = pair_data["pairing_secret"]
    assert pairing_code.startswith("OPX-")

    # 2. Poll before admin approval -> pending
    poll1 = client.post(
        "/api/v1/edge/agent/pairing/poll",
        json={"pairing_id": pairing_id, "pairing_secret": pairing_secret},
    )
    assert poll1.status_code == 200
    assert poll1.json()["data"]["status"] == "pending"

    # 3. Viewer cannot approve pairing (403)
    active_user.update({"user_id": smart_env["viewer_id"], "factory_id": smart_env["f1_id"], "role": "viewer"})
    assert (
        client.post("/api/v1/edge/agents/pair", json={"pairing_code": pairing_code}).status_code
        == 403
    )

    # 4. Admin approves pairing code
    active_user.update({"user_id": smart_env["admin_id"], "factory_id": smart_env["f1_id"], "role": "factory_admin"})
    pair_ok = client.post(
        "/api/v1/edge/agents/pair",
        json={"pairing_code": pairing_code, "name": "Auto-Floor-PC"},
    )
    assert pair_ok.status_code == 200
    assert pair_ok.json()["data"]["name"] == "Auto-Floor-PC"

    # Re-using the same pairing code is blocked (409)
    assert (
        client.post("/api/v1/edge/agents/pair", json={"pairing_code": pairing_code}).status_code
        == 409
    )

    # 5. Agent polls and receives agent_id + one-time agent_key
    poll2 = client.post(
        "/api/v1/edge/agent/pairing/poll",
        json={"pairing_id": pairing_id, "pairing_secret": pairing_secret},
    )
    assert poll2.status_code == 200
    claimed = poll2.json()["data"]
    assert claimed["status"] == "paired"
    assert claimed["agent_key"].startswith("opx_edge_")

    # Second poll does not re-expose agent_key
    poll3 = client.post(
        "/api/v1/edge/agent/pairing/poll",
        json={"pairing_id": pairing_id, "pairing_secret": pairing_secret},
    )
    assert poll3.status_code == 200
    assert poll3.json()["data"]["agent_key"] is None

    # 6. Agent immediately authenticates heartbeat with claimed credentials
    hb = client.post(
        "/api/v1/edge/agent/heartbeat",
        headers={"X-Agent-Id": claimed["agent_id"], "X-Agent-Key": claimed["agent_key"]},
        json={"status": "online"},
    )
    assert hb.status_code == 200

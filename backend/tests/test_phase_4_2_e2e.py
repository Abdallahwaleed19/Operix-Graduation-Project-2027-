"""
tests/test_phase_4_2_e2e.py
Phase 4.2 Full End-to-End Integration Suite (TC-01 through TC-05) against
an Alembic-initialized PostgreSQL 19 database with FORCE ROW LEVEL SECURITY,
real Uvicorn HTTP/WebSocket server, EdgeAIWorker, AsyncEventDispatcher, and
SQLiteOfflineQueue.

Skipped unless OPERIX_TEST_PG_URL is set.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
import uuid

import numpy as np
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
import uvicorn
import websockets

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from AI.adapters.fall_adapter import FallAdapter
from AI.inference.model_config import ModelConfig
from EdgeAgent.communication.backend_client import BackendClient
from EdgeAgent.communication.event_dispatcher import AsyncEventDispatcher
from EdgeAgent.cv.ai_worker import EdgeAIWorker

from app.core.database import get_db, set_tenant_context
from app.core.security import create_access_token, hash_password
from app.main import create_application
from app.models.edge import EdgeAgent
from app.models.enums import (
    AlertStatus,
    DeliveryStatus,
    EventType,
    FactoryStatus,
    IncidentState,
    NotificationChannel,
    SeverityLevel,
    SourceStatus,
    UserStatus,
)
from app.models.incidents import Alert, AlertDelivery, Event, Incident, NotificationTarget
from app.models.operational import Camera, SafetyRule
from app.models.tenant import Factory, FactoryMembership, Role, User

PG_TEST_URL = os.environ.get("OPERIX_TEST_PG_URL", "").strip()

pytestmark = pytest.mark.skipif(
    not PG_TEST_URL,
    reason="OPERIX_TEST_PG_URL not set; skipping Phase 4.2 live PostgreSQL E2E tests.",
)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class _UvicornController:
    def __init__(self, app, port: int) -> None:
        self.app = app
        self.port = port
        self.server: uvicorn.Server | None = None
        self.thread: threading.Thread | None = None

    def start(self) -> None:
        config = uvicorn.Config(
            self.app,
            host="127.0.0.1",
            port=self.port,
            log_level="warning",
            lifespan="off",
        )
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        deadline = time.time() + 10.0
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=0.2):
                    return
            except OSError:
                time.sleep(0.05)
        raise RuntimeError(f"Uvicorn failed to bind 127.0.0.1:{self.port}")

    def stop(self) -> None:
        if self.server is not None:
            self.server.should_exit = True
        if self.thread is not None and self.thread.is_alive():
            self.thread.join(timeout=5.0)
        self.server = None
        self.thread = None


@pytest.fixture()
def e2e_env(tmp_path):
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
    agent1_key = "e2e-agent-key-1"
    cam1_id = uuid.uuid4()
    cam2_id = uuid.uuid4()
    now = datetime.now(timezone.utc)

    adb = AdminSession()
    try:
        role_admin = adb.execute(text("SELECT id FROM roles WHERE code = 'factory_admin'")).scalar_one()
        adb.add_all(
            [
                Factory(
                    id=f1_id,
                    name=f"E2E-F1-{f1_id.hex[:6]}",
                    slug=f"e2e-f1-{f1_id.hex[:6]}",
                    status=FactoryStatus.ACTIVE,
                    timezone="UTC",
                    evidence_retention_days=30,
                ),
                Factory(
                    id=f2_id,
                    name=f"E2E-F2-{f2_id.hex[:6]}",
                    slug=f"e2e-f2-{f2_id.hex[:6]}",
                    status=FactoryStatus.ACTIVE,
                    timezone="UTC",
                    evidence_retention_days=30,
                ),
                User(
                    id=u1_id,
                    email=f"e2e1-{u1_id.hex[:6]}@operix.local",
                    password_hash=hash_password("Pass123!"),
                    full_name="E2E Admin 1",
                    status=UserStatus.ACTIVE,
                    activated_at=now,
                ),
                User(
                    id=u2_id,
                    email=f"e2e2-{u2_id.hex[:6]}@operix.local",
                    password_hash=hash_password("Pass123!"),
                    full_name="E2E Admin 2",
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
                    name=f"E2E-Edge-{agent1_id.hex[:6]}",
                    agent_key_hash=_hash_key(agent1_key),
                    status="online",
                    is_active=True,
                ),
                Camera(
                    id=cam1_id,
                    factory_id=f1_id,
                    name=f"E2E-Cam1-{cam1_id.hex[:6]}",
                    current_ip="192.168.50.10",
                    stream_url_ref="rtsp://192.168.50.10:554/stream1",
                    status=SourceStatus.AVAILABLE,
                    is_active=True,
                ),
                Camera(
                    id=cam2_id,
                    factory_id=f2_id,
                    name=f"E2E-Cam2-{cam2_id.hex[:6]}",
                    current_ip="192.168.60.10",
                    stream_url_ref="rtsp://192.168.60.10:554/stream1",
                    status=SourceStatus.AVAILABLE,
                    is_active=True,
                ),
                SafetyRule(
                    id=uuid.uuid4(),
                    factory_id=f1_id,
                    name="E2E PPE Rule",
                    event_type=EventType.PPE_VIOLATION,
                    severity=SeverityLevel.HIGH,
                    min_confidence=0.5,
                    notify=True,
                    is_enabled=True,
                ),
                SafetyRule(
                    id=uuid.uuid4(),
                    factory_id=f1_id,
                    name="E2E Fall Rule",
                    event_type=EventType.FALL,
                    severity=SeverityLevel.CRITICAL,
                    min_confidence=0.4,
                    notify=True,
                    is_enabled=True,
                ),
                NotificationTarget(
                    id=uuid.uuid4(),
                    factory_id=f1_id,
                    label="E2E Dashboard Ops",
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
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_get_db
    # Also ensure WS endpoint uses AppSession
    import app.api.v1.endpoints.websockets as ws_ep

    orig_ws_session_local = ws_ep.SessionLocal
    ws_ep.SessionLocal = AppSession

    port = _free_port()
    srv = _UvicornController(app, port)
    srv.start()

    token_f1 = create_access_token({"sub": str(u1_id), "factory_id": str(f1_id), "role": "factory_admin"})
    token_f2 = create_access_token({"sub": str(u2_id), "factory_id": str(f2_id), "role": "factory_admin"})

    yield {
        "base_url": f"http://127.0.0.1:{port}",
        "ws_base": f"ws://127.0.0.1:{port}",
        "srv": srv,
        "tmp_path": tmp_path,
        "AppSession": AppSession,
        "f1_id": f1_id,
        "f2_id": f2_id,
        "agent1_id": agent1_id,
        "agent1_key": agent1_key,
        "cam1_id": cam1_id,
        "cam2_id": cam2_id,
        "token_f1": token_f1,
        "token_f2": token_f2,
    }

    srv.stop()
    ws_ep.SessionLocal = orig_ws_session_local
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


def test_tc01_tc04_tc05_ppe_e2e_ws_and_isolation(e2e_env):
    async def _run():
        f1_msgs = []
        f2_msgs = []
        ws_url_1 = f"{e2e_env['ws_base']}/ws/events?token={e2e_env['token_f1']}&factory_id={e2e_env['f1_id']}"
        ws_url_2 = f"{e2e_env['ws_base']}/ws/events?token={e2e_env['token_f2']}&factory_id={e2e_env['f2_id']}"

        async with websockets.connect(ws_url_1) as ws1, websockets.connect(ws_url_2) as ws2:
            # Consume initial connection_established frames
            await asyncio.wait_for(ws1.recv(), timeout=3.0)
            await asyncio.wait_for(ws2.recv(), timeout=3.0)

            q_db = e2e_env["tmp_path"] / "tc01_queue.db"
            client = BackendClient(
                e2e_env["base_url"],
                str(e2e_env["agent1_id"]),
                e2e_env["agent1_key"],
                queue_db_path=q_db,
            )
            dispatcher = AsyncEventDispatcher(client=client)
            dispatcher.start()

            worker = EdgeAIWorker(
                model_configs=[
                    ModelConfig(
                        model_id="ppe_mock",
                        task="ppe",
                        provider="mock",
                        extra={
                            "canned_predictions": [
                                {"label": "Hardhat_Not_Worn", "confidence": 0.94, "bbox": [160.0, 90.0, 320.0, 270.0]}
                            ]
                        },
                    )
                ],
                cooldown_seconds=0.0,
                on_events=lambda cam_id, evs: dispatcher.enqueue_events(evs),
            )
            worker.model_manager.register_and_load(worker._model_configs[0])

            t0 = time.perf_counter()
            worker.enqueue_frame(str(e2e_env["cam1_id"]), np.zeros((360, 640, 3), dtype=np.uint8))
            assert worker.process_once() == 1

            # Collect 3 expected WS frames on Factory 1: safety_event, incident_created, alert_created
            for _ in range(3):
                raw = await asyncio.wait_for(ws1.recv(), timeout=5.0)
                f1_msgs.append(json.loads(raw))
            ws_latency_ms = (time.perf_counter() - t0) * 1000.0

            # Factory 2 must receive ZERO events from Factory 1
            with pytest.raises(asyncio.TimeoutError):
                raw2 = await asyncio.wait_for(ws2.recv(), timeout=0.4)
                f2_msgs.append(json.loads(raw2))

            worker.stop()
            dispatcher.stop(timeout_s=5.0)
            assert client.queued_count == 0
            client.close()

            assert {m["type"] for m in f1_msgs} == {"safety_event", "incident_created", "alert_created"}
            assert f2_msgs == []
            print(f"\n[E2E METRIC] TC-01 EdgeAI->PG19->WS end-to-end latency: {ws_latency_ms:.2f} ms")

    asyncio.run(_run())

    # Verify PostgreSQL 19 persistence under FORCE RLS
    s = e2e_env["AppSession"]()
    try:
        assert s.query(Event).count() == 0  # No tenant context -> 0 rows
        set_tenant_context(s, factory_id=e2e_env["f1_id"])
        evs = s.query(Event).all()
        assert len(evs) == 1
        assert evs[0].bbox_x == pytest.approx(0.25)
        assert evs[0].bbox_y == pytest.approx(0.25)
        assert evs[0].bbox_w == pytest.approx(0.25)
        assert evs[0].bbox_h == pytest.approx(0.5)
        assert evs[0].incident_id is not None
        assert s.query(Incident).count() == 1
        assert s.query(Alert).count() == 1
        assert s.query(AlertDelivery).count() == 1
    finally:
        s.close()


def test_tc02_fall_started_ongoing_ended_e2e(e2e_env):
    q_db = e2e_env["tmp_path"] / "tc02_queue.db"
    client = BackendClient(
        e2e_env["base_url"],
        str(e2e_env["agent1_id"]),
        e2e_env["agent1_key"],
        queue_db_path=q_db,
    )
    adapter = FallAdapter(min_confidence=0.5)
    cam_id = str(e2e_env["cam1_id"])

    for state, label, conf, dur in [
        ("started", "fall", 0.91, 0.2),
        ("ongoing", "fall", 0.93, 1.5),
        ("ended", "fall_ended", 0.20, 3.4),
    ]:
        dets = adapter.adapt(
            [
                {
                    "label": label,
                    "confidence": conf,
                    "bbox": [100.0, 50.0, 220.0, 230.0],
                    "track_id": 11,
                    "metadata": {"event_state": state, "fall_duration_s": dur},
                }
            ],
            camera_id=cam_id,
            model_name="fall_detection",
            model_version="1.0",
            is_mock=False,
        )
        assert len(dets) == 1
        payload = dets[0].to_cv_event_ingest(frame_size=[640, 360])
        res = client.submit_cv_event(payload)
        assert res["status"] == "success"

    client.close()

    s = e2e_env["AppSession"]()
    try:
        set_tenant_context(s, factory_id=e2e_env["f1_id"])
        fall_evs = s.query(Event).filter(Event.event_type == EventType.FALL).all()
        assert len(fall_evs) == 3
        inc = s.query(Incident).filter(Incident.incident_type == EventType.FALL).one()
        assert inc.state == IncidentState.RESOLVED
        assert inc.resolved_at is not None
        assert s.query(Alert).count() == 1
        assert s.query(AlertDelivery).count() == 1
    finally:
        s.close()


def test_tc03_offline_queue_restart_and_recovery_e2e(e2e_env):
    q_db = e2e_env["tmp_path"] / "tc03_queue.db"
    c1 = BackendClient(
        e2e_env["base_url"],
        str(e2e_env["agent1_id"]),
        e2e_env["agent1_key"],
        queue_db_path=q_db,
    )

    # 1. Stop backend server to simulate outage
    e2e_env["srv"].stop()

    ev_id = str(uuid.uuid4())
    payload = {
        "event_id": ev_id,
        "event_type": "ppe_violation",
        "event_state": "started",
        "module": "ppe_detection",
        "camera_id": str(e2e_env["cam1_id"]),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "frame_size": [640, 360],
        "bbox": [10.0, 20.0, 110.0, 120.0],
        "confidence": 0.89,
        "attributes": {"violation": "Hardhat_Not_Worn"},
    }
    assert c1.submit_cv_event(payload) is None
    assert c1.queued_count == 1
    c1.close()

    # 2. Restart backend & recreate Edge Agent BackendClient (simulating process restart)
    e2e_env["srv"].start()
    c2 = BackendClient(
        e2e_env["base_url"],
        str(e2e_env["agent1_id"]),
        e2e_env["agent1_key"],
        queue_db_path=q_db,
    )
    assert c2.queued_count == 1
    t0 = time.perf_counter()
    flushed = c2.flush_queue(force=True)
    recovery_ms = (time.perf_counter() - t0) * 1000.0
    assert flushed == 1
    assert c2.queued_count == 0
    c2.close()
    print(f"\n[E2E METRIC] TC-03 Offline SQLite recovery flush latency: {recovery_ms:.2f} ms")

    s = e2e_env["AppSession"]()
    try:
        set_tenant_context(s, factory_id=e2e_env["f1_id"])
        ev = s.get(Event, uuid.UUID(ev_id))
        assert ev is not None
        assert ev.incident_id is not None
    finally:
        s.close()

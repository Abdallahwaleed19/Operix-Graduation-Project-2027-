"""
tests/test_zones_api.py
Comprehensive verification of persistent Monitoring Zones CRUD (/api/v1/zones):
  - Create, list, filter by camera_id & zone_type, get, update (version bump), delete
  - Polygon validation (>= 3 points, normalized [0.0, 1.0] bounds)
  - RBAC enforcement (viewer read-only 403 on mutations; supervisor/admin allowed)
  - Tenant isolation (cross-factory 404 on get/update/delete & cross-factory camera rejection)
  - Audit log recording (zone.create, zone.update, zone.delete)
"""
from __future__ import annotations

from datetime import datetime, timezone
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
from app.models.enums import FactoryStatus, UserStatus
from app.models.operational import Camera, Department, MonitoringZone
from app.models.tenant import Factory, FactoryMembership, Role, User


@pytest.fixture()
def zones_env(tmp_path):
    db_file = tmp_path / "zones_test.db"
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
            MonitoringZone.__table__,
            AuditLog.__table__,
        ],
    )
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    f1_id = uuid.uuid4()
    f2_id = uuid.uuid4()
    admin1_id = uuid.uuid4()
    sup1_id = uuid.uuid4()
    viewer1_id = uuid.uuid4()
    admin2_id = uuid.uuid4()
    cam1_id = uuid.uuid4()
    cam2_id = uuid.uuid4()
    dept1_id = uuid.uuid4()
    now = datetime.now(timezone.utc)

    db = SessionLocal()
    try:
        r_admin = Role(id=uuid.uuid4(), code="factory_admin", name="Factory Admin")
        r_sup = Role(id=uuid.uuid4(), code="safety_supervisor", name="Safety Supervisor")
        r_viewer = Role(id=uuid.uuid4(), code="viewer", name="Viewer")
        db.add_all([r_admin, r_sup, r_viewer])
        db.add_all([
            Factory(id=f1_id, name="Zone Plant 1", slug="zone-plant-1", status=FactoryStatus.ACTIVE),
            Factory(id=f2_id, name="Zone Plant 2", slug="zone-plant-2", status=FactoryStatus.ACTIVE),
            User(id=admin1_id, email="z_admin1@test.local", password_hash=hash_password("Pass123!"), full_name="Admin 1", status=UserStatus.ACTIVE, activated_at=now),
            User(id=sup1_id, email="z_sup1@test.local", password_hash=hash_password("Pass123!"), full_name="Sup 1", status=UserStatus.ACTIVE, activated_at=now),
            User(id=viewer1_id, email="z_viewer1@test.local", password_hash=hash_password("Pass123!"), full_name="Viewer 1", status=UserStatus.ACTIVE, activated_at=now),
            User(id=admin2_id, email="z_admin2@test.local", password_hash=hash_password("Pass123!"), full_name="Admin 2", status=UserStatus.ACTIVE, activated_at=now),
        ])
        db.flush()
        db.add_all([
            FactoryMembership(factory_id=f1_id, user_id=admin1_id, role_id=r_admin.id, is_active=True),
            FactoryMembership(factory_id=f1_id, user_id=sup1_id, role_id=r_sup.id, is_active=True),
            FactoryMembership(factory_id=f1_id, user_id=viewer1_id, role_id=r_viewer.id, is_active=True),
            FactoryMembership(factory_id=f2_id, user_id=admin2_id, role_id=r_admin.id, is_active=True),
            Department(id=dept1_id, factory_id=f1_id, name="Press Line"),
        ])
        db.flush()
        db.add_all([
            Camera(id=cam1_id, factory_id=f1_id, department_id=dept1_id, name="Press Cam 01", stream_url_ref="rtsp://127.0.0.1/c1"),
            Camera(id=cam2_id, factory_id=f2_id, name="Other Factory Cam", stream_url_ref="rtsp://127.0.0.1/c2"),
        ])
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
        "f1_id": f1_id,
        "f2_id": f2_id,
        "cam1_id": cam1_id,
        "cam2_id": cam2_id,
        "dept1_id": dept1_id,
        "admin1_hdr": _hdr(admin1_id, f1_id, "factory_admin"),
        "sup1_hdr": _hdr(sup1_id, f1_id, "safety_supervisor"),
        "viewer1_hdr": _hdr(viewer1_id, f1_id, "viewer"),
        "admin2_hdr": _hdr(admin2_id, f2_id, "factory_admin"),
    }
    engine.dispose()


def test_zones_full_crud_rbac_tenant_isolation_and_audit(zones_env):
    c = zones_env["client"]
    cam1 = str(zones_env["cam1_id"])
    cam2 = str(zones_env["cam2_id"])

    valid_polygon = [
        {"x": 0.1, "y": 0.2},
        {"x": 0.6, "y": 0.2},
        {"x": 0.6, "y": 0.8},
        {"x": 0.1, "y": 0.8},
    ]
    create_payload = {
        "name": "Hydraulic Press Exclusion Zone",
        "camera_id": cam1,
        "zone_type": "restricted",
        "polygon": valid_polygon,
        "is_active": True,
    }

    # 1. Viewer cannot create zones (403), but can list (200)
    assert c.post("/api/v1/zones", json=create_payload, headers=zones_env["viewer1_hdr"]).status_code == 403
    r_empty = c.get("/api/v1/zones", headers=zones_env["viewer1_hdr"])
    assert r_empty.status_code == 200
    assert r_empty.json()["data"]["total"] == 0

    # 2. Polygon validation: < 3 points or out-of-range coordinates rejected with 422
    assert c.post(
        "/api/v1/zones",
        json={**create_payload, "polygon": [{"x": 0.1, "y": 0.2}, {"x": 0.5, "y": 0.5}]},
        headers=zones_env["sup1_hdr"],
    ).status_code == 422
    assert c.post(
        "/api/v1/zones",
        json={**create_payload, "polygon": [{"x": 1.5, "y": 0.2}, {"x": 0.5, "y": 0.5}, {"x": 0.2, "y": 0.8}]},
        headers=zones_env["sup1_hdr"],
    ).status_code == 422

    # 3. Cross-factory camera rejected (404)
    assert c.post(
        "/api/v1/zones",
        json={**create_payload, "camera_id": cam2},
        headers=zones_env["admin1_hdr"],
    ).status_code == 404

    # 4. Supervisor creates zone successfully (201) and inherits camera department_id
    r_create = c.post("/api/v1/zones", json=create_payload, headers=zones_env["sup1_hdr"])
    assert r_create.status_code == 201
    created = r_create.json()["data"]
    zone_id = created["id"]
    assert created["name"] == "Hydraulic Press Exclusion Zone"
    assert created["camera_id"] == cam1
    assert created["camera_name"] == "Press Cam 01"
    assert created["department_id"] == str(zones_env["dept1_id"])
    assert created["zone_type"] == "restricted"
    assert created["version"] == 1
    assert len(created["polygon"]) == 4

    # 5. List & filter by camera_id and zone_type
    r_list = c.get(f"/api/v1/zones?camera_id={cam1}&zone_type=restricted", headers=zones_env["viewer1_hdr"])
    assert r_list.status_code == 200
    assert r_list.json()["data"]["total"] == 1
    assert r_list.json()["data"]["items"][0]["id"] == zone_id

    # 6. Tenant isolation: Factory 2 cannot see, update, or delete Factory 1 zone
    assert c.get("/api/v1/zones", headers=zones_env["admin2_hdr"]).json()["data"]["total"] == 0
    assert c.get(f"/api/v1/zones/{zone_id}", headers=zones_env["admin2_hdr"]).status_code == 404
    assert c.patch(f"/api/v1/zones/{zone_id}", json={"name": "Hijacked"}, headers=zones_env["admin2_hdr"]).status_code == 404
    assert c.delete(f"/api/v1/zones/{zone_id}", headers=zones_env["admin2_hdr"]).status_code == 404

    # 7. Update zone increments version and persists new polygon & zone_type
    assert c.patch(f"/api/v1/zones/{zone_id}", json={"name": "No"}, headers=zones_env["viewer1_hdr"]).status_code == 403
    r_upd = c.patch(
        f"/api/v1/zones/{zone_id}",
        json={
            "name": "Press PPE Perimeter",
            "zone_type": "ppe_required",
            "polygon": [[0.2, 0.2], [0.8, 0.2], [0.5, 0.9]],
        },
        headers=zones_env["admin1_hdr"],
    )
    assert r_upd.status_code == 200
    updated = r_upd.json()["data"]
    assert updated["name"] == "Press PPE Perimeter"
    assert updated["zone_type"] == "ppe_required"
    assert updated["version"] == 2
    assert len(updated["polygon"]) == 3

    # 8. Delete zone
    assert c.delete(f"/api/v1/zones/{zone_id}", headers=zones_env["viewer1_hdr"]).status_code == 403
    r_del = c.delete(f"/api/v1/zones/{zone_id}", headers=zones_env["admin1_hdr"])
    assert r_del.status_code == 200
    assert r_del.json()["data"]["deleted"] is True
    assert c.get(f"/api/v1/zones/{zone_id}", headers=zones_env["admin1_hdr"]).status_code == 404

    # 9. Audit logs recorded create, update, delete for Factory 1 only
    r_audit = c.get("/api/v1/audit-logs?resource_type=monitoring_zone", headers=zones_env["admin1_hdr"])
    assert r_audit.status_code == 200
    actions = {item["action"] for item in r_audit.json()["data"]["items"]}
    assert {"zone.create", "zone.update", "zone.delete"}.issubset(actions)
    assert c.get("/api/v1/audit-logs?resource_type=monitoring_zone", headers=zones_env["admin2_hdr"]).json()["data"]["total"] == 0

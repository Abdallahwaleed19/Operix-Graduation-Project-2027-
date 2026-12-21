"""
app/services/zone_service.py
Tenant-scoped CRUD service for persistent MonitoringZone management.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple
import uuid

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from ..core.errors import ResourceNotFoundException
from ..models.enums import ZoneType
from ..models.operational import Camera, Department, MonitoringZone
from ..schemas.zones import MonitoringZoneCreate, MonitoringZoneResponse, MonitoringZoneUpdate
from .audit_service import AuditService


class ZoneService:
    """Handles tenant-safe CRUD and validation for camera monitoring zones."""

    @staticmethod
    def _serialize(zone: MonitoringZone, camera_name: Optional[str] = None) -> MonitoringZoneResponse:
        return MonitoringZoneResponse(
            id=zone.id,
            factory_id=zone.factory_id,
            camera_id=zone.camera_id,
            camera_name=camera_name,
            department_id=zone.department_id,
            name=zone.name,
            zone_type=zone.zone_type,
            polygon=zone.polygon,
            version=zone.version,
            is_active=zone.is_active,
            created_at=zone.created_at,
            updated_at=zone.updated_at,
        )

    @staticmethod
    def _require_camera_in_factory(db: Session, factory_id: uuid.UUID, camera_id: uuid.UUID) -> Camera:
        camera = db.execute(
            select(Camera).where(Camera.factory_id == factory_id, Camera.id == camera_id)
        ).scalar_one_or_none()
        if camera is None:
            raise ResourceNotFoundException("Camera", camera_id)
        return camera

    @staticmethod
    def _require_department_in_factory(db: Session, factory_id: uuid.UUID, department_id: uuid.UUID) -> Department:
        dept = db.execute(
            select(Department).where(Department.factory_id == factory_id, Department.id == department_id)
        ).scalar_one_or_none()
        if dept is None:
            raise ResourceNotFoundException("Department", department_id)
        return dept

    @classmethod
    def list_zones(
        cls,
        db: Session,
        *,
        factory_id: uuid.UUID,
        camera_id: Optional[uuid.UUID] = None,
        zone_type: Optional[ZoneType] = None,
        is_active: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Tuple[List[MonitoringZoneResponse], int]:
        filters = [MonitoringZone.factory_id == factory_id]
        if camera_id is not None:
            filters.append(MonitoringZone.camera_id == camera_id)
        if zone_type is not None:
            filters.append(MonitoringZone.zone_type == zone_type)
        if is_active is not None:
            filters.append(MonitoringZone.is_active.is_(is_active))

        total = int(
            db.execute(select(func.count()).select_from(MonitoringZone).where(*filters)).scalar_one()
        )
        rows = (
            db.execute(
                select(MonitoringZone)
                .where(*filters)
                .order_by(desc(MonitoringZone.updated_at), MonitoringZone.name.asc())
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        cam_ids = {z.camera_id for z in rows}
        cam_names: Dict[uuid.UUID, str] = {}
        if cam_ids:
            cam_rows = db.execute(
                select(Camera.id, Camera.name).where(
                    Camera.factory_id == factory_id,
                    Camera.id.in_(cam_ids),
                )
            ).all()
            cam_names = {cid: cname for cid, cname in cam_rows}

        return [cls._serialize(z, cam_names.get(z.camera_id)) for z in rows], total

    @classmethod
    def get_zone(
        cls,
        db: Session,
        *,
        factory_id: uuid.UUID,
        zone_id: uuid.UUID,
    ) -> MonitoringZoneResponse:
        zone = db.execute(
            select(MonitoringZone).where(
                MonitoringZone.factory_id == factory_id,
                MonitoringZone.id == zone_id,
            )
        ).scalar_one_or_none()
        if zone is None:
            raise ResourceNotFoundException("MonitoringZone", zone_id)
        cam_name = db.execute(
            select(Camera.name).where(Camera.factory_id == factory_id, Camera.id == zone.camera_id)
        ).scalar_one_or_none()
        return cls._serialize(zone, cam_name)

    @classmethod
    def create_zone(
        cls,
        db: Session,
        *,
        factory_id: uuid.UUID,
        zone_in: MonitoringZoneCreate,
        actor_user_id: Optional[uuid.UUID] = None,
        actor_role: Optional[str] = None,
    ) -> MonitoringZoneResponse:
        camera = cls._require_camera_in_factory(db, factory_id, zone_in.camera_id)
        dept_id = zone_in.department_id
        if dept_id is not None:
            cls._require_department_in_factory(db, factory_id, dept_id)
        elif camera.department_id is not None:
            dept_id = camera.department_id

        polygon_json = [{"x": round(p.x, 5), "y": round(p.y, 5)} for p in zone_in.polygon]
        zone = MonitoringZone(
            factory_id=factory_id,
            camera_id=camera.id,
            department_id=dept_id,
            name=zone_in.name,
            zone_type=zone_in.zone_type,
            polygon=polygon_json,
            version=1,
            is_active=zone_in.is_active,
        )
        db.add(zone)
        db.flush()

        AuditService.record(
            db,
            factory_id=factory_id,
            action="zone.create",
            resource_type="monitoring_zone",
            resource_id=zone.id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            details={
                "name": zone.name,
                "camera_id": str(zone.camera_id),
                "zone_type": zone.zone_type.value,
                "vertex_count": len(polygon_json),
            },
        )
        db.flush()
        db.refresh(zone)
        serialized = cls._serialize(zone, camera.name)
        db.commit()
        return serialized

    @classmethod
    def update_zone(
        cls,
        db: Session,
        *,
        factory_id: uuid.UUID,
        zone_id: uuid.UUID,
        zone_in: MonitoringZoneUpdate,
        actor_user_id: Optional[uuid.UUID] = None,
        actor_role: Optional[str] = None,
    ) -> MonitoringZoneResponse:
        zone = db.execute(
            select(MonitoringZone).where(
                MonitoringZone.factory_id == factory_id,
                MonitoringZone.id == zone_id,
            )
        ).scalar_one_or_none()
        if zone is None:
            raise ResourceNotFoundException("MonitoringZone", zone_id)

        camera_name: Optional[str] = None
        if zone_in.camera_id is not None:
            cam = cls._require_camera_in_factory(db, factory_id, zone_in.camera_id)
            zone.camera_id = cam.id
            camera_name = cam.name
        if zone_in.clear_department:
            zone.department_id = None
        elif zone_in.department_id is not None:
            cls._require_department_in_factory(db, factory_id, zone_in.department_id)
            zone.department_id = zone_in.department_id
        if zone_in.name is not None:
            zone.name = zone_in.name
        if zone_in.zone_type is not None:
            zone.zone_type = zone_in.zone_type
        if zone_in.polygon is not None:
            zone.polygon = [{"x": round(p.x, 5), "y": round(p.y, 5)} for p in zone_in.polygon]
        if zone_in.is_active is not None:
            zone.is_active = zone_in.is_active

        zone.version = int(zone.version or 1) + 1
        db.flush()

        AuditService.record(
            db,
            factory_id=factory_id,
            action="zone.update",
            resource_type="monitoring_zone",
            resource_id=zone.id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            details={
                "name": zone.name,
                "camera_id": str(zone.camera_id),
                "zone_type": zone.zone_type.value,
                "version": zone.version,
                "is_active": zone.is_active,
            },
        )
        db.flush()
        db.refresh(zone)
        if camera_name is None:
            camera_name = db.execute(
                select(Camera.name).where(Camera.factory_id == factory_id, Camera.id == zone.camera_id)
            ).scalar_one_or_none()
        serialized = cls._serialize(zone, camera_name)
        db.commit()
        return serialized

    @classmethod
    def delete_zone(
        cls,
        db: Session,
        *,
        factory_id: uuid.UUID,
        zone_id: uuid.UUID,
        actor_user_id: Optional[uuid.UUID] = None,
        actor_role: Optional[str] = None,
    ) -> dict:
        zone = db.execute(
            select(MonitoringZone).where(
                MonitoringZone.factory_id == factory_id,
                MonitoringZone.id == zone_id,
            )
        ).scalar_one_or_none()
        if zone is None:
            raise ResourceNotFoundException("MonitoringZone", zone_id)

        zone_name = zone.name
        camera_id = str(zone.camera_id)
        db.delete(zone)
        db.flush()

        AuditService.record(
            db,
            factory_id=factory_id,
            action="zone.delete",
            resource_type="monitoring_zone",
            resource_id=zone_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            details={"name": zone_name, "camera_id": camera_id},
        )
        db.commit()
        return {"deleted": True, "id": str(zone_id)}

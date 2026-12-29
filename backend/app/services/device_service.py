"""
app/services/device_service.py
Business logic for tenant-scoped Camera, Sensor, and SensorReading operations.
"""
from datetime import datetime, timezone
import socket
import time
from typing import List, Optional, Tuple
from urllib.parse import urlparse
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.errors import OperixException, ResourceNotFoundException
from ..models.enums import SourceStatus
from ..models.operational import Camera, Department, Sensor, SensorReading
from ..schemas.devices import CameraCreate, CameraUpdate, SensorCreate, SensorUpdate


class DeviceService:
    """Caller owns DB session commit/rollback."""

    @staticmethod
    def _validate_department(db: Session, factory_id: uuid.UUID, department_id: Optional[uuid.UUID]) -> None:
        if department_id is None:
            return
        dept = db.execute(
            select(Department).where(
                Department.factory_id == factory_id,
                Department.id == department_id,
            )
        ).scalar_one_or_none()
        if dept is None:
            raise ResourceNotFoundException("Department", department_id)

    # ── Cameras ───────────────────────────────────────────────────────────────

    @staticmethod
    def list_cameras(
        db: Session,
        factory_id: uuid.UUID,
        status_filter: Optional[SourceStatus] = None,
        is_active: Optional[bool] = None,
        department_id: Optional[uuid.UUID] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[Camera], int]:
        filters = [Camera.factory_id == factory_id]
        if status_filter is not None:
            filters.append(Camera.status == status_filter)
        if is_active is not None:
            filters.append(Camera.is_active == is_active)
        if department_id is not None:
            filters.append(Camera.department_id == department_id)

        total = db.execute(select(func.count()).select_from(Camera).where(*filters)).scalar_one()
        items = (
            db.execute(select(Camera).where(*filters).order_by(Camera.name.asc()).limit(limit).offset(offset))
            .scalars()
            .all()
        )
        return list(items), int(total)

    @staticmethod
    def get_camera(db: Session, factory_id: uuid.UUID, camera_id: uuid.UUID) -> Camera:
        cam = db.execute(
            select(Camera).where(Camera.factory_id == factory_id, Camera.id == camera_id)
        ).scalar_one_or_none()
        if cam is None:
            raise ResourceNotFoundException("Camera", camera_id)
        return cam

    @staticmethod
    def create_camera(db: Session, factory_id: uuid.UUID, cam_in: CameraCreate) -> Camera:
        from ..models.tenant import Factory

        factory = db.execute(select(Factory).where(Factory.id == factory_id)).scalar_one_or_none()
        if factory is not None:
            max_cams = int(getattr(factory, "max_cameras", 16) or 16)
            existing_cams = int(
                db.execute(select(func.count()).select_from(Camera).where(Camera.factory_id == factory_id)).scalar_one()
            )
            if existing_cams >= max_cams:
                raise OperixException(
                    message=f"Subscription camera quota reached ({existing_cams}/{max_cams}). Upgrade your plan to connect more cameras.",
                    status_code=402,
                    error_code="CAMERA_QUOTA_EXCEEDED",
                )

        DeviceService._validate_department(db, factory_id, cam_in.department_id)
        now = datetime.now(timezone.utc)
        cam = Camera(
            factory_id=factory_id,
            department_id=cam_in.department_id,
            name=cam_in.name.strip(),
            camera_type=cam_in.camera_type,
            location_label=cam_in.location_label,
            stream_url_ref=cam_in.stream_url_ref,
            mac_address=cam_in.mac_address.upper() if cam_in.mac_address else None,
            current_ip=cam_in.current_ip,
            previous_ip=cam_in.previous_ip,
            manufacturer=cam_in.manufacturer,
            model=cam_in.model,
            onvif_supported=cam_in.onvif_supported,
            status=SourceStatus.CONFIGURED if cam_in.is_active else SourceStatus.UNAVAILABLE,
            status_since=now,
            is_active=cam_in.is_active,
        )
        db.add(cam)
        try:
            db.flush()
        except IntegrityError as exc:
            raise OperixException(
                message=f"Camera with name '{cam_in.name}' already exists in this factory.",
                status_code=409,
                error_code="DUPLICATE_DEVICE_NAME",
            ) from exc
        db.refresh(cam)
        return cam

    @staticmethod
    def update_camera(
        db: Session,
        factory_id: uuid.UUID,
        camera_id: uuid.UUID,
        cam_in: CameraUpdate,
    ) -> Camera:
        from ..schemas.devices import CameraResponse

        cam = DeviceService.get_camera(db, factory_id, camera_id)
        updates = cam_in.model_dump(exclude_unset=True)
        if "stream_url_ref" in updates and isinstance(updates["stream_url_ref"], str):
            submitted_url = updates["stream_url_ref"]
            masked_existing = CameraResponse._mask_embedded_credentials(cam.stream_url_ref)
            if submitted_url == masked_existing:
                # Preserve existing stored credentials when client submits back the masked URL unchanged
                updates.pop("stream_url_ref", None)
            elif "***:***@" in submitted_url:
                raise OperixException(
                    message="Please provide valid credentials when changing an authenticated stream URL.",
                    status_code=422,
                    error_code="MASKED_STREAM_CREDENTIALS",
                )
        if "department_id" in updates:
            DeviceService._validate_department(db, factory_id, updates["department_id"])
        for field, value in updates.items():
            if field == "status" and value != cam.status:
                cam.status_since = datetime.now(timezone.utc)
            setattr(cam, field, value)
        try:
            db.flush()
        except IntegrityError as exc:
            raise OperixException(
                message="Camera update conflicts with an existing camera name.",
                status_code=409,
                error_code="DUPLICATE_DEVICE_NAME",
            ) from exc
        db.refresh(cam)
        return cam

    @staticmethod
    def toggle_camera(db: Session, factory_id: uuid.UUID, camera_id: uuid.UUID) -> Camera:
        cam = DeviceService.get_camera(db, factory_id, camera_id)
        cam.is_active = not cam.is_active
        cam.status = SourceStatus.AVAILABLE if cam.is_active else SourceStatus.UNAVAILABLE
        cam.status_since = datetime.now(timezone.utc)
        db.flush()
        db.refresh(cam)
        return cam

    @staticmethod
    def get_camera_stream_info(db: Session, factory_id: uuid.UUID, camera_id: uuid.UUID) -> dict:
        cam = DeviceService.get_camera(db, factory_id, camera_id)
        from ..core.config import settings
        from ..core.security import create_stream_token
        from ..models.tenant import Factory
        from ..schemas.devices import CameraResponse
        from .onboarding_service import resolve_factory_media_urls
        from .stream_service import build_stream_path, get_ice_servers, stream_status_tracker

        masked = CameraResponse._mask_embedded_credentials(cam.stream_url_ref)
        path = build_stream_path(factory_id, cam.id)
        factory = db.execute(select(Factory).where(Factory.id == factory_id)).scalar_one_or_none()
        region_urls = resolve_factory_media_urls(getattr(factory, "media_region", None) if factory else None)
        pub_base = region_urls["public_url"].rstrip("/")
        whep_url = f"{pub_base}/{path}/whep" if cam.is_active else None
        read_token = (
            create_stream_token(
                factory_id=str(factory_id),
                camera_id=str(cam.id),
                path=path,
                action="read",
                ttl_seconds=settings.STREAM_TOKEN_TTL_SECONDS,
            )
            if cam.is_active
            else None
        )
        return {
            "camera_id": cam.id,
            "name": cam.name,
            "status": cam.status,
            "stream_status": stream_status_tracker.get_status(factory_id, cam.id) if cam.is_active else "offline",
            "is_active": cam.is_active,
            "playback_mode": "webrtc_whep" if cam.is_active else "disabled",
            "stream_path": path,
            "stream_url_masked": masked,
            "webrtc_url": whep_url,
            "whep_url": whep_url,
            "stream_token": read_token,
            "ice_servers": get_ice_servers(),
            "hls_url": None,
            "snapshot_url": None,
            "onvif_supported": bool(cam.onvif_supported),
            "last_seen_at": cam.last_seen_at,
        }

    @staticmethod
    def test_camera_connection(db: Session, factory_id: uuid.UUID, camera_id: uuid.UUID) -> dict:
        cam = DeviceService.get_camera(db, factory_id, camera_id)
        now = datetime.now(timezone.utc)
        host = cam.current_ip
        port = 554
        if not host and cam.stream_url_ref:
            parsed = urlparse(cam.stream_url_ref)
            if parsed.hostname:
                host = parsed.hostname
            if parsed.port:
                port = parsed.port

        if not host:
            return {
                "camera_id": cam.id,
                "reachable": False,
                "status": cam.status,
                "latency_ms": None,
                "message": "No reachable IP or RTSP host configured on camera.",
                "checked_at": now,
            }

        t0 = time.monotonic()
        try:
            with socket.create_connection((host, port), timeout=1.5):
                latency_ms = max(1, int((time.monotonic() - t0) * 1000))
                cam.last_seen_at = now
                if cam.is_active:
                    cam.status = SourceStatus.AVAILABLE
                    cam.status_since = now
                db.flush()
                return {
                    "camera_id": cam.id,
                    "reachable": True,
                    "status": cam.status,
                    "latency_ms": latency_ms,
                    "message": f"TCP connection to {host}:{port} succeeded.",
                    "checked_at": now,
                }
        except OSError:
            return {
                "camera_id": cam.id,
                "reachable": False,
                "status": cam.status,
                "latency_ms": None,
                "message": f"Camera endpoint {host}:{port} is not reachable from backend (use Edge Agent for local LAN cameras).",
                "checked_at": now,
            }

    # ── Sensors ───────────────────────────────────────────────────────────────

    @staticmethod
    def list_sensors(
        db: Session,
        factory_id: uuid.UUID,
        status_filter: Optional[SourceStatus] = None,
        is_active: Optional[bool] = None,
        department_id: Optional[uuid.UUID] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[Sensor], int]:
        filters = [Sensor.factory_id == factory_id]
        if status_filter is not None:
            filters.append(Sensor.status == status_filter)
        if is_active is not None:
            filters.append(Sensor.is_active == is_active)
        if department_id is not None:
            filters.append(Sensor.department_id == department_id)

        total = db.execute(select(func.count()).select_from(Sensor).where(*filters)).scalar_one()
        items = (
            db.execute(select(Sensor).where(*filters).order_by(Sensor.name.asc()).limit(limit).offset(offset))
            .scalars()
            .all()
        )
        return list(items), int(total)

    @staticmethod
    def get_sensor(db: Session, factory_id: uuid.UUID, sensor_id: uuid.UUID) -> Sensor:
        sensor = db.execute(
            select(Sensor).where(Sensor.factory_id == factory_id, Sensor.id == sensor_id)
        ).scalar_one_or_none()
        if sensor is None:
            raise ResourceNotFoundException("Sensor", sensor_id)
        return sensor

    @staticmethod
    def create_sensor(db: Session, factory_id: uuid.UUID, sensor_in: SensorCreate) -> Sensor:
        DeviceService._validate_department(db, factory_id, sensor_in.department_id)
        now = datetime.now(timezone.utc)
        sensor = Sensor(
            factory_id=factory_id,
            department_id=sensor_in.department_id,
            name=sensor_in.name.strip(),
            sensor_type=sensor_in.sensor_type,
            unit=sensor_in.unit,
            location_label=sensor_in.location_label,
            sampling_interval_s=sensor_in.sampling_interval_s,
            status=SourceStatus.CONFIGURED if sensor_in.is_active else SourceStatus.UNAVAILABLE,
            status_since=now,
            is_active=sensor_in.is_active,
        )
        db.add(sensor)
        try:
            db.flush()
        except IntegrityError as exc:
            raise OperixException(
                message=f"Sensor with name '{sensor_in.name}' already exists in this factory.",
                status_code=409,
                error_code="DUPLICATE_DEVICE_NAME",
            ) from exc
        db.refresh(sensor)
        return sensor

    @staticmethod
    def update_sensor(
        db: Session,
        factory_id: uuid.UUID,
        sensor_id: uuid.UUID,
        sensor_in: SensorUpdate,
    ) -> Sensor:
        sensor = DeviceService.get_sensor(db, factory_id, sensor_id)
        updates = sensor_in.model_dump(exclude_unset=True)
        if "department_id" in updates:
            DeviceService._validate_department(db, factory_id, updates["department_id"])
        for field, value in updates.items():
            if field == "status" and value != sensor.status:
                sensor.status_since = datetime.now(timezone.utc)
            setattr(sensor, field, value)
        try:
            db.flush()
        except IntegrityError as exc:
            raise OperixException(
                message="Sensor update conflicts with an existing sensor name.",
                status_code=409,
                error_code="DUPLICATE_DEVICE_NAME",
            ) from exc
        db.refresh(sensor)
        return sensor

    @staticmethod
    def toggle_sensor(db: Session, factory_id: uuid.UUID, sensor_id: uuid.UUID) -> Sensor:
        sensor = DeviceService.get_sensor(db, factory_id, sensor_id)
        sensor.is_active = not sensor.is_active
        sensor.status = SourceStatus.AVAILABLE if sensor.is_active else SourceStatus.UNAVAILABLE
        sensor.status_since = datetime.now(timezone.utc)
        db.flush()
        db.refresh(sensor)
        return sensor

    @staticmethod
    def list_sensor_readings(
        db: Session,
        factory_id: uuid.UUID,
        sensor_id: uuid.UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[SensorReading], int]:
        DeviceService.get_sensor(db, factory_id, sensor_id)
        filters = [SensorReading.factory_id == factory_id, SensorReading.sensor_id == sensor_id]
        total = db.execute(select(func.count()).select_from(SensorReading).where(*filters)).scalar_one()
        items = (
            db.execute(
                select(SensorReading)
                .where(*filters)
                .order_by(SensorReading.recorded_at.desc())
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        return list(items), int(total)

"""
app/services/stream_service.py
WebRTC WHIP/WHEP stream path mapping, short-lived scoped tokens,
desired stream lists for Edge Agents, MediaMTX HTTP auth verification,
and separated stream publishing status tracking.
"""
from datetime import datetime, timedelta, timezone
import threading
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.database import set_tenant_context
from ..core.logging import logger
from ..core.security import AuthenticationException, create_stream_token, verify_stream_token
from ..models.edge import EdgeAgent
from ..models.operational import Camera
from ..models.tenant import Factory
from .onboarding_service import resolve_factory_media_urls


def build_stream_path(factory_id: uuid.UUID | str, camera_id: uuid.UUID | str) -> str:
    """Deterministic opaque MediaMTX stream path scoped by factory and camera."""
    return f"factory_{factory_id}/cam_{camera_id}"


def get_ice_servers() -> List[Dict[str, Any]]:
    servers: List[Dict[str, Any]] = []
    if settings.WEBRTC_STUN_URL:
        servers.append({"urls": settings.WEBRTC_STUN_URL})
    if settings.WEBRTC_TURN_URL:
        turn: Dict[str, Any] = {"urls": settings.WEBRTC_TURN_URL}
        if settings.WEBRTC_TURN_USERNAME:
            turn["username"] = settings.WEBRTC_TURN_USERNAME
        if settings.WEBRTC_TURN_CREDENTIAL:
            turn["credential"] = settings.WEBRTC_TURN_CREDENTIAL
        servers.append(turn)
    return servers


class StreamStatusTracker:
    """Thread-safe tracker separating stream publishing state from Camera.status."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._states: Dict[str, Dict[str, Any]] = {}

    def set_status(
        self,
        factory_id: uuid.UUID | str,
        camera_id: uuid.UUID | str,
        stream_status: str,
        detail: Optional[str] = None,
    ) -> None:
        key = f"{factory_id}:{camera_id}"
        with self._lock:
            self._states[key] = {
                "stream_status": stream_status,
                "detail": detail,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

    def get_status(self, factory_id: uuid.UUID | str, camera_id: uuid.UUID | str) -> str:
        key = f"{factory_id}:{camera_id}"
        with self._lock:
            entry = self._states.get(key)
            return entry["stream_status"] if entry else "offline"


stream_status_tracker = StreamStatusTracker()


class StreamService:
    """Coordinates Edge Agent WHIP publishing, browser WHEP playback, and MediaMTX auth."""

    @staticmethod
    def get_desired_streams_for_agent(db: Session, agent: EdgeAgent) -> List[Dict[str, Any]]:
        cameras = (
            db.execute(
                select(Camera)
                .where(
                    Camera.factory_id == agent.factory_id,
                    Camera.is_active.is_(True),
                )
                .order_by(Camera.name.asc())
            )
            .scalars()
            .all()
        )
        ttl = settings.STREAM_TOKEN_TTL_SECONDS
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl)
        factory = db.execute(select(Factory).where(Factory.id == agent.factory_id)).scalar_one_or_none()
        region_urls = resolve_factory_media_urls(getattr(factory, "media_region", None) if factory else None)
        whip_base = region_urls["whip_url"].rstrip("/")

        items: List[Dict[str, Any]] = []
        for cam in cameras:
            path = build_stream_path(agent.factory_id, cam.id)
            token = create_stream_token(
                factory_id=str(agent.factory_id),
                camera_id=str(cam.id),
                path=path,
                action="publish",
                ttl_seconds=ttl,
            )
            items.append(
                {
                    "camera_id": cam.id,
                    "name": cam.name,
                    "stream_path": path,
                    "rtsp_url": cam.stream_url_ref,
                    "whip_url": f"{whip_base}/{path}/whip",
                    "publish_token": token,
                    "expires_at": expires_at,
                    "mac_address": cam.mac_address,
                    "current_ip": cam.current_ip,
                }
            )
        return items

    @staticmethod
    def authorize_mediamtx_request(
        db: Session,
        token: str,
        path: str,
        action: str,
    ) -> bool:
        if not token or not path or action not in ("publish", "read"):
            return False
        try:
            payload = verify_stream_token(token)
        except AuthenticationException:
            return False

        token_action = payload.get("action")
        token_path = payload.get("path")
        raw_factory = payload.get("factory_id")
        raw_camera = payload.get("camera_id")
        if token_action != action or token_path != path or not raw_factory or not raw_camera:
            return False

        try:
            factory_uuid = uuid.UUID(str(raw_factory))
            camera_uuid = uuid.UUID(str(raw_camera))
        except ValueError:
            return False

        if build_stream_path(factory_uuid, camera_uuid) != path:
            return False

        set_tenant_context(db, factory_id=factory_uuid)
        cam = db.execute(
            select(Camera).where(
                Camera.factory_id == factory_uuid,
                Camera.id == camera_uuid,
                Camera.is_active.is_(True),
            )
        ).scalar_one_or_none()
        if cam is None:
            return False

        if action == "publish":
            stream_status_tracker.set_status(factory_uuid, camera_uuid, "publishing")
            logger.info("Authorized MediaMTX publish for path=%s", path)
        return True

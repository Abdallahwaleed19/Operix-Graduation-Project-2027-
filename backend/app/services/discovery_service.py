"""
app/services/discovery_service.py
Business logic for OptiWork Edge Agent registration, heartbeats, smart camera discovery,
MAC-based matching with conflict detection, and admin confirmation.
"""
from datetime import datetime, timedelta, timezone
import hmac
import re
import secrets
from typing import List, Optional, Tuple
from urllib.parse import urlsplit, urlunsplit
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ..core.errors import OperixException, ResourceNotFoundException
from ..core.security import generate_refresh_token, hash_refresh_token
from ..models.edge import CameraDiscoverySession, DiscoveredCamera, EdgeAgent, EdgePairingRequest
from ..models.enums import SourceStatus
from ..models.operational import Camera
from ..schemas.devices import CameraCreate
from ..schemas.edge import (
    AgentCameraStatusReportRequest,
    DiscoveredCameraReportItem,
    DiscoveryConfirmRequest,
    DiscoveryResultSubmitRequest,
    DiscoverySessionCreateRequest,
    EdgeAgentHeartbeatRequest,
    EdgeAgentRegisterRequest,
)
from .device_service import DeviceService

_URL_CREDENTIALS_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s]+)@")


def _mask_rtsp_urls(urls: Optional[List[str]]) -> Optional[List[str]]:
    if not urls:
        return urls
    return [_URL_CREDENTIALS_RE.sub(r"\1***:***@", u) for u in urls]


class DiscoveryService:
    """Tenant-safe service for Edge Agents and Smart Camera Discovery."""

    # ── Edge Agents ───────────────────────────────────────────────────────────

    @staticmethod
    def register_agent(
        db: Session,
        factory_id: uuid.UUID,
        req: EdgeAgentRegisterRequest,
    ) -> Tuple[EdgeAgent, str]:
        raw_key = f"opx_edge_{generate_refresh_token()}"
        agent = EdgeAgent(
            factory_id=factory_id,
            name=req.name.strip(),
            agent_key_hash=hash_refresh_token(raw_key),
            status="pending",
            version=req.version,
            hostname=req.hostname,
            network_cidrs=req.network_cidrs,
            is_active=True,
        )
        db.add(agent)
        try:
            db.flush()
        except IntegrityError as exc:
            raise OperixException(
                message=f"Edge agent with name '{req.name}' already exists in this factory.",
                status_code=409,
                error_code="DUPLICATE_EDGE_AGENT_NAME",
            ) from exc
        db.refresh(agent)
        return agent, raw_key

    @staticmethod
    def list_agents(db: Session, factory_id: uuid.UUID) -> Tuple[List[EdgeAgent], int]:
        total = db.execute(
            select(func.count()).select_from(EdgeAgent).where(EdgeAgent.factory_id == factory_id)
        ).scalar_one()
        items = (
            db.execute(
                select(EdgeAgent)
                .where(EdgeAgent.factory_id == factory_id)
                .order_by(EdgeAgent.created_at.desc())
            )
            .scalars()
            .all()
        )
        return list(items), int(total)

    @staticmethod
    def rotate_agent_key(
        db: Session,
        factory_id: uuid.UUID,
        agent_id: uuid.UUID,
    ) -> Tuple[EdgeAgent, str]:
        agent = db.execute(
            select(EdgeAgent).where(EdgeAgent.factory_id == factory_id, EdgeAgent.id == agent_id)
        ).scalar_one_or_none()
        if agent is None:
            raise ResourceNotFoundException("EdgeAgent", agent_id)
        raw_key = f"opx_edge_{generate_refresh_token()}"
        agent.agent_key_hash = hash_refresh_token(raw_key)
        db.flush()
        db.refresh(agent)
        return agent, raw_key

    @staticmethod
    def delete_agent(
        db: Session,
        factory_id: uuid.UUID,
        agent_id: uuid.UUID,
    ) -> None:
        agent = db.execute(
            select(EdgeAgent).where(EdgeAgent.factory_id == factory_id, EdgeAgent.id == agent_id)
        ).scalar_one_or_none()
        if agent is None:
            raise ResourceNotFoundException("EdgeAgent", agent_id)
        db.delete(agent)
        db.flush()

    @staticmethod
    def delete_discovery_session(
        db: Session,
        factory_id: uuid.UUID,
        session_id: uuid.UUID,
    ) -> None:
        sess = db.execute(
            select(CameraDiscoverySession).where(
                CameraDiscoverySession.factory_id == factory_id,
                CameraDiscoverySession.id == session_id,
            )
        ).scalar_one_or_none()
        if sess is None:
            raise ResourceNotFoundException("CameraDiscoverySession", session_id)
        db.delete(sess)
        db.flush()

    @staticmethod
    def record_heartbeat(
        db: Session,
        agent: EdgeAgent,
        req: EdgeAgentHeartbeatRequest,
    ) -> List[CameraDiscoverySession]:
        now = datetime.now(timezone.utc)
        agent.status = req.status
        agent.last_heartbeat_at = now
        if req.version is not None:
            agent.version = req.version
        if req.hostname is not None:
            agent.hostname = req.hostname
        if req.network_cidrs is not None:
            agent.network_cidrs = req.network_cidrs

        pending = (
            db.execute(
                select(CameraDiscoverySession)
                .where(
                    CameraDiscoverySession.factory_id == agent.factory_id,
                    CameraDiscoverySession.status == "pending",
                    (CameraDiscoverySession.agent_id == agent.id)
                    | (CameraDiscoverySession.agent_id.is_(None)),
                )
                .order_by(CameraDiscoverySession.created_at.asc())
            )
            .scalars()
            .all()
        )
        for sess in pending:
            if sess.agent_id is None:
                sess.agent_id = agent.id
            sess.status = "dispatched"
        db.flush()
        return list(pending)

    # ── Discovery Sessions ────────────────────────────────────────────────────

    @staticmethod
    def start_discovery_session(
        db: Session,
        factory_id: uuid.UUID,
        user_id: uuid.UUID,
        req: DiscoverySessionCreateRequest,
    ) -> CameraDiscoverySession:
        if req.agent_id is not None:
            agent = db.execute(
                select(EdgeAgent).where(
                    EdgeAgent.factory_id == factory_id,
                    EdgeAgent.id == req.agent_id,
                    EdgeAgent.is_active.is_(True),
                )
            ).scalar_one_or_none()
            if agent is None:
                raise ResourceNotFoundException("EdgeAgent", req.agent_id)

        session = CameraDiscoverySession(
            factory_id=factory_id,
            agent_id=req.agent_id,
            requested_by=user_id,
            status="pending",
            target_cidrs=req.target_cidrs,
        )
        db.add(session)
        db.flush()
        db.refresh(session)
        return session

    @staticmethod
    def list_discovery_sessions(
        db: Session,
        factory_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> Tuple[List[CameraDiscoverySession], int]:
        total = db.execute(
            select(func.count())
            .select_from(CameraDiscoverySession)
            .where(CameraDiscoverySession.factory_id == factory_id)
        ).scalar_one()
        items = (
            db.execute(
                select(CameraDiscoverySession)
                .options(selectinload(CameraDiscoverySession.discovered_cameras))
                .where(CameraDiscoverySession.factory_id == factory_id)
                .order_by(CameraDiscoverySession.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        return list(items), int(total)

    @staticmethod
    def get_discovery_session(
        db: Session,
        factory_id: uuid.UUID,
        session_id: uuid.UUID,
    ) -> CameraDiscoverySession:
        sess = db.execute(
            select(CameraDiscoverySession)
            .options(selectinload(CameraDiscoverySession.discovered_cameras))
            .where(
                CameraDiscoverySession.factory_id == factory_id,
                CameraDiscoverySession.id == session_id,
            )
        ).scalar_one_or_none()
        if sess is None:
            raise ResourceNotFoundException("CameraDiscoverySession", session_id)
        return sess

    @staticmethod
    def submit_discovery_results(
        db: Session,
        agent: EdgeAgent,
        session_id: uuid.UUID,
        req: DiscoveryResultSubmitRequest,
    ) -> CameraDiscoverySession:
        sess = db.execute(
            select(CameraDiscoverySession).where(
                CameraDiscoverySession.factory_id == agent.factory_id,
                CameraDiscoverySession.id == session_id,
            )
        ).scalar_one_or_none()
        if sess is None:
            raise ResourceNotFoundException("CameraDiscoverySession", session_id)

        now = datetime.now(timezone.utc)
        sess.agent_id = agent.id
        sess.status = req.status
        sess.error_message = req.error_message
        sess.completed_at = now

        if req.status == "completed":
            factory_cameras = (
                db.execute(select(Camera).where(Camera.factory_id == agent.factory_id))
                .scalars()
                .all()
            )
            for item in req.cameras:
                DiscoveryService._process_discovered_item(db, agent.factory_id, sess.id, item, factory_cameras, now)

        db.flush()
        return DiscoveryService.get_discovery_session(db, agent.factory_id, sess.id)

    @staticmethod
    def _process_discovered_item(
        db: Session,
        factory_id: uuid.UUID,
        session_id: uuid.UUID,
        item: DiscoveredCameraReportItem,
        factory_cameras: List[Camera],
        now: datetime,
    ) -> DiscoveredCamera:
        norm_mac = item.mac_address.strip().upper() if item.mac_address else None
        matched_cam: Optional[Camera] = None
        match_status = "discovered"
        conflict_reason: Optional[str] = None

        if item.mac_confidence == "confirmed" and norm_mac:
            mac_matches = [c for c in factory_cameras if (c.mac_address or "").upper() == norm_mac]
            if len(mac_matches) == 1:
                matched_cam = mac_matches[0]
                if matched_cam.current_ip and matched_cam.current_ip != item.ip_address:
                    matched_cam.previous_ip = matched_cam.current_ip
                    matched_cam.current_ip = item.ip_address
                    match_status = "ip_updated"
                else:
                    if not matched_cam.current_ip:
                        matched_cam.current_ip = item.ip_address
                    match_status = "matched"
                matched_cam.last_seen_at = now
                if item.onvif_supported:
                    matched_cam.onvif_supported = True
                if item.manufacturer and not matched_cam.manufacturer:
                    matched_cam.manufacturer = item.manufacturer
                if item.model and not matched_cam.model:
                    matched_cam.model = item.model
            elif len(mac_matches) > 1:
                match_status = "conflict"
                conflict_reason = "Multiple registered cameras share this MAC address."
            else:
                ip_matches = [c for c in factory_cameras if c.current_ip == item.ip_address]
                if ip_matches and ip_matches[0].mac_address and ip_matches[0].mac_address.upper() != norm_mac:
                    match_status = "conflict"
                    conflict_reason = (
                        f"IP {item.ip_address} is assigned to camera '{ip_matches[0].name}' "
                        f"with a different MAC address."
                    )
        else:
            ip_matches = [c for c in factory_cameras if c.current_ip == item.ip_address]
            if ip_matches:
                match_status = "conflict"
                conflict_reason = (
                    f"IP {item.ip_address} matches registered camera '{ip_matches[0].name}', "
                    "but MAC confidence is not confirmed; manual confirmation required."
                )

        record = DiscoveredCamera(
            factory_id=factory_id,
            session_id=session_id,
            matched_camera_id=matched_cam.id if matched_cam else None,
            mac_address=norm_mac,
            mac_confidence=item.mac_confidence,
            ip_address=item.ip_address,
            manufacturer=item.manufacturer,
            model=item.model,
            onvif_supported=item.onvif_supported,
            rtsp_available=item.rtsp_available,
            rtsp_urls=_mask_rtsp_urls(item.rtsp_urls),
            match_status=match_status,
            conflict_reason=conflict_reason,
        )
        db.add(record)
        return record

    @staticmethod
    def confirm_discovered_camera(
        db: Session,
        factory_id: uuid.UUID,
        user_id: uuid.UUID,
        discovered_id: uuid.UUID,
        req: DiscoveryConfirmRequest,
    ) -> dict:
        disc = db.execute(
            select(DiscoveredCamera).where(
                DiscoveredCamera.factory_id == factory_id,
                DiscoveredCamera.id == discovered_id,
            )
        ).scalar_one_or_none()
        if disc is None:
            raise ResourceNotFoundException("DiscoveredCamera", discovered_id)
        if disc.match_status == "rejected":
            raise OperixException(
                message="Discovered camera was already rejected and cannot be approved.",
                status_code=409,
                error_code="DISCOVERED_CAMERA_REJECTED",
            )
        if disc.match_status == "confirmed" and disc.matched_camera_id is not None:
            raise OperixException(
                message="Discovered camera has already been confirmed.",
                status_code=409,
                error_code="ALREADY_CONFIRMED",
            )

        now = datetime.now(timezone.utc)
        if req.existing_camera_id is not None:
            cam = DeviceService.get_camera(db, factory_id, req.existing_camera_id)
            if cam.current_ip and cam.current_ip != disc.ip_address:
                cam.previous_ip = cam.current_ip
            cam.current_ip = disc.ip_address
            if disc.mac_address and disc.mac_confidence == "confirmed":
                cam.mac_address = disc.mac_address
            if disc.manufacturer and not cam.manufacturer:
                cam.manufacturer = disc.manufacturer
            if disc.model and not cam.model:
                cam.model = disc.model
            cam.onvif_supported = cam.onvif_supported or disc.onvif_supported
            cam.last_seen_at = now
            action = "linked_existing"
        else:
            cam_name = (req.name or f"Camera-{disc.ip_address}").strip()
            default_url = (
                disc.rtsp_urls[0]
                if disc.rtsp_urls
                else f"rtsp://{disc.ip_address}:554/stream1"
            )
            cam_create = CameraCreate(
                name=cam_name,
                camera_type=req.camera_type,
                department_id=req.department_id,
                location_label=req.location_label,
                stream_url_ref=req.stream_url_ref or default_url,
                mac_address=disc.mac_address if disc.mac_confidence == "confirmed" else None,
                current_ip=disc.ip_address,
                manufacturer=disc.manufacturer,
                model=disc.model,
                onvif_supported=disc.onvif_supported,
            )
            cam = DeviceService.create_camera(db, factory_id, cam_create)
            cam.last_seen_at = now
            action = "registered_new"

        disc.matched_camera_id = cam.id
        disc.match_status = "confirmed"
        disc.confirmed_by = user_id
        disc.confirmed_at = now
        db.flush()
        return {
            "discovered_camera_id": disc.id,
            "camera_id": cam.id,
            "match_status": disc.match_status,
            "action": action,
        }

    @staticmethod
    def reject_discovered_camera(
        db: Session,
        factory_id: uuid.UUID,
        user_id: uuid.UUID,
        discovered_id: uuid.UUID,
        reason: Optional[str] = None,
    ) -> dict:
        disc = db.execute(
            select(DiscoveredCamera).where(
                DiscoveredCamera.factory_id == factory_id,
                DiscoveredCamera.id == discovered_id,
            )
        ).scalar_one_or_none()
        if disc is None:
            raise ResourceNotFoundException("DiscoveredCamera", discovered_id)
        if disc.match_status == "confirmed":
            raise OperixException(
                message="Confirmed camera cannot be rejected via discovery.",
                status_code=409,
                error_code="ALREADY_CONFIRMED",
            )
        now = datetime.now(timezone.utc)
        disc.match_status = "rejected"
        disc.conflict_reason = reason or "Rejected by administrator."
        disc.confirmed_by = user_id
        disc.confirmed_at = now
        db.flush()
        return {
            "discovered_camera_id": disc.id,
            "match_status": disc.match_status,
            "reason": disc.conflict_reason,
        }

    @staticmethod
    def _replace_rtsp_host(rtsp_url: str, new_ip: str) -> str:
        """Replace only the hostname/IP in an RTSP URL, preserving credentials, port, and path."""
        if not rtsp_url or not new_ip:
            return rtsp_url
        try:
            parts = urlsplit(rtsp_url)
            if not parts.scheme or not parts.hostname:
                return rtsp_url
            userinfo = ""
            if parts.username is not None:
                userinfo = parts.username
                if parts.password is not None:
                    userinfo = f"{userinfo}:{parts.password}"
                userinfo = f"{userinfo}@"
            host = f"[{new_ip}]" if ":" in new_ip and not new_ip.startswith("[") else new_ip
            port = f":{parts.port}" if parts.port is not None else ""
            return urlunsplit((parts.scheme, f"{userinfo}{host}{port}", parts.path, parts.query, parts.fragment))
        except ValueError:
            return rtsp_url

    @staticmethod
    def update_camera_statuses_from_agent(
        db: Session,
        agent: EdgeAgent,
        req: AgentCameraStatusReportRequest,
    ) -> int:
        now = datetime.now(timezone.utc)
        updated = 0
        for item in req.items:
            cam = db.execute(
                select(Camera).where(
                    Camera.factory_id == agent.factory_id,
                    Camera.id == item.camera_id,
                )
            ).scalar_one_or_none()
            if cam is None:
                continue
            if cam.status != item.status:
                cam.status = item.status
                cam.status_since = now
            if item.mac_address:
                norm_mac = item.mac_address.strip().replace("-", ":").upper()
                if not cam.mac_address and len(norm_mac) == 17:
                    cam.mac_address = norm_mac
            if item.current_ip:
                new_ip = item.current_ip.strip()
                if cam.current_ip and cam.current_ip != new_ip:
                    cam.previous_ip = cam.current_ip
                cam.current_ip = new_ip
                if cam.stream_url_ref and cam.stream_url_ref.lower().startswith("rtsp://"):
                    rebound_url = DiscoveryService._replace_rtsp_host(cam.stream_url_ref, new_ip)
                    if rebound_url != cam.stream_url_ref:
                        cam.stream_url_ref = rebound_url
            if item.status == SourceStatus.AVAILABLE:
                cam.last_seen_at = now
            updated += 1
        db.flush()
        return updated

    # ── Zero-Config Auto-Pairing ──────────────────────────────────────────────

    @staticmethod
    def create_pairing_request(
        db: Session,
        hostname: Optional[str],
        version: Optional[str],
        network_cidrs: Optional[List[str]],
    ) -> dict:
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(minutes=15)
        code = f"OPX-{secrets.randbelow(900000) + 100000}"
        raw_secret = generate_refresh_token()
        req = EdgePairingRequest(
            pairing_code=code,
            pairing_secret_hash=hash_refresh_token(raw_secret),
            hostname=hostname,
            version=version,
            network_cidrs=network_cidrs,
            status="pending",
            expires_at=expires_at,
        )
        db.add(req)
        db.flush()
        return {
            "pairing_id": req.id,
            "pairing_code": req.pairing_code,
            "pairing_secret": raw_secret,
            "expires_at": req.expires_at,
        }

    @staticmethod
    def pair_agent_by_code(
        db: Session,
        factory_id: uuid.UUID,
        pairing_code: str,
        name: Optional[str] = None,
    ) -> EdgeAgent:
        norm_code = pairing_code.strip().upper()
        req = db.execute(
            select(EdgePairingRequest).where(EdgePairingRequest.pairing_code == norm_code)
        ).scalar_one_or_none()
        if req is None:
            raise ResourceNotFoundException("EdgePairingRequest", norm_code)

        now = datetime.now(timezone.utc)
        expires_at = req.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at < now:
            req.status = "expired"
            db.flush()
            raise OperixException(
                message="Pairing code has expired. Restart the Edge Agent to generate a new code.",
                status_code=410,
                error_code="PAIRING_CODE_EXPIRED",
            )
        if req.status != "pending":
            raise OperixException(
                message="Pairing code has already been used.",
                status_code=409,
                error_code="PAIRING_CODE_ALREADY_USED",
            )

        agent_name = (name or req.hostname or f"Edge-{norm_code}").strip()
        agent, raw_key = DiscoveryService.register_agent(
            db,
            factory_id,
            EdgeAgentRegisterRequest(
                name=agent_name,
                hostname=req.hostname,
                version=req.version or "1.0.0",
                network_cidrs=req.network_cidrs,
            ),
        )
        req.status = "paired"
        req.factory_id = factory_id
        req.agent_id = agent.id
        req.issued_agent_key = raw_key
        db.flush()
        return agent

    @staticmethod
    def poll_pairing_request(
        db: Session,
        pairing_id: uuid.UUID,
        pairing_secret: str,
    ) -> dict:
        req = db.execute(
            select(EdgePairingRequest).where(EdgePairingRequest.id == pairing_id)
        ).scalar_one_or_none()
        if req is None:
            raise ResourceNotFoundException("EdgePairingRequest", pairing_id)

        if not hmac.compare_digest(hash_refresh_token(pairing_secret), req.pairing_secret_hash):
            raise OperixException(
                message="Invalid pairing secret.",
                status_code=401,
                error_code="INVALID_PAIRING_SECRET",
            )

        now = datetime.now(timezone.utc)
        expires_at = req.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if req.status == "pending" and expires_at < now:
            req.status = "expired"
            db.flush()
            return {"status": "expired", "agent_id": None, "agent_key": None}

        if req.status == "paired" and req.issued_agent_key:
            key = req.issued_agent_key
            req.issued_agent_key = None
            req.status = "claimed"
            db.flush()
            return {"status": "paired", "agent_id": req.agent_id, "agent_key": key}

        return {"status": req.status, "agent_id": req.agent_id, "agent_key": None}

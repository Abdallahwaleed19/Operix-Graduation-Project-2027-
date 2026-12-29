"""
app/api/v1/endpoints/edge_agents.py
REST API endpoints for OptiWork Edge Agents and Smart Camera Discovery.
"""
from collections import defaultdict, deque
from datetime import datetime, timezone
import threading
import time
from typing import Deque, Dict, Optional, Tuple
from urllib.parse import parse_qs
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ....core.database import get_db, set_tenant_context
from ....core.security import AuthorizationException
from ....core.websocket import ws_manager
from ....models.edge import EdgeAgent
from ....models.operational import Camera
from ....schemas.common import APIResponse, APIResponseMeta
from ....schemas.events import CVEventIngest, EventIngestResponse
from ....schemas.edge import (
    AgentCameraStatusReportRequest,
    AgentStreamStatusReportRequest,
    DesiredStreamItem,
    DesiredStreamsResponse,
    DiscoveryConfirmRequest,
    DiscoveryConfirmResponse,
    DiscoveryRejectRequest,
    DiscoveryRejectResponse,
    DiscoveryResultSubmitRequest,
    DiscoverySessionCreateRequest,
    DiscoverySessionListResponse,
    DiscoverySessionResponse,
    EdgeAgentHeartbeatRequest,
    EdgeAgentHeartbeatResponse,
    EdgeAgentListResponse,
    EdgeAgentPairConfirmRequest,
    EdgeAgentPendingCommand,
    EdgeAgentRegisterRequest,
    EdgeAgentRegisterResponse,
    EdgeAgentResponse,
    EdgePairingPollRequest,
    EdgePairingPollResponse,
    EdgePairingRequestCreate,
    EdgePairingRequestResponse,
    LiveOverlayFrameRequest,
    MediaMTXAuthRequest,
)
from ....services.ai_model_registry_service import AIModelRegistryService
from ....services.discovery_service import DiscoveryService
from ....services.event_service import EventService
from ....services.object_storage_service import ObjectStorageService
from ....services.stream_service import StreamService, stream_status_tracker
from ...deps import AuthenticatedUser, get_current_user_context, require_edge_agent_auth

router = APIRouter(prefix="/edge", tags=["Edge Agents & Camera Discovery"])

_ADMIN_ROLES = frozenset({"safety_supervisor", "factory_manager", "factory_admin", "platform_admin"})
_STRICT_ADMIN_ROLES = frozenset({"factory_admin", "platform_admin"})


def _require_admin(user: AuthenticatedUser) -> None:
    if user.role.strip().lower() not in _ADMIN_ROLES:
        raise AuthorizationException(
            "Insufficient permissions to manage edge agents or camera discovery.",
            error_code="INSUFFICIENT_PERMISSIONS",
        )


def _require_strict_admin(user: AuthenticatedUser) -> None:
    if user.role.strip().lower() not in _STRICT_ADMIN_ROLES:
        raise AuthorizationException(
            "Only Administrators can delete edge agents or discovery sessions.",
            error_code="INSUFFICIENT_PERMISSIONS",
        )


def _get_scoped_db(
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> Session:
    set_tenant_context(db, factory_id=user.factory_id, user_id=user.user_id)
    return db


# ── Admin / Operator Endpoints ────────────────────────────────────────────────

@router.post(
    "/agents",
    response_model=APIResponse[EdgeAgentRegisterResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Register Edge Agent",
)
def register_edge_agent(
    req: EdgeAgentRegisterRequest,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[EdgeAgentRegisterResponse]:
    _require_admin(user)
    agent, raw_key = DiscoveryService.register_agent(db, user.factory_id, req)
    return APIResponse(
        status="success",
        data=EdgeAgentRegisterResponse(
            agent=EdgeAgentResponse.model_validate(agent),
            agent_key=raw_key,
        ),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.get(
    "/agents",
    response_model=APIResponse[EdgeAgentListResponse],
    status_code=status.HTTP_200_OK,
    summary="List Edge Agents",
)
def list_edge_agents(
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[EdgeAgentListResponse]:
    items, total = DiscoveryService.list_agents(db, user.factory_id)
    return APIResponse(
        status="success",
        data=EdgeAgentListResponse(
            items=[EdgeAgentResponse.model_validate(a) for a in items],
            total=total,
        ),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.post(
    "/agents/{agent_id}/rotate-key",
    response_model=APIResponse[EdgeAgentRegisterResponse],
    status_code=status.HTTP_200_OK,
    summary="Rotate Edge Agent Secret Key",
)
def rotate_edge_agent_key(
    agent_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[EdgeAgentRegisterResponse]:
    _require_admin(user)
    agent, raw_key = DiscoveryService.rotate_agent_key(db, user.factory_id, agent_id)
    return APIResponse(
        status="success",
        data=EdgeAgentRegisterResponse(
            agent=EdgeAgentResponse.model_validate(agent),
            agent_key=raw_key,
        ),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.post(
    "/discovery/sessions",
    response_model=APIResponse[DiscoverySessionResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Start Smart Camera Discovery Session",
)
def start_discovery_session(
    req: DiscoverySessionCreateRequest,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[DiscoverySessionResponse]:
    _require_admin(user)
    sess = DiscoveryService.start_discovery_session(db, user.factory_id, user.user_id, req)
    full_sess = DiscoveryService.get_discovery_session(db, user.factory_id, sess.id)
    return APIResponse(
        status="success",
        data=DiscoverySessionResponse.model_validate(full_sess),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.get(
    "/discovery/sessions",
    response_model=APIResponse[DiscoverySessionListResponse],
    status_code=status.HTTP_200_OK,
    summary="List Camera Discovery Sessions",
)
def list_discovery_sessions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[DiscoverySessionListResponse]:
    items, total = DiscoveryService.list_discovery_sessions(db, user.factory_id, limit=limit, offset=offset)
    return APIResponse(
        status="success",
        data=DiscoverySessionListResponse(
            items=[DiscoverySessionResponse.model_validate(s) for s in items],
            total=total,
        ),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.get(
    "/discovery/sessions/{session_id}",
    response_model=APIResponse[DiscoverySessionResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Discovery Session Details",
)
def get_discovery_session(
    session_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[DiscoverySessionResponse]:
    sess = DiscoveryService.get_discovery_session(db, user.factory_id, session_id)
    return APIResponse(
        status="success",
        data=DiscoverySessionResponse.model_validate(sess),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.post(
    "/discovery/cameras/{discovered_id}/confirm",
    response_model=APIResponse[DiscoveryConfirmResponse],
    status_code=status.HTTP_200_OK,
    summary="Confirm Discovered Camera Registration or Link",
)
def confirm_discovered_camera(
    discovered_id: uuid.UUID,
    req: DiscoveryConfirmRequest,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[DiscoveryConfirmResponse]:
    _require_admin(user)
    res = DiscoveryService.confirm_discovered_camera(db, user.factory_id, user.user_id, discovered_id, req)
    return APIResponse(
        status="success",
        data=DiscoveryConfirmResponse(**res),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.post(
    "/discovery/cameras/{discovered_id}/reject",
    response_model=APIResponse[DiscoveryRejectResponse],
    status_code=status.HTTP_200_OK,
    summary="Reject Discovered Camera",
)
def reject_discovered_camera(
    discovered_id: uuid.UUID,
    req: DiscoveryRejectRequest = DiscoveryRejectRequest(),
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[DiscoveryRejectResponse]:
    _require_admin(user)
    res = DiscoveryService.reject_discovered_camera(
        db, user.factory_id, user.user_id, discovered_id, reason=req.reason
    )
    return APIResponse(
        status="success",
        data=DiscoveryRejectResponse(**res),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.delete(
    "/agents/{agent_id}",
    response_model=APIResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Delete Edge Agent (Administrator Only)",
)
def delete_edge_agent(
    agent_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[dict]:
    _require_strict_admin(user)
    DiscoveryService.delete_agent(db, user.factory_id, agent_id)
    return APIResponse(
        status="success",
        data={"deleted": True, "agent_id": str(agent_id)},
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.delete(
    "/discovery/sessions/{session_id}",
    response_model=APIResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Delete Discovery Session (Administrator Only)",
)
def delete_discovery_session(
    session_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[dict]:
    _require_strict_admin(user)
    DiscoveryService.delete_discovery_session(db, user.factory_id, session_id)
    return APIResponse(
        status="success",
        data={"deleted": True, "session_id": str(session_id)},
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


# ── Edge Agent Outbound Protocol Endpoints ────────────────────────────────────

@router.post(
    "/agent/heartbeat",
    response_model=APIResponse[EdgeAgentHeartbeatResponse],
    status_code=status.HTTP_200_OK,
    summary="Edge Agent Heartbeat & Command Poll",
)
def agent_heartbeat(
    req: EdgeAgentHeartbeatRequest,
    agent: EdgeAgent = Depends(require_edge_agent_auth),
    db: Session = Depends(get_db),
) -> APIResponse[EdgeAgentHeartbeatResponse]:
    pending = DiscoveryService.record_heartbeat(db, agent, req)
    commands = [
        EdgeAgentPendingCommand(
            command_type="discover_cameras",
            session_id=s.id,
            target_cidrs=s.target_cidrs,
            created_at=s.created_at,
        )
        for s in pending
    ]
    return APIResponse(
        status="success",
        data=EdgeAgentHeartbeatResponse(
            agent_id=agent.id,
            factory_id=agent.factory_id,
            acknowledged_at=agent.last_heartbeat_at,
            pending_commands=commands,
        ),
        meta=APIResponseMeta(factory_id=agent.factory_id),
    )


@router.post(
    "/agent/discovery/{session_id}/results",
    response_model=APIResponse[DiscoverySessionResponse],
    status_code=status.HTTP_200_OK,
    summary="Submit Edge Agent Discovery Results",
)
def submit_discovery_results(
    session_id: uuid.UUID,
    req: DiscoveryResultSubmitRequest,
    agent: EdgeAgent = Depends(require_edge_agent_auth),
    db: Session = Depends(get_db),
) -> APIResponse[DiscoverySessionResponse]:
    sess = DiscoveryService.submit_discovery_results(db, agent, session_id, req)
    return APIResponse(
        status="success",
        data=DiscoverySessionResponse.model_validate(sess),
        meta=APIResponseMeta(factory_id=agent.factory_id),
    )


@router.post(
    "/agent/cameras/status",
    response_model=APIResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Report Camera Health Statuses from Edge Agent",
)
def report_camera_statuses(
    req: AgentCameraStatusReportRequest,
    agent: EdgeAgent = Depends(require_edge_agent_auth),
    db: Session = Depends(get_db),
) -> APIResponse[dict]:
    count = DiscoveryService.update_camera_statuses_from_agent(db, agent, req)
    return APIResponse(
        status="success",
        data={"updated_count": count},
        meta=APIResponseMeta(factory_id=agent.factory_id),
    )


# ── Zero-Config Auto-Pairing Endpoints ────────────────────────────────────────

@router.post(
    "/agent/pairing/request",
    response_model=APIResponse[EdgePairingRequestResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Request Short-Lived Pairing Code for Edge Agent",
)
def request_edge_pairing(
    req: EdgePairingRequestCreate,
    db: Session = Depends(get_db),
) -> APIResponse[EdgePairingRequestResponse]:
    res = DiscoveryService.create_pairing_request(
        db,
        hostname=req.hostname,
        version=req.version,
        network_cidrs=req.network_cidrs,
    )
    return APIResponse(status="success", data=EdgePairingRequestResponse(**res))


@router.post(
    "/agent/pairing/poll",
    response_model=APIResponse[EdgePairingPollResponse],
    status_code=status.HTTP_200_OK,
    summary="Poll Pairing Approval Status",
)
def poll_edge_pairing(
    req: EdgePairingPollRequest,
    db: Session = Depends(get_db),
) -> APIResponse[EdgePairingPollResponse]:
    res = DiscoveryService.poll_pairing_request(db, req.pairing_id, req.pairing_secret)
    return APIResponse(status="success", data=EdgePairingPollResponse(**res))


@router.post(
    "/agents/pair",
    response_model=APIResponse[EdgeAgentResponse],
    status_code=status.HTTP_200_OK,
    summary="Pair Edge Agent Using Short-Lived Pairing Code",
)
def pair_edge_agent(
    req: EdgeAgentPairConfirmRequest,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[EdgeAgentResponse]:
    _require_admin(user)
    agent = DiscoveryService.pair_agent_by_code(
        db, user.factory_id, req.pairing_code, name=req.name
    )
    return APIResponse(
        status="success",
        data=EdgeAgentResponse.model_validate(agent),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


# ── WebRTC Desired Streams & MediaMTX Authorization ───────────────────────────

@router.get(
    "/agent/streams/desired",
    response_model=APIResponse[DesiredStreamsResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Desired Active Camera Streams for Authenticated Edge Agent",
)
def get_desired_streams(
    agent: EdgeAgent = Depends(require_edge_agent_auth),
    db: Session = Depends(get_db),
) -> APIResponse[DesiredStreamsResponse]:
    items = StreamService.get_desired_streams_for_agent(db, agent)
    return APIResponse(
        status="success",
        data=DesiredStreamsResponse(
            items=[DesiredStreamItem(**i) for i in items],
            total=len(items),
        ),
        meta=APIResponseMeta(factory_id=agent.factory_id),
    )


@router.post(
    "/agent/streams/status",
    response_model=APIResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Report Stream Publishing Status from Edge Agent",
)
def report_stream_statuses(
    req: AgentStreamStatusReportRequest,
    agent: EdgeAgent = Depends(require_edge_agent_auth),
) -> APIResponse[dict]:
    for item in req.items:
        stream_status_tracker.set_status(
            agent.factory_id,
            item.camera_id,
            item.stream_status,
            detail=item.detail,
        )
    return APIResponse(
        status="success",
        data={"updated_count": len(req.items)},
        meta=APIResponseMeta(factory_id=agent.factory_id),
    )


_EDGE_EVENT_RATE_LOCK = threading.Lock()
_EDGE_EVENT_TIMESTAMPS: Dict[uuid.UUID, Deque[float]] = defaultdict(deque)
EDGE_EVENT_RATE_LIMIT = 120
EDGE_EVENT_RATE_WINDOW_S = 60.0

_EDGE_OVERLAY_RATE_LOCK = threading.Lock()
_EDGE_OVERLAY_TIMESTAMPS: Dict[uuid.UUID, Deque[float]] = defaultdict(deque)
EDGE_OVERLAY_RATE_LIMIT = 900
EDGE_OVERLAY_RATE_WINDOW_S = 60.0

_EDGE_OVERLAY_CAM_CACHE_LOCK = threading.Lock()
_EDGE_OVERLAY_CAM_CACHE: Dict[Tuple[uuid.UUID, uuid.UUID], float] = {}
_EDGE_OVERLAY_CAM_CACHE_TTL_S = 10.0


def _check_edge_overlay_rate_limit(agent_id: uuid.UUID) -> None:
    now = time.monotonic()
    with _EDGE_OVERLAY_RATE_LOCK:
        q = _EDGE_OVERLAY_TIMESTAMPS[agent_id]
        while q and (now - q[0]) > EDGE_OVERLAY_RATE_WINDOW_S:
            q.popleft()
        if len(q) >= EDGE_OVERLAY_RATE_LIMIT:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Edge agent live detection overlay rate limit exceeded.",
                headers={"Retry-After": "2"},
            )
        q.append(now)


def _ensure_overlay_camera_authorized(
    db: Session,
    factory_id: uuid.UUID,
    camera_id: uuid.UUID,
) -> None:
    now = time.monotonic()
    cache_key = (factory_id, camera_id)
    with _EDGE_OVERLAY_CAM_CACHE_LOCK:
        expires_at = _EDGE_OVERLAY_CAM_CACHE.get(cache_key)
        if expires_at is not None and now < expires_at:
            return

    camera = db.execute(
        select(Camera).where(
            Camera.id == camera_id,
            Camera.factory_id == factory_id,
        )
    ).scalar_one_or_none()
    if camera is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Camera is not authorized for this Edge Agent's factory.",
        )
    if not camera.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Camera is disabled.",
        )
    with _EDGE_OVERLAY_CAM_CACHE_LOCK:
        _EDGE_OVERLAY_CAM_CACHE[cache_key] = now + _EDGE_OVERLAY_CAM_CACHE_TTL_S


def _check_edge_event_rate_limit(agent_id: uuid.UUID) -> None:
    now = time.monotonic()
    with _EDGE_EVENT_RATE_LOCK:
        q = _EDGE_EVENT_TIMESTAMPS[agent_id]
        while q and (now - q[0]) > EDGE_EVENT_RATE_WINDOW_S:
            q.popleft()
        if len(q) >= EDGE_EVENT_RATE_LIMIT:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Edge agent event ingestion rate limit exceeded.",
                headers={"Retry-After": "10"},
            )
        q.append(now)


@router.post(
    "/agent/events",
    response_model=APIResponse[EventIngestResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Ingest CV Safety Event from Authenticated Edge Agent",
)
async def ingest_edge_agent_event(
    event_in: CVEventIngest,
    background_tasks: BackgroundTasks,
    agent: EdgeAgent = Depends(require_edge_agent_auth),
    db: Session = Depends(get_db),
) -> APIResponse[EventIngestResponse]:
    _check_edge_event_rate_limit(agent.id)

    try:
        camera_uuid = uuid.UUID(event_in.camera_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="camera_id must be a valid UUID.",
        ) from exc

    camera = db.execute(
        select(Camera).where(
            Camera.id == camera_uuid,
            Camera.factory_id == agent.factory_id,
        )
    ).scalar_one_or_none()
    if camera is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Camera is not authorized for this Edge Agent's factory.",
        )
    if not camera.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Camera is disabled.",
        )

    agent_factory_id = agent.factory_id
    result = await EventService.ingest_event(
        event_in=event_in,
        factory_id=agent_factory_id,
        db=db,
        broadcast=True,
        background_tasks=background_tasks,
    )
    return APIResponse[EventIngestResponse](
        status="success",
        data=result,
        meta=APIResponseMeta(factory_id=agent_factory_id, api_version="v1"),
    )


@router.post(
    "/agent/detections",
    response_model=APIResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Broadcast Real-Time AI Overlay Detections (Non-Persistent)",
)
async def broadcast_edge_agent_detections(
    req: LiveOverlayFrameRequest,
    agent: EdgeAgent = Depends(require_edge_agent_auth),
    db: Session = Depends(get_db),
) -> APIResponse[dict]:
    """
    Lightweight, non-persistent real-time AI detection overlay broadcast.
    Used for instant green (PPE compliant) and red (PPE violation / fall) boxes
    on Live Monitoring without creating false incidents or DB write bloat.
    """
    _check_edge_overlay_rate_limit(agent.id)
    agent_factory_id = agent.factory_id
    _ensure_overlay_camera_authorized(db, agent_factory_id, req.camera_id)

    ws_packet = {
        "type": "live_detections",
        "factory_id": str(agent_factory_id),
        "data": {
            "camera_id": str(req.camera_id),
            "frame_size": req.frame_size,
            "captured_at": (
                req.captured_at.isoformat()
                if req.captured_at is not None
                else datetime.now(timezone.utc).isoformat()
            ),
            "latency_ms": req.latency_ms,
            "detections": [d.model_dump(exclude_none=True) for d in req.detections],
            "summary": req.summary,
        },
        "sent_at": datetime.now(timezone.utc).isoformat(),
    }
    clients_notified = await ws_manager.broadcast_to_factory(agent_factory_id, ws_packet)
    return APIResponse[dict](
        status="success",
        data={
            "camera_id": str(req.camera_id),
            "detections_count": len(req.detections),
            "clients_notified": clients_notified,
        },
        meta=APIResponseMeta(factory_id=agent_factory_id, api_version="v1"),
    )


@router.post(
    "/streams/authorize",
    status_code=status.HTTP_200_OK,
    summary="MediaMTX HTTP Authentication Webhook",
)
def authorize_mediamtx_stream(
    req: MediaMTXAuthRequest,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> dict:
    raw_token = (req.token or "").strip()
    if not raw_token and req.query:
        qs = parse_qs(req.query)
        raw_token = (qs.get("jwt") or qs.get("token") or [""])[0].strip()
    if not raw_token and authorization:
        raw_token = authorization.strip()
    if not raw_token and req.password:
        raw_token = req.password.strip()
    if raw_token.lower().startswith("bearer "):
        raw_token = raw_token.split(" ", 1)[1].strip()

    norm_action = "read" if req.action in ("read", "playback") else req.action
    allowed = StreamService.authorize_mediamtx_request(
        db=db,
        token=raw_token,
        path=req.path,
        action=norm_action,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized stream access.",
        )
    return {"status": "authorized"}


@router.get(
    "/models/sync",
    response_model=APIResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Edge Agent OTA Sync: Active AI Models & Per-Camera Assignments",
)
def edge_sync_ai_models(
    agent: EdgeAgent = Depends(require_edge_agent_auth),
    db: Session = Depends(get_db),
) -> APIResponse[dict]:
    payload = AIModelRegistryService.build_edge_ota_sync_payload(db, agent.factory_id)
    return APIResponse(
        status="success",
        data=payload,
        meta=APIResponseMeta(factory_id=agent.factory_id),
    )


@router.get(
    "/models/{model_id}/weights",
    status_code=status.HTTP_200_OK,
    summary="Edge Agent OTA Download: Model Weights Binary",
)
def edge_download_ai_model_weights(
    model_id: uuid.UUID,
    agent: EdgeAgent = Depends(require_edge_agent_auth),
    db: Session = Depends(get_db),
) -> Response:
    model = AIModelRegistryService.get_model(db, agent.factory_id, model_id)
    if not model.weights_storage_key:
        raise HTTPException(status_code=404, detail="No weights stored for this model.")
    data = ObjectStorageService.get_bytes(
        factory_id=agent.factory_id,
        category="models",
        storage_key=model.weights_storage_key,
    )
    if data is None:
        raise HTTPException(status_code=404, detail="Weights binary not found.")
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"X-Model-SHA256": model.sha256 or ""},
    )

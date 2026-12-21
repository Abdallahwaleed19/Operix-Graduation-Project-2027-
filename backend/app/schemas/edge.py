"""
app/schemas/edge.py
Pydantic schemas for OptiWork Edge Agents and Smart Camera Discovery.
"""
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
import uuid

from pydantic import BaseModel, ConfigDict, Field

from ..models.enums import CameraType, SourceStatus


class EdgeAgentRegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    hostname: Optional[str] = Field(default=None, max_length=120)
    version: Optional[str] = Field(default="1.0.0", max_length=32)
    network_cidrs: Optional[List[str]] = None


class EdgeAgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    factory_id: uuid.UUID
    name: str
    status: str
    version: Optional[str] = None
    hostname: Optional[str] = None
    network_cidrs: Optional[List[str]] = None
    last_heartbeat_at: Optional[datetime] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class EdgeAgentRegisterResponse(BaseModel):
    """Returned on registration or key rotation; `agent_key` is shown once only."""
    agent: EdgeAgentResponse
    agent_key: str


class EdgeAgentListResponse(BaseModel):
    items: List[EdgeAgentResponse]
    total: int


class EdgeAgentHeartbeatRequest(BaseModel):
    status: Literal["online", "degraded", "busy"] = "online"
    version: Optional[str] = Field(default=None, max_length=32)
    hostname: Optional[str] = Field(default=None, max_length=120)
    network_cidrs: Optional[List[str]] = None
    active_cameras: int = Field(default=0, ge=0)


class EdgeAgentPendingCommand(BaseModel):
    command_type: Literal["discover_cameras"]
    session_id: uuid.UUID
    target_cidrs: Optional[List[str]] = None
    created_at: datetime


class EdgeAgentHeartbeatResponse(BaseModel):
    agent_id: uuid.UUID
    factory_id: uuid.UUID
    acknowledged_at: datetime
    pending_commands: List[EdgeAgentPendingCommand] = Field(default_factory=list)


class DiscoverySessionCreateRequest(BaseModel):
    agent_id: Optional[uuid.UUID] = None
    target_cidrs: Optional[List[str]] = None


class DiscoveredCameraReportItem(BaseModel):
    ip_address: str = Field(..., min_length=3, max_length=45)
    mac_address: Optional[str] = Field(default=None, max_length=17)
    mac_confidence: Literal["confirmed", "inferred", "unknown"] = "unknown"
    manufacturer: Optional[str] = Field(default=None, max_length=80)
    model: Optional[str] = Field(default=None, max_length=80)
    onvif_supported: bool = False
    rtsp_available: bool = False
    rtsp_urls: Optional[List[str]] = None


class DiscoveryResultSubmitRequest(BaseModel):
    status: Literal["completed", "failed"] = "completed"
    error_message: Optional[str] = None
    cameras: List[DiscoveredCameraReportItem] = Field(default_factory=list)


class DiscoveredCameraResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    factory_id: uuid.UUID
    session_id: uuid.UUID
    matched_camera_id: Optional[uuid.UUID] = None
    mac_address: Optional[str] = None
    mac_confidence: str
    ip_address: str
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    onvif_supported: bool
    rtsp_available: bool
    rtsp_urls: Optional[List[str]] = None
    match_status: str
    conflict_reason: Optional[str] = None
    confirmed_by: Optional[uuid.UUID] = None
    confirmed_at: Optional[datetime] = None
    created_at: datetime


class DiscoverySessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    factory_id: uuid.UUID
    agent_id: Optional[uuid.UUID] = None
    requested_by: Optional[uuid.UUID] = None
    status: str
    target_cidrs: Optional[List[str]] = None
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    discovered_cameras: List[DiscoveredCameraResponse] = Field(default_factory=list)


class DiscoverySessionListResponse(BaseModel):
    items: List[DiscoverySessionResponse]
    total: int


class DiscoveryConfirmRequest(BaseModel):
    """Admin confirmation of a discovered camera: either register new or link to existing."""
    existing_camera_id: Optional[uuid.UUID] = None
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    camera_type: CameraType = CameraType.CCTV
    department_id: Optional[uuid.UUID] = None
    location_label: Optional[str] = Field(default=None, max_length=200)
    stream_url_ref: Optional[str] = Field(default=None, min_length=1, max_length=500)


class DiscoveryConfirmResponse(BaseModel):
    discovered_camera_id: uuid.UUID
    camera_id: uuid.UUID
    match_status: str
    action: Literal["registered_new", "linked_existing"]


class DiscoveryRejectRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=300)


class DiscoveryRejectResponse(BaseModel):
    discovered_camera_id: uuid.UUID
    match_status: str
    reason: Optional[str] = None


class AgentCameraStatusItem(BaseModel):
    camera_id: uuid.UUID
    status: SourceStatus
    current_ip: Optional[str] = Field(default=None, max_length=45)
    mac_address: Optional[str] = Field(default=None, max_length=17)
    latency_ms: Optional[int] = Field(default=None, ge=0)


class AgentCameraStatusReportRequest(BaseModel):
    items: List[AgentCameraStatusItem] = Field(default_factory=list)


class EdgePairingRequestCreate(BaseModel):
    hostname: Optional[str] = Field(default=None, max_length=120)
    version: Optional[str] = Field(default="1.0.0", max_length=32)
    network_cidrs: Optional[List[str]] = None


class EdgePairingRequestResponse(BaseModel):
    pairing_id: uuid.UUID
    pairing_code: str
    pairing_secret: str
    expires_at: datetime


class EdgePairingPollRequest(BaseModel):
    pairing_id: uuid.UUID
    pairing_secret: str = Field(..., min_length=16, max_length=256)


class EdgePairingPollResponse(BaseModel):
    status: Literal["pending", "paired", "claimed", "expired"]
    agent_id: Optional[uuid.UUID] = None
    agent_key: Optional[str] = None


class EdgeAgentPairConfirmRequest(BaseModel):
    pairing_code: str = Field(..., min_length=4, max_length=16)
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)


class DesiredStreamItem(BaseModel):
    camera_id: uuid.UUID
    name: str
    stream_path: str
    rtsp_url: str
    whip_url: str
    publish_token: str
    expires_at: datetime
    mac_address: Optional[str] = None
    current_ip: Optional[str] = None


class DesiredStreamsResponse(BaseModel):
    items: List[DesiredStreamItem] = Field(default_factory=list)
    total: int


class AgentStreamStatusItem(BaseModel):
    camera_id: uuid.UUID
    stream_status: Literal["offline", "publishing", "live", "reconnecting", "error"]
    detail: Optional[str] = Field(default=None, max_length=300)


class AgentStreamStatusReportRequest(BaseModel):
    items: List[AgentStreamStatusItem] = Field(default_factory=list)


class MediaMTXAuthRequest(BaseModel):
    user: Optional[str] = None
    password: Optional[str] = None
    token: Optional[str] = None
    ip: Optional[str] = None
    action: str
    path: str
    protocol: Optional[str] = None
    id: Optional[str] = None
    query: Optional[str] = None


class LiveOverlayDetectionItem(BaseModel):
    id: str = Field(..., min_length=1, max_length=64)
    kind: Literal["person", "ppe", "fall", "object"] = "object"
    status: Literal["ok", "violation", "fall", "warning", "neutral"] = "neutral"
    label: str = Field(..., min_length=1, max_length=120)
    confidence: float = Field(..., ge=0.0, le=1.0)
    bbox_x: float = Field(..., ge=0.0, le=1.0)
    bbox_y: float = Field(..., ge=0.0, le=1.0)
    bbox_w: float = Field(..., ge=0.0, le=1.0)
    bbox_h: float = Field(..., ge=0.0, le=1.0)
    attached: Optional[bool] = None


class LiveOverlayFrameRequest(BaseModel):
    camera_id: uuid.UUID
    frame_size: Optional[List[int]] = Field(default=None, min_length=2, max_length=2)
    captured_at: Optional[datetime] = None
    latency_ms: Optional[float] = Field(default=None, ge=0.0)
    detections: List[LiveOverlayDetectionItem] = Field(default_factory=list, max_length=60)
    summary: Dict[str, Any] = Field(default_factory=dict)

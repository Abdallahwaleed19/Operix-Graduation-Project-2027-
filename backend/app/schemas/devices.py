"""
app/schemas/devices.py
Pydantic schemas for Cameras and Sensors Management API (/api/v1/devices/*).
"""
from datetime import datetime
import re
from typing import Any, Dict, List, Optional
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..models.enums import CameraType, SensorType, SourceStatus

_URL_CREDENTIALS_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s]+)@")


class CameraCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    camera_type: CameraType = CameraType.CCTV
    department_id: Optional[uuid.UUID] = None
    location_label: Optional[str] = Field(default=None, max_length=200)
    stream_url_ref: str = Field(..., min_length=1, max_length=500)
    is_active: bool = True
    mac_address: Optional[str] = Field(default=None, max_length=17)
    current_ip: Optional[str] = Field(default=None, max_length=45)
    previous_ip: Optional[str] = Field(default=None, max_length=45)
    manufacturer: Optional[str] = Field(default=None, max_length=80)
    model: Optional[str] = Field(default=None, max_length=80)
    onvif_supported: bool = False


class CameraUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    camera_type: Optional[CameraType] = None
    department_id: Optional[uuid.UUID] = None
    location_label: Optional[str] = Field(default=None, max_length=200)
    stream_url_ref: Optional[str] = Field(default=None, min_length=1, max_length=500)
    status: Optional[SourceStatus] = None
    is_active: Optional[bool] = None
    mac_address: Optional[str] = Field(default=None, max_length=17)
    current_ip: Optional[str] = Field(default=None, max_length=45)
    previous_ip: Optional[str] = Field(default=None, max_length=45)
    manufacturer: Optional[str] = Field(default=None, max_length=80)
    model: Optional[str] = Field(default=None, max_length=80)
    onvif_supported: Optional[bool] = None


class CameraResponse(BaseModel):
    """
    Public camera metadata.
    `stream_url_ref` is a secret-store reference or RTSP stream reference;
    any embedded `user:pass@` URL credentials are masked before serialization.
    """
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    factory_id: uuid.UUID
    department_id: Optional[uuid.UUID] = None
    name: str
    camera_type: CameraType
    location_label: Optional[str] = None
    stream_url_ref: str
    mac_address: Optional[str] = None
    current_ip: Optional[str] = None
    previous_ip: Optional[str] = None
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    onvif_supported: bool = False
    last_seen_at: Optional[datetime] = None
    status: SourceStatus
    status_since: datetime
    is_active: bool
    created_at: datetime
    updated_at: datetime

    @field_validator("stream_url_ref", mode="before")
    @classmethod
    def _mask_embedded_credentials(cls, value: str) -> str:
        if isinstance(value, str):
            return _URL_CREDENTIALS_RE.sub(r"\1***:***@", value)
        return value


class CameraStreamInfoResponse(BaseModel):
    """Safe browser-facing stream metadata (never exposes raw RTSP credentials)."""
    camera_id: uuid.UUID
    name: str
    status: SourceStatus
    stream_status: str = "offline"
    is_active: bool
    playback_mode: str = "webrtc_whep"
    stream_path: Optional[str] = None
    stream_url_masked: str
    webrtc_url: Optional[str] = None
    whep_url: Optional[str] = None
    stream_token: Optional[str] = None
    ice_servers: List[Dict[str, Any]] = Field(default_factory=list)
    hls_url: Optional[str] = None
    snapshot_url: Optional[str] = None
    onvif_supported: bool = False
    last_seen_at: Optional[datetime] = None


class CameraConnectionTestResponse(BaseModel):
    camera_id: uuid.UUID
    reachable: bool
    status: SourceStatus
    latency_ms: Optional[int] = None
    message: str
    checked_at: datetime


class CameraDetectionIngestRequest(BaseModel):
    event_id: Optional[uuid.UUID] = None
    event_type: str = Field(..., min_length=1, max_length=64)
    confidence: float = Field(..., ge=0.0, le=1.0)
    occurred_at: Optional[datetime] = None
    bbox: Optional[List[float]] = Field(default=None, min_length=4, max_length=4)
    frame_size: Optional[List[int]] = Field(default=None, min_length=2, max_length=2)
    track_id: Optional[int] = None
    payload: Dict[str, Any] = Field(default_factory=dict)


class CameraDetectionIngestResponse(BaseModel):
    camera_id: uuid.UUID
    event_id: uuid.UUID
    status: str
    incident_id: Optional[uuid.UUID] = None


class CameraListResponse(BaseModel):
    items: List[CameraResponse]
    total: int


class SensorCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    sensor_type: SensorType = SensorType.TEMPERATURE
    unit: str = Field(default="C", min_length=1, max_length=8)
    department_id: Optional[uuid.UUID] = None
    location_label: Optional[str] = Field(default=None, max_length=200)
    sampling_interval_s: int = Field(default=60, ge=1)
    is_active: bool = True


class SensorUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    sensor_type: Optional[SensorType] = None
    unit: Optional[str] = Field(default=None, min_length=1, max_length=8)
    department_id: Optional[uuid.UUID] = None
    location_label: Optional[str] = Field(default=None, max_length=200)
    sampling_interval_s: Optional[int] = Field(default=None, ge=1)
    status: Optional[SourceStatus] = None
    is_active: Optional[bool] = None


class SensorResponse(BaseModel):
    """Public sensor metadata (explicitly excludes device_key_hash)."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    factory_id: uuid.UUID
    department_id: Optional[uuid.UUID] = None
    name: str
    sensor_type: SensorType
    unit: str
    location_label: Optional[str] = None
    sampling_interval_s: int
    status: SourceStatus
    status_since: datetime
    is_active: bool
    created_at: datetime
    updated_at: datetime


class SensorListResponse(BaseModel):
    items: List[SensorResponse]
    total: int


class SensorReadingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sensor_id: uuid.UUID
    recorded_at: datetime
    factory_id: uuid.UUID
    value: float
    ingested_at: datetime


class SensorReadingListResponse(BaseModel):
    items: List[SensorReadingResponse]
    total: int

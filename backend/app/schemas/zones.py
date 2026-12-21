"""
app/schemas/zones.py
Pydantic v2 schemas for persistent Monitoring Zones CRUD and polygon calibration.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional
import uuid

from pydantic import BaseModel, Field, field_validator, model_validator

from ..models.enums import ZoneType


class ZonePoint(BaseModel):
    """Normalized 2D polygon vertex in [0.0, 1.0] camera frame coordinates."""

    x: float = Field(..., ge=0.0, le=1.0, description="Normalized horizontal coordinate (0..1)")
    y: float = Field(..., ge=0.0, le=1.0, description="Normalized vertical coordinate (0..1)")

    @model_validator(mode="before")
    @classmethod
    def coerce_sequence(cls, value: Any) -> Any:
        if isinstance(value, (list, tuple)) and len(value) == 2:
            return {"x": value[0], "y": value[1]}
        return value


class MonitoringZoneCreate(BaseModel):
    """Payload to create a persistent camera monitoring zone."""

    name: str = Field(..., min_length=1, max_length=100, description="Human-readable zone label")
    camera_id: uuid.UUID = Field(..., description="Camera UUID within the same tenant factory")
    department_id: Optional[uuid.UUID] = Field(
        default=None,
        description="Optional department UUID within the same tenant factory",
    )
    zone_type: ZoneType = Field(default=ZoneType.RESTRICTED, description="Zone enforcement classification")
    polygon: List[ZonePoint] = Field(
        ...,
        min_length=3,
        max_length=32,
        description="Ordered polygon vertices (>= 3 normalized [0..1] points)",
    )
    is_active: bool = Field(default=True, description="Whether the monitoring zone is enabled")

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Zone name must not be blank.")
        return cleaned


class MonitoringZoneUpdate(BaseModel):
    """Partial update payload for an existing monitoring zone."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    camera_id: Optional[uuid.UUID] = None
    department_id: Optional[uuid.UUID] = None
    clear_department: Optional[bool] = Field(
        default=False,
        description="Set true to detach department_id explicitly",
    )
    zone_type: Optional[ZoneType] = None
    polygon: Optional[List[ZonePoint]] = Field(default=None, min_length=3, max_length=32)
    is_active: Optional[bool] = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Zone name must not be blank.")
        return cleaned


class MonitoringZoneResponse(BaseModel):
    """Serialized persistent MonitoringZone representation."""

    id: uuid.UUID
    factory_id: uuid.UUID
    camera_id: uuid.UUID
    camera_name: Optional[str] = None
    department_id: Optional[uuid.UUID] = None
    name: str
    zone_type: ZoneType
    polygon: List[ZonePoint]
    version: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class MonitoringZoneListResponse(BaseModel):
    """Paginated list envelope for monitoring zones."""

    items: List[MonitoringZoneResponse]
    total: int

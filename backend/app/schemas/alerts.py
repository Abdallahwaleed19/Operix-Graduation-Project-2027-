"""
app/schemas/alerts.py
Pydantic schemas for Alerts REST API (/api/v1/alerts/*).
"""
from datetime import datetime
from typing import List, Optional
import uuid

from pydantic import BaseModel, ConfigDict

from ..models.enums import (
    AlertStatus,
    DeliveryStatus,
    EventType,
    NotificationChannel,
    SeverityLevel,
)
from .incidents import IncidentResponse


class AlertDeliveryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    target_id: Optional[uuid.UUID] = None
    channel: NotificationChannel
    status: DeliveryStatus
    attempt_count: int
    last_attempt_at: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    provider_ref: Optional[str] = None
    error_detail: Optional[str] = None
    created_at: datetime


class AlertEventSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_type: EventType
    camera_id: Optional[uuid.UUID] = None
    detected_at: datetime
    confidence: Optional[float] = None


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    factory_id: uuid.UUID
    incident_id: uuid.UUID
    severity: SeverityLevel
    message: str
    status: AlertStatus
    created_at: datetime
    dispatched_at: Optional[datetime] = None
    deliveries_count: int = 0
    camera_id: Optional[uuid.UUID] = None
    event_id: Optional[uuid.UUID] = None
    is_read: bool = False
    read_at: Optional[datetime] = None
    read_by: Optional[uuid.UUID] = None
    lifecycle_state: str = "open"
    acknowledged_at: Optional[datetime] = None
    acknowledged_by: Optional[uuid.UUID] = None
    resolved_at: Optional[datetime] = None
    resolved_by: Optional[uuid.UUID] = None
    resolution_note: Optional[str] = None


class AlertDetailResponse(AlertResponse):
    incident: Optional[IncidentResponse] = None
    events: List[AlertEventSummary] = []
    deliveries: List[AlertDeliveryResponse] = []


class AlertListResponse(BaseModel):
    items: List[AlertResponse]
    total: int
    unread_count: int = 0
    limit: int
    offset: int


class AlertResolveRequest(BaseModel):
    resolution_note: Optional[str] = None


class AlertUnreadCountResponse(BaseModel):
    unread_count: int


class AlertMarkAllReadResponse(BaseModel):
    updated_count: int

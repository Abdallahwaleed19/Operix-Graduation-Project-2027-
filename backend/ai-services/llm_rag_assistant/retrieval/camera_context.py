"""
Structured factory-scoped camera, event, and incident context retriever for the RAG assistant.
Never exposes raw RTSP credentials or sends video frames to the LLM.
"""
from typing import Any, Dict, List
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.incidents import Event, Incident
from app.models.operational import Camera
from app.schemas.devices import CameraResponse


def fetch_factory_camera_safety_context(
    db: Session,
    factory_id: uuid.UUID,
    limit: int = 10,
) -> Dict[str, Any]:
    """Return structured, tenant-scoped camera/event/incident context for LLM grounding."""
    cameras = (
        db.execute(
            select(Camera)
            .where(Camera.factory_id == factory_id)
            .order_by(Camera.name.asc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    events = (
        db.execute(
            select(Event)
            .where(Event.factory_id == factory_id)
            .order_by(Event.occurred_at.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    incidents = (
        db.execute(
            select(Incident)
            .where(Incident.factory_id == factory_id)
            .order_by(Incident.created_at.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )

    camera_summaries: List[Dict[str, Any]] = [
        {
            "id": str(c.id),
            "name": c.name,
            "status": c.status.value if hasattr(c.status, "value") else str(c.status),
            "location_label": c.location_label,
            "current_ip": c.current_ip,
            "mac_address": c.mac_address,
            "onvif_supported": bool(c.onvif_supported),
            "stream_url_masked": CameraResponse._mask_embedded_credentials(c.stream_url_ref),
        }
        for c in cameras
    ]

    event_summaries: List[Dict[str, Any]] = [
        {
            "id": str(e.id),
            "event_type": e.event_type.value if hasattr(e.event_type, "value") else str(e.event_type),
            "confidence": float(e.confidence) if e.confidence is not None else None,
            "occurred_at": e.occurred_at.isoformat() if e.occurred_at else None,
        }
        for e in events
    ]

    incident_summaries: List[Dict[str, Any]] = [
        {
            "id": str(i.id),
            "title": getattr(i, "title", None),
            "status": i.status.value if hasattr(i.status, "value") else str(i.status),
            "severity": i.severity.value if hasattr(i.severity, "value") else str(i.severity),
        }
        for i in incidents
    ]

    return {
        "factory_id": str(factory_id),
        "cameras": camera_summaries,
        "recent_events": event_summaries,
        "recent_incidents": incident_summaries,
    }

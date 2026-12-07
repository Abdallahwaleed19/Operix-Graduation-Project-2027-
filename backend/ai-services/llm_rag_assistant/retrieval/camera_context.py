"""
Structured factory-scoped camera and AI safety-event context retriever for HybridRAGService.
Never exposes RTSP credentials (`stream_url_ref`) or sends video frames to the LLM.
"""
from typing import Any, Dict, List
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.incidents import Event
from app.models.operational import Camera


def fetch_factory_camera_safety_context(
    db: Session,
    factory_id: uuid.UUID,
    limit: int = 25,
    include_network_details: bool = False,
) -> Dict[str, Any]:
    """Return safe, tenant-scoped camera inventory and recent AI detection events."""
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
    cam_by_id = {c.id: c.name for c in cameras}

    events = (
        db.execute(
            select(Event)
            .where(Event.factory_id == factory_id, Event.camera_id.isnot(None))
            .order_by(Event.detected_at.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )

    camera_summaries: List[Dict[str, Any]] = []
    for c in cameras:
        item: Dict[str, Any] = {
            "id": str(c.id),
            "name": c.name,
            "status": c.status.value if hasattr(c.status, "value") else str(c.status),
            "location_label": c.location_label,
            "onvif_supported": bool(c.onvif_supported),
        }
        if include_network_details:
            item["current_ip"] = c.current_ip
            item["mac_address"] = c.mac_address
        camera_summaries.append(item)

    recent_camera_events: List[Dict[str, Any]] = []
    for ev in events:
        payload = ev.details if isinstance(ev.details, dict) else {}
        recent_camera_events.append(
            {
                "id": str(ev.id),
                "camera_id": str(ev.camera_id) if ev.camera_id else None,
                "camera_name": cam_by_id.get(ev.camera_id) if ev.camera_id else None,
                "event_type": ev.event_type.value if hasattr(ev.event_type, "value") else str(ev.event_type),
                "sub_label": payload.get("original_event_type") or payload.get("label"),
                "confidence": round(float(ev.confidence), 4) if ev.confidence is not None else None,
                "occurred_at": ev.detected_at.isoformat() if ev.detected_at else None,
            }
        )

    return {
        "factory_id": str(factory_id),
        "cameras": camera_summaries,
        "recent_camera_events": recent_camera_events,
    }

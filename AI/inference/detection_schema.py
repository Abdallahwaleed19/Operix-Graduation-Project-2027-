"""Normalized detection output schema shared by all AI providers and adapters."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

_EVENT_TYPE_TO_BACKEND = {
    "ppe_missing_helmet": "ppe_violation",
    "ppe_missing_vest": "ppe_violation",
    "ppe_missing_gloves": "ppe_violation",
    "ppe_missing_goggles": "ppe_violation",
    "ppe_violation": "ppe_violation",
    "worker_fall": "potential_fall",
    "fall": "fall",
    "potential_fall": "potential_fall",
    "fire_detected": "fire",
    "smoke_detected": "smoke",
    "restricted_zone_entry": "restricted_zone_entry",
    "restricted_zone_exit": "restricted_zone_exit",
    "machinery_proximity_hazard": "restricted_zone_intrusion",
}


@dataclass
class BoundingBox:
    x1: float
    y1: float
    x2: float
    y2: float


@dataclass
class NormalizedDetection:
    camera_id: str
    event_type: str
    label: str
    confidence: float
    severity: str = "medium"
    bbox: Optional[BoundingBox] = None
    track_id: Optional[str] = None
    model_name: str = "unknown"
    model_version: str = "0.0.0"
    model_id: Optional[str] = None
    frame_reference: Optional[Dict[str, Any]] = None
    is_mock: bool = False
    detected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_event_payload(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "label": self.label,
            "severity": self.severity,
            "model_id": self.model_id or self.model_name,
            "model_name": self.model_name,
            "model_version": self.model_version,
            "is_mock": self.is_mock,
            "track_id": self.track_id,
            **self.metadata,
        }
        if self.frame_reference is not None:
            payload["frame_reference"] = dict(self.frame_reference)
        if self.bbox is not None:
            payload["bbox"] = [self.bbox.x1, self.bbox.y1, self.bbox.x2, self.bbox.y2]
        return {
            "event_type": self.event_type,
            "confidence": round(float(self.confidence), 4),
            "occurred_at": self.detected_at.isoformat(),
            "payload": payload,
        }

    def to_cv_event_ingest(
        self,
        frame_size: Optional[List[int]] = None,
        module: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Serialize into backend CVEventIngest-compatible contract."""
        raw_event_id = self.metadata.get("event_id")
        try:
            event_id = str(uuid.UUID(str(raw_event_id))) if raw_event_id else str(uuid.uuid4())
        except ValueError:
            event_id = str(uuid.uuid4())

        numeric_track_id: Optional[int] = None
        if self.track_id is not None and not isinstance(self.track_id, bool):
            try:
                numeric_track_id = int(self.track_id)
            except (TypeError, ValueError):
                numeric_track_id = None

        resolved_frame_size = frame_size or self.metadata.get("frame_size")
        event_state = str(self.metadata.get("event_state") or "started")
        if event_state not in ("started", "ongoing", "ended"):
            event_state = "started"

        attrs = {
            k: v
            for k, v in self.metadata.items()
            if k not in ("event_id", "event_state", "frame_size")
        }
        attrs.setdefault("label", self.label)
        attrs.setdefault("severity", self.severity)
        attrs.setdefault("model_id", self.model_id or self.model_name)
        attrs.setdefault("model_name", self.model_name)
        attrs.setdefault("model_version", self.model_version)
        frame_ref = dict(self.frame_reference) if self.frame_reference is not None else {
            k: v
            for k, v in {
                "camera_id": self.camera_id,
                "frame_index": self.metadata.get("frame_index"),
                "frame_size": resolved_frame_size,
                "timestamp": self.detected_at.isoformat(),
            }.items()
            if v is not None
        }
        attrs.setdefault("frame_reference", frame_ref)

        out: Dict[str, Any] = {
            "event_id": event_id,
            "event_type": _EVENT_TYPE_TO_BACKEND.get(self.event_type, self.event_type),
            "event_state": event_state,
            "module": module or self.model_name,
            "model_id": self.model_id or self.model_name,
            "model_version": self.model_version,
            "frame_reference": frame_ref,
            "camera_id": self.camera_id,
            "timestamp": self.detected_at.isoformat(),
            "confidence": round(float(self.confidence), 4),
            "attributes": attrs,
        }
        if resolved_frame_size is not None:
            out["frame_size"] = [int(resolved_frame_size[0]), int(resolved_frame_size[1])]
        if self.bbox is not None:
            out["bbox"] = [self.bbox.x1, self.bbox.y1, self.bbox.x2, self.bbox.y2]
        if numeric_track_id is not None:
            out["track_id"] = numeric_track_id
        return out


@dataclass
class InferenceBatchResult:
    camera_id: str
    detections: List[NormalizedDetection] = field(default_factory=list)
    latency_ms: float = 0.0
    model_name: str = "unknown"
    is_mock: bool = False
    # Raw (pre-adapter) provider output per model_id: {"task", "predictions", "frame_size"}.
    # Used for real-time overlays (compliant PPE, live pose posture) that never become events.
    raw_by_model: Dict[str, Dict[str, Any]] = field(default_factory=dict)

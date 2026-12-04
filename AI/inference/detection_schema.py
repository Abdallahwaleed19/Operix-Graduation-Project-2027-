"""Normalized detection output schema shared by all AI providers and adapters."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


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
    is_mock: bool = False
    detected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_event_payload(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "label": self.label,
            "severity": self.severity,
            "model_name": self.model_name,
            "model_version": self.model_version,
            "is_mock": self.is_mock,
            "track_id": self.track_id,
            **self.metadata,
        }
        if self.bbox is not None:
            payload["bbox"] = [self.bbox.x1, self.bbox.y1, self.bbox.x2, self.bbox.y2]
        return {
            "event_type": self.event_type,
            "confidence": round(float(self.confidence), 4),
            "occurred_at": self.detected_at.isoformat(),
            "payload": payload,
        }


@dataclass
class InferenceBatchResult:
    camera_id: str
    detections: List[NormalizedDetection] = field(default_factory=list)
    latency_ms: float = 0.0
    model_name: str = "unknown"
    is_mock: bool = False

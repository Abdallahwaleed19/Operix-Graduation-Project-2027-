"""Detection / Event / FrameResult / CVModule exactly as sketched in the team README (section 6.1)."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

SCHEMA_VERSION = "1.0"
EVENT_STATES = ("started", "ongoing", "ended")
_ISO_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z$")
_EVENT_TYPE = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")


@dataclass
class Detection:              # an observation in ONE frame (not a confirmed violation)
    label: str
    bbox: list[float]         # [x1, y1, x2, y2] in ORIGINAL frame pixels
    confidence: float         # 0.0 - 1.0
    track_id: Optional[int] = None
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass
class Event:                  # a rule-confirmed thing worth telling the backend
    module: str
    event_type: str
    event_id: str
    event_state: str          # "started" | "ongoing" | "ended"
    camera_id: str
    timestamp: str            # ISO 8601 UTC, e.g. "2026-11-19T10:30:00.123Z"
    frame_index: int
    bbox: Optional[list[float]] = None
    track_id: Optional[int] = None
    confidence: Optional[float] = None
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass
class FrameResult:
    module: str
    camera_id: str
    frame_index: int
    timestamp: str
    frame_size: list[int]     # [width, height]
    detections: list[Detection] = field(default_factory=list)   # never None
    events: list[Event] = field(default_factory=list)           # never None
    schema_version: str = SCHEMA_VERSION

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self, **kw: Any) -> str:
        return json.dumps(self.to_dict(), **kw)


class CVModule:
    """Interface every Operix CV module implements (README 6.1)."""

    def __init__(self, config: dict) -> None:
        raise NotImplementedError

    def process_frame(self, frame, timestamp=None, camera_id="camera_01", context=None) -> FrameResult:
        raise NotImplementedError

    def reset(self) -> None:
        raise NotImplementedError


def _valid_bbox(b: Any) -> bool:
    return (isinstance(b, (list, tuple)) and len(b) == 4 and all(isinstance(v, (int, float)) and v == v for v in b)
            and b[2] > b[0] and b[3] > b[1])


def validate_frame_result(fr: FrameResult) -> list[str]:
    """Return the list of contract violations (empty list = the result follows the README contract)."""
    p: list[str] = []
    if fr.schema_version != SCHEMA_VERSION:
        p.append("schema_version")
    for name in ("module", "camera_id"):
        if not isinstance(getattr(fr, name), str) or not getattr(fr, name):
            p.append(name)
    if not isinstance(fr.frame_index, int) or fr.frame_index < 0:
        p.append("frame_index")
    if not isinstance(fr.timestamp, str) or not _ISO_UTC.match(fr.timestamp):
        p.append("timestamp must be ISO 8601 UTC with Z")
    if not (isinstance(fr.frame_size, list) and len(fr.frame_size) == 2 and all(isinstance(v, int) and v >= 0 for v in fr.frame_size)):
        p.append("frame_size must be [width, height]")
    if fr.detections is None or fr.events is None:
        p.append("detections/events must be lists, never None")
        return p
    for d in fr.detections:
        if not _valid_bbox(d.bbox):
            p.append("detection bbox")
        if not isinstance(d.confidence, (int, float)) or not 0.0 <= d.confidence <= 1.0:
            p.append("detection confidence outside 0..1")
        if d.track_id is not None and not isinstance(d.track_id, int):
            p.append("detection track_id must be int or None")
    for e in fr.events:
        if e.module != fr.module or e.camera_id != fr.camera_id:
            p.append("event module/camera_id differ from the frame result")
        if not _EVENT_TYPE.match(e.event_type or ""):
            p.append("event_type must be snake_case")
        if e.event_state not in EVENT_STATES:
            p.append("event_state")
        if not e.event_id:
            p.append("event_id")
        if not _ISO_UTC.match(e.timestamp or ""):
            p.append("event timestamp")
        if e.bbox is not None and not _valid_bbox(e.bbox):
            p.append("event bbox")
        if e.confidence is not None and not 0.0 <= e.confidence <= 1.0:
            p.append("event confidence outside 0..1")
        if e.track_id is not None and not isinstance(e.track_id, int):
            p.append("event track_id must be int or None")
    try:
        json.dumps(fr.to_dict())
    except (TypeError, ValueError):
        p.append("result is not JSON serialisable")
    return p

"""
AI/pipeline/event_processor.py
Filters normalized AI detections with per-(camera_id, event_type) cooldown deduplication
and converts them into Operix backend ingestion payloads.
"""
import time
from typing import Any, Dict, List, Tuple

from AI.inference.detection_schema import InferenceBatchResult, NormalizedDetection


class SafetyEventProcessor:
    """Applies cooldown deduplication before emitting events to the Operix backend."""

    def __init__(self, cooldown_seconds: float = 10.0) -> None:
        self.cooldown_seconds = cooldown_seconds
        self._last_emitted: Dict[Tuple[str, str], float] = {}

    def should_emit(self, detection: NormalizedDetection, now_monotonic: float | None = None) -> bool:
        now = time.monotonic() if now_monotonic is None else now_monotonic
        key = (detection.camera_id, detection.event_type)
        prev = self._last_emitted.get(key)
        if prev is not None and (now - prev) < self.cooldown_seconds:
            return False
        self._last_emitted[key] = now
        return True

    def filter_and_format(
        self,
        batch: InferenceBatchResult,
        now_monotonic: float | None = None,
    ) -> List[Dict[str, Any]]:
        emitted: List[Dict[str, Any]] = []
        for det in batch.detections:
            if self.should_emit(det, now_monotonic=now_monotonic):
                emitted.append(det.to_event_payload())
        return emitted

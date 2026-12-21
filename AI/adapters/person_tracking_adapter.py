"""Person detection & restricted zone tracking adapter."""
from typing import Any, Dict, List

from AI.inference.base_model import BaseSafetyAdapter
from AI.inference.detection_schema import BoundingBox, NormalizedDetection

_PERSON_LABELS = {
    "person": ("person_detected", "low"),
    "worker": ("person_detected", "low"),
    "intrusion": ("restricted_zone_entry", "high"),
    "restricted_zone_entry": ("restricted_zone_entry", "high"),
    "restricted_zone_exit": ("restricted_zone_exit", "low"),
}


class PersonTrackingAdapter(BaseSafetyAdapter):
    task_name = "person_tracking"

    def __init__(self, min_confidence: float = 0.5) -> None:
        self.min_confidence = min_confidence

    def adapt(
        self,
        raw_predictions: List[Dict[str, Any]],
        camera_id: str,
        model_name: str,
        model_version: str,
        is_mock: bool,
    ) -> List[NormalizedDetection]:
        detections: List[NormalizedDetection] = []
        for pred in raw_predictions:
            label = str(pred.get("label", "")).strip().lower()
            conf = float(pred.get("confidence", 0.0))
            meta = dict(pred.get("metadata") or {})
            is_exit = label == "restricted_zone_exit" or str(meta.get("event_state", "")).strip().lower() == "ended"
            if label not in _PERSON_LABELS:
                continue
            if not is_exit and conf < self.min_confidence:
                continue
            event_type, severity = _PERSON_LABELS[label]
            if is_exit and "event_state" not in meta:
                meta["event_state"] = "ended"
            raw_box = pred.get("bbox")
            bbox = BoundingBox(*raw_box[:4]) if isinstance(raw_box, (list, tuple)) and len(raw_box) >= 4 else None
            detections.append(
                NormalizedDetection(
                    camera_id=camera_id,
                    event_type=event_type,
                    label=label,
                    confidence=conf,
                    severity=severity,
                    bbox=bbox,
                    track_id=pred.get("track_id"),
                    model_name=model_name,
                    model_version=model_version,
                    is_mock=is_mock,
                    metadata=meta,
                )
            )
        return detections

"""General industrial safety violation adapter (proximity, forklift hazard, spill)."""
from typing import Any, Dict, List

from AI.inference.base_model import BaseSafetyAdapter
from AI.inference.detection_schema import BoundingBox, NormalizedDetection

_VIOLATION_LABELS = {
    "forklift_proximity": ("machinery_proximity_hazard", "high"),
    "spill": ("chemical_or_liquid_spill", "medium"),
    "safety_violation": ("safety_violation", "high"),
}


class SafetyViolationAdapter(BaseSafetyAdapter):
    task_name = "safety_violation"

    def __init__(self, min_confidence: float = 0.55) -> None:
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
            if label not in _VIOLATION_LABELS or conf < self.min_confidence:
                continue
            event_type, severity = _VIOLATION_LABELS[label]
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
                )
            )
        return detections

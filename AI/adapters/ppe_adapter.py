"""PPE violation detection adapter (helmet, vest, gloves, goggles)."""
from typing import Any, Dict, List

from AI.inference.base_model import BaseSafetyAdapter
from AI.inference.detection_schema import BoundingBox, NormalizedDetection

_PPE_VIOLATION_LABELS = {
    "no_helmet": ("ppe_missing_helmet", "high"),
    "hardhat_not_worn": ("ppe_missing_helmet", "high"),
    "no_vest": ("ppe_missing_vest", "medium"),
    "safety_vest_not_worn": ("ppe_missing_vest", "medium"),
    "no_gloves": ("ppe_missing_gloves", "medium"),
    "no_goggles": ("ppe_missing_goggles", "medium"),
    "ppe_violation": ("ppe_violation", "high"),
}


class PPEAdapter(BaseSafetyAdapter):
    task_name = "ppe"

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
            label = str(pred.get("label", "")).strip().lower().replace("-", "_").replace(" ", "_")
            conf = float(pred.get("confidence", 0.0))
            if label not in _PPE_VIOLATION_LABELS or conf < self.min_confidence:
                continue
            event_type, severity = _PPE_VIOLATION_LABELS[label]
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

"""Worker fall / slip / collapsed posture adapter."""
from typing import Any, Dict, List

from AI.inference.base_model import BaseSafetyAdapter
from AI.inference.detection_schema import BoundingBox, NormalizedDetection

_FALL_LABELS = {"fall", "person_fallen", "man_down"}


class FallAdapter(BaseSafetyAdapter):
    task_name = "fall"

    def __init__(self, min_confidence: float = 0.6) -> None:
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
            if label not in _FALL_LABELS or conf < self.min_confidence:
                continue
            raw_box = pred.get("bbox")
            bbox = BoundingBox(*raw_box[:4]) if isinstance(raw_box, (list, tuple)) and len(raw_box) >= 4 else None
            detections.append(
                NormalizedDetection(
                    camera_id=camera_id,
                    event_type="worker_fall",
                    label=label,
                    confidence=conf,
                    severity="critical",
                    bbox=bbox,
                    track_id=pred.get("track_id"),
                    model_name=model_name,
                    model_version=model_version,
                    is_mock=is_mock,
                )
            )
        return detections

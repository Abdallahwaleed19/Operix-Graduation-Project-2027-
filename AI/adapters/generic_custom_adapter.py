"""
AI/adapters/generic_custom_adapter.py
Data-driven universal safety adapter powered by class_map_json.
Enables running ANY custom YOLO (.pt / .onnx) model (fire, gloves, goggles,
product quality inspection, forklift proximity, smoking, etc.) with ZERO new Python code.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from AI.inference.base_model import BaseSafetyAdapter
from AI.inference.detection_schema import BoundingBox, NormalizedDetection

_VALID_SEVERITIES = {"low", "medium", "high", "critical"}
_VALID_BACKEND_EVENTS = {
    "ppe_violation",
    "fall",
    "restricted_zone_intrusion",
    "potential_fatigue",
    "fire",
    "smoke",
    "temperature_anomaly",
    "source_failure",
}


def _norm_label(raw: Any) -> str:
    return str(raw or "").strip().lower().replace("-", "_").replace(" ", "_")


class GenericCustomAdapter(BaseSafetyAdapter):
    """
    Universal adapter mapping raw model labels using `class_map_json`.

    Example `class_map`:
    {
        "no_gloves": {
            "is_violation": true,
            "severity": "high",
            "color": "red",
            "event_type": "ppe_violation",
            "display_label": "Missing Gloves"
        },
        "gloves_worn": {
            "is_violation": false,
            "color": "green",
            "display_label": "Gloves OK"
        }
    }
    """

    task_name = "generic_custom"

    def __init__(
        self,
        min_confidence: float = 0.45,
        class_map: Optional[Dict[str, Dict[str, Any]]] = None,
        default_event_type: str = "ppe_violation",
        default_severity: str = "medium",
    ) -> None:
        self.min_confidence = float(min_confidence)
        self.default_event_type = (
            default_event_type if default_event_type in _VALID_BACKEND_EVENTS else "ppe_violation"
        )
        self.default_severity = (
            default_severity if default_severity in _VALID_SEVERITIES else "medium"
        )
        self.class_map: Dict[str, Dict[str, Any]] = {}
        for k, v in (class_map or {}).items():
            if isinstance(v, dict):
                self.class_map[_norm_label(k)] = dict(v)

    def _resolve_rule(self, norm_label: str) -> Dict[str, Any]:
        if norm_label in self.class_map:
            entry = self.class_map[norm_label]
            is_violation = bool(entry.get("is_violation", True))
            severity = str(entry.get("severity", self.default_severity)).lower()
            if severity not in _VALID_SEVERITIES:
                severity = self.default_severity
            color = str(entry.get("color") or ("red" if is_violation else "green")).lower()
            event_type = str(entry.get("event_type") or self.default_event_type).lower()
            if event_type not in _VALID_BACKEND_EVENTS:
                event_type = self.default_event_type
            display_label = str(entry.get("display_label") or entry.get("label") or norm_label.replace("_", " ").title())
            min_conf = float(entry["min_confidence"]) if entry.get("min_confidence") is not None else self.min_confidence
            return {
                "is_violation": is_violation,
                "severity": severity,
                "color": color,
                "event_type": event_type,
                "display_label": display_label,
                "min_confidence": min_conf,
            }

        # Sensible heuristic when class_map is omitted or partial:
        # safe/ok/worn classes stay non-violation (green); everything else is flagged for dynamic rules.
        is_safe = any(
            norm_label.endswith(suf) or norm_label.startswith(pre)
            for suf in ("_ok", "_worn", "_safe", "_pass", "_good", "_compliant")
            for pre in ("safe_", "ok_", "good_", "pass_")
        ) or norm_label in {"helmet", "hardhat", "vest", "gloves", "goggles", "ok", "safe", "pass"}

        inferred_event = self.default_event_type
        if "fire" in norm_label or "flame" in norm_label:
            inferred_event = "fire"
        elif "smoke" in norm_label:
            inferred_event = "smoke"
        elif "fall" in norm_label:
            inferred_event = "fall"
        elif "zone" in norm_label or "intrusion" in norm_label or "forklift" in norm_label:
            inferred_event = "restricted_zone_intrusion"

        return {
            "is_violation": not is_safe,
            "severity": "high" if inferred_event in ("fire", "fall") else self.default_severity,
            "color": "green" if is_safe else "red",
            "event_type": inferred_event,
            "display_label": norm_label.replace("_", " ").title(),
            "min_confidence": self.min_confidence,
        }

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
            raw_label = pred.get("label", "")
            norm_label = _norm_label(raw_label)
            if not norm_label:
                continue
            conf = float(pred.get("confidence", 0.0))
            rule = self._resolve_rule(norm_label)
            if conf < rule["min_confidence"]:
                continue
            if not rule["is_violation"]:
                # Compliant/safe class: shown in live overlay (green) without generating violation incidents
                continue

            raw_box = pred.get("bbox")
            bbox = (
                BoundingBox(*[float(v) for v in raw_box[:4]])
                if isinstance(raw_box, (list, tuple)) and len(raw_box) >= 4
                else None
            )
            detections.append(
                NormalizedDetection(
                    camera_id=camera_id,
                    event_type=rule["event_type"],
                    label=norm_label,
                    confidence=conf,
                    severity=rule["severity"],
                    bbox=bbox,
                    track_id=pred.get("track_id"),
                    model_name=model_name,
                    model_version=model_version,
                    is_mock=is_mock,
                    metadata={
                        "class_name": norm_label,
                        "display_label": rule["display_label"],
                        "color": rule["color"],
                        "is_violation": True,
                        "custom_adapter": True,
                    },
                )
            )
        return detections

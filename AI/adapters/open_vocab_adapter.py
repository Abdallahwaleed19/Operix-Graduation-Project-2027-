"""
AI/adapters/open_vocab_adapter.py
Adapter for Open-Vocabulary (YOLO-World / YOLOE) text-prompt detections.
Extends GenericCustomAdapter so factory-configured prompts map cleanly to
red violations, green compliance overlays, and Dynamic Safety Rules (`custom_class_name`).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from AI.adapters.generic_custom_adapter import GenericCustomAdapter, _norm_label


class OpenVocabAdapter(GenericCustomAdapter):
    """Normalizes Open-Vocabulary prompt detections into Operix NormalizedDetections."""

    task_name = "open_vocab"

    def __init__(
        self,
        min_confidence: float = 0.35,
        class_map: Optional[Dict[str, Dict[str, Any]]] = None,
        open_vocab_prompts: Optional[List[str]] = None,
        default_event_type: str = "ppe_violation",
        default_severity: str = "medium",
    ) -> None:
        merged_map: Dict[str, Dict[str, Any]] = {}
        for prompt in open_vocab_prompts or []:
            key = _norm_label(prompt)
            if not key:
                continue
            is_neg = key.startswith(("no_", "without_", "missing_")) or any(
                w in key for w in ("fire", "smoke", "hazard", "spill", "defect", "crack", "scratch", "forklift")
            )
            merged_map[key] = {
                "is_violation": is_neg,
                "severity": "high" if any(w in key for w in ("fire", "smoke", "forklift")) else default_severity,
                "color": "red" if is_neg else "green",
                "event_type": (
                    "fire"
                    if "fire" in key
                    else "smoke"
                    if "smoke" in key
                    else "restricted_zone_intrusion"
                    if "forklift" in key
                    else default_event_type
                ),
                "display_label": str(prompt).strip().title(),
            }
        # Explicit class_map always takes precedence over inferred prompt defaults
        for k, v in (class_map or {}).items():
            if isinstance(v, dict):
                merged_map[_norm_label(k)] = dict(v)

        super().__init__(
            min_confidence=min_confidence,
            class_map=merged_map,
            default_event_type=default_event_type,
            default_severity=default_severity,
        )

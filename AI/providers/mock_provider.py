"""
AI/providers/mock_provider.py
Explicitly labeled TEST-ONLY Mock AI Provider.
Used for integration testing and pipeline verification while production CV models are under development.
"""
from typing import Any, Dict, List

from AI.inference.base_model import BaseModelProvider


class MockSafetyProvider(BaseModelProvider):
    """Deterministic mock provider; always marks outputs with `is_mock = True`."""

    name = "mock_safety_provider"
    version = "0.1.0-mock"
    is_mock = True

    def __init__(self) -> None:
        self._loaded = False
        self._canned_predictions: List[Dict[str, Any]] = []

    def load(self, config: Dict[str, Any]) -> None:
        self._canned_predictions = list(config.get("canned_predictions") or [])
        self._loaded = True

    def predict(self, frame: Any, camera_id: str) -> List[Dict[str, Any]]:
        if not self._loaded:
            raise RuntimeError("MockSafetyProvider is not loaded.")
        if self._canned_predictions:
            return [dict(item) for item in self._canned_predictions]
        # Default synthetic frame output for pipeline smoke tests
        return [
            {
                "label": "no_helmet",
                "confidence": 0.91,
                "bbox": [120.0, 45.0, 210.0, 180.0],
                "track_id": "trk-1",
            }
        ]

    def health_check(self) -> Dict[str, Any]:
        return {
            "provider": self.name,
            "version": self.version,
            "loaded": self._loaded,
            "is_mock": True,
        }

    def unload(self) -> None:
        self._loaded = False

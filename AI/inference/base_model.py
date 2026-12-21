"""Abstract base classes for AI model providers and domain adapters."""
from abc import ABC, abstractmethod
from typing import Any, Dict, List

from AI.inference.detection_schema import NormalizedDetection


class BaseModelProvider(ABC):
    """Low-level model runtime wrapper (e.g., MockProvider, UltralyticsProvider)."""

    name: str
    version: str
    is_mock: bool = False

    @abstractmethod
    def load(self, config: Dict[str, Any]) -> None:
        """Initialize weights / runtime resources."""

    @abstractmethod
    def predict(self, frame: Any, camera_id: str) -> List[Dict[str, Any]]:
        """Run inference on a single frame and return raw detections."""

    @abstractmethod
    def health_check(self) -> Dict[str, Any]:
        """Return provider readiness & health metrics."""

    def reset_camera(self, camera_id: str) -> None:
        """Reset any per-camera temporal state (e.g. on stream loss)."""

    def unload(self) -> None:
        """Release model resources."""


class BaseSafetyAdapter(ABC):
    """Translates raw provider outputs into Operix NormalizedDetection objects."""

    task_name: str

    @abstractmethod
    def adapt(
        self,
        raw_predictions: List[Dict[str, Any]],
        camera_id: str,
        model_name: str,
        model_version: str,
        is_mock: bool,
    ) -> List[NormalizedDetection]:
        """Filter and normalize raw predictions for this safety domain."""

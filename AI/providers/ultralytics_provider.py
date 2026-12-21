"""
AI/providers/ultralytics_provider.py
Pluggable provider interface for Ultralytics YOLO models when weights are delivered by the AI team.
"""
from pathlib import Path
from typing import Any, Dict, List, Optional

from AI.inference.base_model import BaseModelProvider


class UltralyticsProvider(BaseModelProvider):
    """Loads real YOLO weights when available; fails explicitly if weights or package are absent."""

    name = "ultralytics_yolo"
    version = "1.0.0"
    is_mock = False

    def __init__(self) -> None:
        self._model: Optional[Any] = None
        self._weights_path: str = ""
        self._device: Optional[Any] = None
        self._conf: float = 0.25
        self._iou: float = 0.5
        self._imgsz: int = 640

    def load(self, config: Dict[str, Any]) -> None:
        weights_path = str(config.get("weights_path") or "").strip()
        if not weights_path or not Path(weights_path).exists():
            raise FileNotFoundError(
                f"Model weights not found at '{weights_path}'. "
                "Production AI weights must be provided before enabling UltralyticsProvider."
            )
        try:
            from ultralytics import YOLO  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "The 'ultralytics' package is not installed. Install it to run real YOLO inference."
            ) from exc
        self._weights_path = weights_path
        self._device = config.get("device")
        self._conf = float(config.get("conf", 0.25))
        self._iou = float(config.get("iou", 0.5))
        self._imgsz = int(config.get("imgsz", 640))
        self._model = YOLO(weights_path)

    def predict(self, frame: Any, camera_id: str) -> List[Dict[str, Any]]:
        if self._model is None:
            raise RuntimeError("UltralyticsProvider is not loaded.")
        kwargs: Dict[str, Any] = {
            "conf": self._conf,
            "iou": self._iou,
            "imgsz": self._imgsz,
            "verbose": False,
        }
        if self._device is not None:
            kwargs["device"] = self._device
        results = self._model(frame, **kwargs)
        outputs: List[Dict[str, Any]] = []
        for res in results:
            names = getattr(res, "names", {}) or {}
            boxes = getattr(res, "boxes", None)
            if boxes is None:
                continue
            for box in boxes:
                cls_idx = int(box.cls[0])
                conf = float(box.conf[0])
                xyxy = [float(v) for v in box.xyxy[0].tolist()]
                outputs.append(
                    {
                        "label": str(names.get(cls_idx, cls_idx)),
                        "confidence": conf,
                        "bbox": xyxy,
                    }
                )
        return outputs

    def health_check(self) -> Dict[str, Any]:
        return {
            "provider": self.name,
            "version": self.version,
            "loaded": self._model is not None,
            "weights_path": self._weights_path,
            "device": self._device,
            "is_mock": False,
        }

    def unload(self) -> None:
        self._model = None

"""
AI/providers/open_vocab_provider.py
Zero-shot Open-Vocabulary object detection provider powered by Ultralytics YOLO-World / YOLOE.
Allows any factory to enter arbitrary text prompts (e.g., 'safety gloves', 'goggles', 'forklift',
'hairnet', 'fire extinguisher') and detect them immediately without retraining.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from AI.inference.base_model import BaseModelProvider


class OpenVocabProvider(BaseModelProvider):
    """Open-Vocabulary Vision runtime wrapping Ultralytics YOLOWorld / YOLOE with dynamic text prompts."""

    name = "ultralytics_open_vocab"
    version = "1.0.0"
    is_mock = False

    def __init__(self) -> None:
        self._model: Optional[Any] = None
        self._prompts: List[str] = []
        self._weights_path: str = ""
        self._device: Optional[Any] = None
        self._conf: float = 0.25
        self._iou: float = 0.50
        self._imgsz: int = 640
        self._engine: str = "unloaded"

    @property
    def prompts(self) -> List[str]:
        return list(self._prompts)

    def update_prompts(self, prompts: List[str]) -> List[str]:
        cleaned = [str(p).strip() for p in (prompts or []) if str(p).strip()]
        self._prompts = cleaned
        if self._model is not None and cleaned and hasattr(self._model, "set_classes"):
            self._model.set_classes(cleaned)
        return list(self._prompts)

    def load(self, config: Dict[str, Any]) -> None:
        self._device = config.get("device")
        self._conf = float(config.get("conf", 0.25))
        self._iou = float(config.get("iou", 0.50))
        self._imgsz = int(config.get("imgsz", 640))
        prompts = config.get("open_vocab_prompts") or config.get("prompts") or []
        self._prompts = [str(p).strip() for p in prompts if str(p).strip()]
        weights_path = str(config.get("weights_path") or "").strip()
        allow_mock_fallback = bool(config.get("allow_mock_fallback", False))

        if weights_path and Path(weights_path).exists():
            try:
                import ultralytics  # type: ignore

                model_cls = getattr(ultralytics, "YOLOE", None) or getattr(ultralytics, "YOLOWorld", None) or getattr(ultralytics, "YOLO")
                self._model = model_cls(weights_path)
                self._weights_path = weights_path
                self._engine = model_cls.__name__.lower()
                self.is_mock = False
                if self._prompts and hasattr(self._model, "set_classes"):
                    self._model.set_classes(self._prompts)
                return
            except ImportError as exc:
                if not allow_mock_fallback:
                    raise RuntimeError(
                        "The 'ultralytics' package is required for OpenVocabProvider (YOLOWorld / YOLOE)."
                    ) from exc

        if allow_mock_fallback:
            self._model = "mock_open_vocab"
            self._engine = "mock_open_vocab"
            self.is_mock = True
            return

        raise FileNotFoundError(
            f"Open-vocabulary weights not found at '{weights_path}'. "
            "Provide a YOLOWorld/YOLOE .pt file (e.g. yolov8s-worldv2.pt or yoloe-11s-seg.pt) "
            "or enable allow_mock_fallback for dry-run tests."
        )

    def predict(self, frame: Any, camera_id: str) -> List[Dict[str, Any]]:
        if self._model is None:
            raise RuntimeError("OpenVocabProvider is not loaded.")
        if self.is_mock:
            # Deterministic empty/stub response unless frame dict injects mock detections
            if isinstance(frame, dict) and isinstance(frame.get("mock_detections"), list):
                return [
                    d
                    for d in frame["mock_detections"]
                    if not self._prompts or str(d.get("label", "")).strip().lower() in {p.lower() for p in self._prompts}
                ]
            return []

        kwargs: Dict[str, Any] = {
            "conf": self._conf,
            "iou": self._iou,
            "imgsz": self._imgsz,
            "verbose": False,
        }
        if self._device is not None:
            kwargs["device"] = self._device
        results = self._model.predict(frame, **kwargs) if hasattr(self._model, "predict") else self._model(frame, **kwargs)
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
                label = str(names.get(cls_idx, self._prompts[cls_idx] if cls_idx < len(self._prompts) else cls_idx))
                outputs.append(
                    {
                        "label": label,
                        "confidence": conf,
                        "bbox": xyxy,
                        "open_vocab": True,
                    }
                )
        return outputs

    def health_check(self) -> Dict[str, Any]:
        return {
            "provider": self.name,
            "version": self.version,
            "engine": self._engine,
            "loaded": self._model is not None,
            "weights_path": self._weights_path,
            "prompts": list(self._prompts),
            "device": self._device,
            "is_mock": self.is_mock,
        }

    def unload(self) -> None:
        self._model = None
        self._engine = "unloaded"

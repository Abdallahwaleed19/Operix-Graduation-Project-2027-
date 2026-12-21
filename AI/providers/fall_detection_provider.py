"""
AI/providers/fall_detection_provider.py
Integrates Computer Vision/member_2_fall_detection (FallDetectionModule) into
Operix AI/inference/ with shared pose model weights and per-camera state isolation.
"""
from __future__ import annotations

from pathlib import Path
import sys
import threading
from typing import Any, Dict, List, Optional

from AI.inference.base_model import BaseModelProvider

_FALL_REPO_DIR = Path(__file__).resolve().parents[2] / "Computer Vision" / "member_2_fall_detection"


def _import_fall_module_cls() -> Any:
    repo_str = str(_FALL_REPO_DIR)
    if repo_str not in sys.path:
        sys.path.insert(0, repo_str)
    from src.fall_detection_module import FallDetectionModule  # type: ignore

    return FallDetectionModule


class FallDetectionProvider(BaseModelProvider):
    """Wraps FallDetectionModule with a single shared YOLO pose model and per-camera temporal state."""

    name = "fall_detection"
    version = "frozen_v1"
    is_mock = False

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._shared_model: Optional[Any] = None
        self._weights_path: str = ""
        self._device: Optional[Any] = None
        self._conf: float = 0.25
        self._imgsz: int = 640
        self._frozen_config_path: Optional[str] = None
        self._module_cls: Optional[Any] = None
        self._modules: Dict[str, Any] = {}

    def load(self, config: Dict[str, Any]) -> None:
        self._weights_path = str(config.get("weights_path") or "").strip()
        self._device = config.get("device")
        self._conf = float(config.get("conf", 0.25))
        self._imgsz = int(config.get("imgsz", 640))
        self._frozen_config_path = config.get("frozen_config_path")

        injected_model = config.get("model")
        if injected_model is None:
            if not self._weights_path or not Path(self._weights_path).exists():
                raise FileNotFoundError(
                    f"Fall detection pose weights not found at '{self._weights_path}'."
                )
            try:
                from ultralytics import YOLO  # type: ignore
            except ImportError as exc:
                raise RuntimeError("The 'ultralytics' package is not installed.") from exc
            self._shared_model = YOLO(self._weights_path)
        else:
            self._shared_model = injected_model

        self._module_cls = _import_fall_module_cls()

    def _get_or_create_camera_module(self, camera_id: str) -> Any:
        mod = self._modules.get(camera_id)
        if mod is not None:
            return mod
        if self._module_cls is None or self._shared_model is None:
            raise RuntimeError("FallDetectionProvider is not loaded.")
        cfg: Dict[str, Any] = {
            "camera_id": camera_id,
            "model": self._shared_model,
            "conf": self._conf,
            "imgsz": self._imgsz,
        }
        if self._device is not None:
            cfg["device"] = self._device
        if self._frozen_config_path:
            cfg["frozen_config_path"] = self._frozen_config_path
        mod = self._module_cls(cfg)
        self._modules[camera_id] = mod
        return mod

    def predict(self, frame: Any, camera_id: str) -> List[Dict[str, Any]]:
        if self._shared_model is None:
            raise RuntimeError("FallDetectionProvider is not loaded.")
        with self._lock:
            mod = self._get_or_create_camera_module(camera_id)
            frame_result = mod.process_frame(frame, camera_id=camera_id)

        outputs: List[Dict[str, Any]] = []
        for ev in frame_result.events:
            meta = dict(ev.attributes or {})
            meta["event_id"] = ev.event_id
            meta["event_state"] = ev.event_state
            meta["frame_size"] = list(frame_result.frame_size)
            meta["frame_index"] = ev.frame_index
            outputs.append(
                {
                    "label": "fall" if ev.event_state in ("started", "ongoing") else "fall_ended",
                    "confidence": float(ev.confidence),
                    "bbox": list(ev.bbox) if ev.bbox is not None else None,
                    "track_id": ev.track_id,
                    "metadata": meta,
                }
            )
        # Per-person live pose observations (NOT events). FallAdapter ignores the
        # "person_pose" label, so these never become incidents; they only feed the
        # real-time overlay so a person lying / mid-fall turns red instantly instead
        # of waiting for the temporal confirmation window.
        for det in getattr(frame_result, "detections", None) or []:
            bbox = getattr(det, "bbox", None)
            if not bbox or len(bbox) < 4:
                continue
            outputs.append(
                {
                    "label": "person_pose",
                    "confidence": float(getattr(det, "confidence", 0.0) or 0.0),
                    "bbox": [float(v) for v in bbox[:4]],
                    "track_id": getattr(det, "track_id", None),
                    "metadata": dict(getattr(det, "attributes", None) or {}),
                }
            )
        return outputs

    def reset_camera(self, camera_id: str) -> None:
        with self._lock:
            mod = self._modules.get(camera_id)
            if mod is not None:
                mod.reset()

    def active_camera_ids(self) -> List[str]:
        with self._lock:
            return list(self._modules.keys())

    def health_check(self) -> Dict[str, Any]:
        with self._lock:
            cams = list(self._modules.keys())
        return {
            "provider": self.name,
            "version": self.version,
            "loaded": self._shared_model is not None,
            "weights_path": self._weights_path,
            "device": self._device,
            "active_cameras": cams,
            "is_mock": False,
        }

    def unload(self) -> None:
        with self._lock:
            for mod in self._modules.values():
                mod.reset()
            self._modules.clear()
            self._shared_model = None

"""
AI/providers/person_tracking_provider.py
Integrates member_1_person_tracking (PersonTrackingModule) into Operix AI/inference/
with per-camera ByteTrack + zone state isolation and explicit weight checks.
"""
from __future__ import annotations

from pathlib import Path
import sys
import threading
from typing import Any, Dict, List, Optional

from AI.inference.base_model import BaseModelProvider

_PERSON_TRACKING_DIR = Path(__file__).resolve().parents[2] / "member_1_person_tracking"


def _import_person_tracking_cls() -> Any:
    repo_str = str(_PERSON_TRACKING_DIR)
    if repo_str not in sys.path:
        sys.path.insert(0, repo_str)
    from src.person_tracking import PersonTrackingModule  # type: ignore

    return PersonTrackingModule


class PersonTrackingProvider(BaseModelProvider):
    """Wraps PersonTrackingModule with shared YOLO detector weights and per-camera tracker state."""

    name = "person_tracking"
    version = "v1"
    is_mock = False

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._shared_model: Optional[Any] = None
        self._weights_path: str = ""
        self._device: Optional[Any] = None
        self._conf: float = 0.35
        self._zones: Optional[Dict[str, Any]] = None
        self._zones_path: Optional[str] = None
        self._module_cls: Optional[Any] = None
        self._modules: Dict[str, Any] = {}

    def load(self, config: Dict[str, Any]) -> None:
        self._weights_path = str(config.get("weights_path") or "").strip()
        self._device = config.get("device")
        self._conf = float(config.get("conf", 0.35))
        self._zones = config.get("zones")
        self._zones_path = config.get("zones_path")

        injected_model = config.get("model")
        if injected_model is None:
            if not self._weights_path or not Path(self._weights_path).exists():
                raise FileNotFoundError(
                    f"Person tracking YOLO weights not found at '{self._weights_path}'. "
                    "Supply yolo26n.pt via weights_path or place it in member_1_person_tracking/."
                )
            try:
                from ultralytics import YOLO  # type: ignore
            except ImportError as exc:
                raise RuntimeError("The 'ultralytics' package is not installed.") from exc
            self._shared_model = YOLO(self._weights_path)
        else:
            self._shared_model = injected_model

        self._module_cls = _import_person_tracking_cls()

    def _get_or_create_camera_module(self, camera_id: str) -> Any:
        mod = self._modules.get(camera_id)
        if mod is not None:
            return mod
        if self._module_cls is None or self._shared_model is None:
            raise RuntimeError("PersonTrackingProvider is not loaded.")
        cfg: Dict[str, Any] = {
            "camera_id": camera_id,
            "conf": self._conf,
            "model_path": self._weights_path or "yolo26n.pt",
        }
        if self._zones is not None:
            cfg["zones"] = self._zones
        if self._zones_path is not None:
            cfg["zones_path"] = self._zones_path
        mod = self._module_cls(config=cfg, model=self._shared_model)
        self._modules[camera_id] = mod
        return mod

    def predict(self, frame: Any, camera_id: str) -> List[Dict[str, Any]]:
        if self._shared_model is None:
            raise RuntimeError("PersonTrackingProvider is not loaded.")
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
            if ev.zone_id is not None:
                meta["zone_id"] = ev.zone_id
            outputs.append(
                {
                    "label": str(ev.event_type),
                    "confidence": float(ev.confidence),
                    "bbox": list(ev.bbox) if ev.bbox is not None else None,
                    "track_id": ev.track_id,
                    "metadata": meta,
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

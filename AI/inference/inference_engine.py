"""Executes registered AI models on frames and produces NormalizedDetection batches."""
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from AI.inference.detection_schema import InferenceBatchResult, NormalizedDetection
from AI.inference.model_manager import ModelManager


class InferenceEngine:
    def __init__(self, model_manager: ModelManager) -> None:
        self.model_manager = model_manager
        self._last_run: Dict[Tuple[str, str], float] = {}

    def reset_camera(self, camera_id: str) -> None:
        for key in [k for k in self._last_run if k[0] == camera_id]:
            self._last_run.pop(key, None)
        self.model_manager.reset_camera(camera_id)

    def run_frame(
        self,
        camera_id: str,
        frame: Any,
        enabled_models: Optional[Set[str]] = None,
        now_monotonic: Optional[float] = None,
    ) -> InferenceBatchResult:
        all_detections: List[NormalizedDetection] = []
        t0 = time.monotonic() if now_monotonic is None else now_monotonic
        any_mock = False
        model_names: List[str] = []
        raw_by_model: Dict[str, Dict[str, Any]] = {}

        for model_id, (cfg, provider, adapter) in self.model_manager.get_loaded().items():
            if enabled_models is not None and model_id not in enabled_models:
                continue
            if cfg.target_fps is not None and cfg.target_fps > 0:
                min_interval = 1.0 / cfg.target_fps
                last = self._last_run.get((camera_id, model_id))
                if last is not None and (t0 - last) < min_interval:
                    continue
                self._last_run[(camera_id, model_id)] = t0

            health = self.model_manager.get_health(model_id)
            m_t0 = time.monotonic()
            try:
                raw = provider.predict(frame, camera_id)
                resolved_version = cfg.version or provider.version
                adapted = adapter.adapt(
                    raw_predictions=raw,
                    camera_id=camera_id,
                    model_name=provider.name,
                    model_version=resolved_version,
                    is_mock=provider.is_mock,
                )
                frame_shape = getattr(frame, "shape", None)
                frame_size = (
                    [int(frame_shape[1]), int(frame_shape[0])]
                    if frame_shape is not None and len(frame_shape) >= 2
                    else None
                )
                for det in adapted:
                    if not det.model_id:
                        det.model_id = model_id
                    if det.frame_reference is None:
                        ref: Dict[str, Any] = {
                            "camera_id": camera_id,
                            "timestamp": det.detected_at.isoformat(),
                        }
                        if det.metadata.get("frame_index") is not None:
                            ref["frame_index"] = det.metadata.get("frame_index")
                        if det.metadata.get("frame_size") is not None:
                            ref["frame_size"] = det.metadata.get("frame_size")
                        elif frame_size is not None:
                            ref["frame_size"] = frame_size
                        det.frame_reference = ref
                raw_by_model[model_id] = {
                    "task": getattr(cfg, "task", None),
                    "predictions": list(raw or []),
                    "frame_size": frame_size,
                }
                all_detections.extend(adapted)
                if provider.is_mock:
                    any_mock = True
                model_names.append(model_id)
                if health:
                    health.mark_success((time.monotonic() - m_t0) * 1000.0)
            except Exception as exc:
                if health:
                    health.mark_error(str(exc))

        total_ms = (time.monotonic() - t0) * 1000.0
        return InferenceBatchResult(
            camera_id=camera_id,
            detections=all_detections,
            latency_ms=round(total_ms, 2),
            model_name=",".join(model_names) if model_names else "none",
            is_mock=any_mock,
            raw_by_model=raw_by_model,
        )

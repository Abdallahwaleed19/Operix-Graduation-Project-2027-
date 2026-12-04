"""Executes registered AI models on frames and produces NormalizedDetection batches."""
import time
from typing import Any, List

from AI.inference.detection_schema import InferenceBatchResult, NormalizedDetection
from AI.inference.model_manager import ModelManager


class InferenceEngine:
    def __init__(self, model_manager: ModelManager) -> None:
        self.model_manager = model_manager

    def run_frame(self, camera_id: str, frame: Any) -> InferenceBatchResult:
        all_detections: List[NormalizedDetection] = []
        t0 = time.monotonic()
        any_mock = False
        model_names: List[str] = []

        for model_id, (_, provider, adapter) in self.model_manager.get_loaded().items():
            health = self.model_manager.get_health(model_id)
            m_t0 = time.monotonic()
            try:
                raw = provider.predict(frame, camera_id)
                adapted = adapter.adapt(
                    raw_predictions=raw,
                    camera_id=camera_id,
                    model_name=provider.name,
                    model_version=provider.version,
                    is_mock=provider.is_mock,
                )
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
        )

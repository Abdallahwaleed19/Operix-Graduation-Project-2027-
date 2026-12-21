"""
AI/inference/orchestrator.py
Scalable multi-model orchestration and result aggregation for 2..9+ CV models.
Shares a single decoded camera frame across configured models, isolates per-model
errors and per-camera configurations, and merges outputs cleanly.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from AI.inference.detection_schema import InferenceBatchResult, NormalizedDetection
from AI.inference.inference_engine import InferenceEngine
from AI.inference.model_manager import ModelManager

_SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}


@dataclass
class AggregatedInferenceResult:
    """Unified multi-model inference output for a single camera frame."""

    camera_id: str
    detections: List[NormalizedDetection] = field(default_factory=list)
    events_by_model: Dict[str, int] = field(default_factory=dict)
    highest_severity: Optional[str] = None
    models_executed: List[str] = field(default_factory=list)
    latency_ms: float = 0.0
    is_mock: bool = False
    frame_reference: Dict[str, Any] = field(default_factory=dict)
    raw_by_model: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def to_cv_events(self, frame_size: Optional[List[int]] = None) -> List[Dict[str, Any]]:
        return [d.to_cv_event_ingest(frame_size=frame_size) for d in self.detections]


class ResultAggregator:
    """Deduplicates and merges NormalizedDetection outputs from multiple models on one frame."""

    @staticmethod
    def _dedup_key(det: NormalizedDetection) -> Tuple[Any, ...]:
        bbox_key = (
            (round(det.bbox.x1, 1), round(det.bbox.y1, 1), round(det.bbox.x2, 1), round(det.bbox.y2, 1))
            if det.bbox is not None
            else None
        )
        return (
            det.camera_id,
            det.model_id or det.model_name,
            det.event_type,
            det.label,
            det.track_id,
            det.metadata.get("event_state"),
            bbox_key,
        )

    @classmethod
    def aggregate(
        cls,
        batch: InferenceBatchResult,
        frame_size: Optional[List[int]] = None,
    ) -> AggregatedInferenceResult:
        seen: Set[Tuple[Any, ...]] = set()
        deduped: List[NormalizedDetection] = []
        counts_by_model: Dict[str, int] = {}
        highest_rank = 0
        highest_sev: Optional[str] = None

        for det in batch.detections:
            key = cls._dedup_key(det)
            if key in seen:
                continue
            seen.add(key)
            deduped.append(det)
            mid = det.model_id or det.model_name
            counts_by_model[mid] = counts_by_model.get(mid, 0) + 1
            rank = _SEVERITY_RANK.get(det.severity, 0)
            if rank > highest_rank:
                highest_rank = rank
                highest_sev = det.severity

        models_executed = [m for m in batch.model_name.split(",") if m and m != "none"]
        ref: Dict[str, Any] = {"camera_id": batch.camera_id}
        if frame_size is not None:
            ref["frame_size"] = list(frame_size)
        if deduped and deduped[0].frame_reference:
            ref.update(deduped[0].frame_reference)

        return AggregatedInferenceResult(
            camera_id=batch.camera_id,
            detections=deduped,
            events_by_model=counts_by_model,
            highest_severity=highest_sev,
            models_executed=models_executed,
            latency_ms=batch.latency_ms,
            is_mock=batch.is_mock,
            frame_reference=ref,
            raw_by_model=dict(getattr(batch, "raw_by_model", None) or {}),
        )


class InferenceOrchestrator:
    """Routes each camera frame to its enabled models and returns an AggregatedInferenceResult."""

    def __init__(
        self,
        model_manager: ModelManager,
        engine: Optional[InferenceEngine] = None,
    ) -> None:
        self.model_manager = model_manager
        self.engine = engine or InferenceEngine(model_manager)
        self._camera_models: Dict[str, Set[str]] = {}

    def set_camera_models(self, camera_id: str, model_ids: Optional[Set[str]]) -> None:
        cam = str(camera_id)
        if model_ids is None:
            self._camera_models.pop(cam, None)
        else:
            self._camera_models[cam] = {str(m) for m in model_ids}

    def get_camera_models(self, camera_id: str) -> Optional[Set[str]]:
        cam = str(camera_id)
        if cam in self._camera_models:
            return set(self._camera_models[cam])
        if self.model_manager.registry is not None:
            configured = self.model_manager.registry.get_enabled_model_ids(camera_id=cam)
            if configured:
                return configured
        return None

    def reset_camera(self, camera_id: str) -> None:
        self.engine.reset_camera(str(camera_id))

    def process_frame(
        self,
        camera_id: str,
        frame: Any,
        now_monotonic: Optional[float] = None,
        override_models: Optional[Set[str]] = None,
    ) -> AggregatedInferenceResult:
        enabled = override_models if override_models is not None else self.get_camera_models(camera_id)
        batch = self.engine.run_frame(
            camera_id=camera_id,
            frame=frame,
            enabled_models=enabled,
            now_monotonic=now_monotonic,
        )
        frame_shape = getattr(frame, "shape", None)
        frame_size = (
            [int(frame_shape[1]), int(frame_shape[0])]
            if frame_shape is not None and len(frame_shape) >= 2
            else None
        )
        return ResultAggregator.aggregate(batch, frame_size=frame_size)

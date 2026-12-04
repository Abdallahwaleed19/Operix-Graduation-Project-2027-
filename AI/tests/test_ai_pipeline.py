"""Tests for AI video ingestion, modular inference framework, adapters, and event deduplication."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from AI.inference.inference_engine import InferenceEngine
from AI.inference.inference_scheduler import InferenceScheduler
from AI.inference.model_config import ModelConfig
from AI.inference.model_manager import ModelManager
from AI.pipeline.event_processor import SafetyEventProcessor
from AI.providers.ultralytics_provider import UltralyticsProvider
from AI.video.rtsp_ingestion import MultiCameraIngestionManager, RTSPCameraWorker


def test_bounded_queue_drop_oldest_backpressure():
    worker = RTSPCameraWorker("cam-1", "rtsp://example/stream", max_queue_size=2)
    worker.push_frame("f1")
    worker.push_frame("f2")
    worker.push_frame("f3")
    assert worker.frame_queue.qsize() == 2
    assert worker.frame_queue.get_nowait().frame == "f2"
    assert worker.frame_queue.get_nowait().frame == "f3"


def test_mock_inference_all_safety_adapters_and_cooldown():
    mgr = ModelManager()
    mgr.register_and_load(
        ModelConfig(
            model_id="ppe_mock",
            task="ppe",
            provider="mock",
            extra={"canned_predictions": [{"label": "no_helmet", "confidence": 0.9, "bbox": [1, 2, 3, 4]}]},
        )
    )
    mgr.register_and_load(
        ModelConfig(
            model_id="fall_mock",
            task="fall",
            provider="mock",
            extra={"canned_predictions": [{"label": "fall", "confidence": 0.88}]},
        )
    )
    mgr.register_and_load(
        ModelConfig(
            model_id="fire_mock",
            task="fire",
            provider="mock",
            extra={"canned_predictions": [{"label": "fire", "confidence": 0.95}]},
        )
    )
    mgr.register_and_load(
        ModelConfig(
            model_id="person_mock",
            task="person_tracking",
            provider="mock",
            extra={"canned_predictions": [{"label": "restricted_zone_entry", "confidence": 0.81}]},
        )
    )
    mgr.register_and_load(
        ModelConfig(
            model_id="violation_mock",
            task="safety_violation",
            provider="mock",
            extra={"canned_predictions": [{"label": "forklift_proximity", "confidence": 0.77}]},
        )
    )

    ingestion = MultiCameraIngestionManager()
    worker = ingestion.add_camera("cam-1", "rtsp://local/1", auto_start=False)
    worker.push_frame(frame="synthetic_frame", width=640, height=480)
    worker.push_frame(frame="synthetic_frame_2", width=640, height=480)

    batches = []
    engine = InferenceEngine(mgr)
    scheduler = InferenceScheduler(ingestion, engine, on_result=batches.append)
    scheduler.step_camera("cam-1")

    assert len(batches) == 2
    assert batches[0].is_mock is True
    event_types = {d.event_type for d in batches[0].detections}
    assert event_types == {
        "ppe_missing_helmet",
        "worker_fall",
        "fire_detected",
        "restricted_zone_entry",
        "machinery_proximity_hazard",
    }

    processor = SafetyEventProcessor(cooldown_seconds=15.0)
    first_emitted = processor.filter_and_format(batches[0], now_monotonic=100.0)
    second_emitted = processor.filter_and_format(batches[1], now_monotonic=105.0)
    third_emitted = processor.filter_and_format(batches[1], now_monotonic=120.0)

    assert len(first_emitted) == 5
    assert len(second_emitted) == 0  # suppressed by cooldown
    assert len(third_emitted) == 5   # emitted after cooldown expires
    mgr.unload_all()
    ingestion.stop_all()


def test_ultralytics_provider_fails_cleanly_without_weights():
    provider = UltralyticsProvider()
    with pytest.raises(FileNotFoundError):
        provider.load({"weights_path": "nonexistent_weights.pt"})

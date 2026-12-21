"""Integration tests for multi-model AI pipeline (PPE + Fall Detection)."""
from pathlib import Path
import sys
import uuid

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from AI.adapters.ppe_adapter import PPEAdapter
from AI.inference.detection_schema import BoundingBox, NormalizedDetection
from AI.inference.inference_engine import InferenceEngine
from AI.inference.model_config import ModelConfig
from AI.inference.model_manager import ModelManager
from AI.providers.fall_detection_provider import FallDetectionProvider


def test_ppe_adapter_supports_repacked_labels_and_cv_contract():
    adapter = PPEAdapter(min_confidence=0.40)
    dets = adapter.adapt(
        raw_predictions=[
            {"label": "Hardhat_Worn", "confidence": 0.90, "bbox": [10, 10, 50, 50]},
            {"label": "Hardhat_Not_Worn", "confidence": 0.78, "bbox": [14, 85, 206, 181]},
            {"label": "Safety_Vest_Not_Worn", "confidence": 0.42, "bbox": [54, 75, 253, 317]},
        ],
        camera_id="cam-ppe-1",
        model_name="ultralytics_yolo",
        model_version="1.0.0",
        is_mock=False,
    )
    assert [d.event_type for d in dets] == ["ppe_missing_helmet", "ppe_missing_vest"]
    ingest = dets[0].to_cv_event_ingest(frame_size=[640, 480], module="ppe_detection")
    assert uuid.UUID(ingest["event_id"])
    assert ingest["event_type"] == "ppe_violation"
    assert ingest["frame_size"] == [640, 480]
    assert ingest["bbox"] == [14, 85, 206, 181]


def test_engine_per_camera_model_filter_and_fps_throttling():
    mgr = ModelManager()
    mgr.register_and_load(
        ModelConfig(
            model_id="ppe_fast",
            task="ppe",
            provider="mock",
            target_fps=2.0,
            extra={"canned_predictions": [{"label": "Hardhat_Not_Worn", "confidence": 0.9, "bbox": [1, 2, 3, 4]}]},
        )
    )
    mgr.register_and_load(
        ModelConfig(
            model_id="fall_every_frame",
            task="fall",
            provider="mock",
            extra={"canned_predictions": [{"label": "fall", "confidence": 0.88}]},
        )
    )
    engine = InferenceEngine(mgr)

    b1 = engine.run_frame("cam-a", "f1", now_monotonic=100.0)
    b2 = engine.run_frame("cam-a", "f2", now_monotonic=100.1)  # ppe_fast throttled (<0.5s)
    b3 = engine.run_frame("cam-b", "f3", enabled_models={"ppe_fast"}, now_monotonic=100.1)

    assert {d.event_type for d in b1.detections} == {"ppe_missing_helmet", "worker_fall"}
    assert {d.event_type for d in b2.detections} == {"worker_fall"}
    assert {d.event_type for d in b3.detections} == {"ppe_missing_helmet"}
    mgr.unload_all()


def test_fall_provider_per_camera_isolation_and_reset():
    np = pytest.importorskip("numpy")
    pytest.importorskip("pandas")

    class _FakeEmptyModel:
        def __call__(self, *args, **kwargs):
            return []

        def predict(self, *args, **kwargs):
            return []

    mgr = ModelManager()
    mgr.register_and_load(
        ModelConfig(
            model_id="fall_isolated",
            task="fall",
            provider="fall_detection",
            extra={"model": _FakeEmptyModel()},
        )
    )
    engine = InferenceEngine(mgr)
    frame = np.zeros((120, 160, 3), dtype=np.uint8)
    engine.run_frame("cam-1", frame)
    engine.run_frame("cam-2", frame)

    provider = mgr.get_loaded()["fall_isolated"][1]
    assert isinstance(provider, FallDetectionProvider)
    assert set(provider.active_camera_ids()) == {"cam-1", "cam-2"}
    assert provider._modules["cam-1"] is not provider._modules["cam-2"]
    assert provider._modules["cam-1"]._counter == 1
    assert provider._modules["cam-2"]._counter == 1

    # Resetting cam-1 must not reset cam-2
    engine.reset_camera("cam-1")
    assert provider._modules["cam-1"]._counter == 0
    assert provider._modules["cam-2"]._counter == 1

    mgr.unload_all()
    assert provider.health_check()["loaded"] is False


def test_fall_adapter_preserves_fall_ended_and_duration():
    from AI.adapters.fall_adapter import FallAdapter

    adapter = FallAdapter(min_confidence=0.6)
    raw = [
        {
            "label": "fall_ended",
            "confidence": 0.25,
            "bbox": [10.0, 20.0, 110.0, 220.0],
            "track_id": 9,
            "metadata": {
                "event_id": "11111111222233334444555566667777",
                "event_state": "ended",
                "fall_duration_s": 4.75,
            },
        }
    ]
    dets = adapter.adapt(raw, camera_id="cam-1", model_name="fall_detection", model_version="1.0", is_mock=False)
    assert len(dets) == 1
    ev = dets[0].to_cv_event_ingest(frame_size=[640, 360])
    assert ev["event_type"] == "potential_fall"
    assert ev["event_state"] == "ended"
    assert ev["event_id"] == "11111111-2222-3333-4444-555566667777"
    assert ev["attributes"]["fall_duration_s"] == 4.75

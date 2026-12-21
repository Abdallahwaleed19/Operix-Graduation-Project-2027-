"""Stage 4 Multi-Model CV Orchestrator, Registry, PersonTrackingProvider, and Contract Tests."""
from pathlib import Path
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "backend"))

from AI.inference.detection_schema import BoundingBox, NormalizedDetection
from AI.inference.inference_engine import InferenceEngine
from AI.inference.model_config import ModelConfig
from AI.inference.model_manager import ModelManager
from AI.inference.model_registry import ModelRegistry
from AI.inference.orchestrator import InferenceOrchestrator, ResultAggregator
from AI.providers.person_tracking_provider import PersonTrackingProvider
from app.schemas.events import CVEventIngest


def test_config_driven_registry_orchestrator_and_six_model_scalability():
    registry = ModelRegistry()
    configs = registry.load_from_dicts([
        {
            "model_id": "ppe_v1",
            "task": "ppe",
            "provider": "mock",
            "version": "1.2.0",
            "cameras": ["cam-1", "cam-2"],
            "extra": {"canned_predictions": [{"label": "Hardhat_Not_Worn", "confidence": 0.91, "bbox": [10, 20, 90, 140]}]},
        },
        {
            "model_id": "fall_v1",
            "task": "fall",
            "provider": "mock",
            "version": "1.0.0",
            "cameras": ["cam-1"],
            "extra": {"canned_predictions": [{"label": "fall", "confidence": 0.88, "bbox": [40, 60, 200, 300]}]},
        },
        {
            "model_id": "zone_v1",
            "task": "person_tracking",
            "provider": "mock",
            "version": "1.0.0",
            "cameras": ["cam-2"],
            "extra": {"canned_predictions": [{"label": "restricted_zone_entry", "confidence": 0.85, "track_id": "7"}]},
        },
        {"model_id": "fire_v1", "task": "fire", "provider": "mock", "cameras": ["cam-1"]},
        {"model_id": "hazard_v1", "task": "safety_violation", "provider": "mock", "cameras": ["cam-1"]},
        {"model_id": "ppe_v2_shadow", "task": "ppe", "provider": "mock", "enabled": False},
    ])
    assert len(configs) == 6

    mgr = ModelManager(registry=registry)
    loaded_count = mgr.load_from_registry()
    assert loaded_count == 5  # 1 disabled model skipped cleanly

    orch = InferenceOrchestrator(mgr)
    np = pytest.importorskip("numpy")
    frame = np.zeros((360, 640, 3), dtype=np.uint8)

    res1 = orch.process_frame("cam-1", frame)
    assert set(res1.models_executed) >= {"ppe_v1", "fall_v1"}
    assert "zone_v1" not in res1.models_executed
    assert res1.highest_severity == "critical"
    assert res1.frame_reference["frame_size"] == [640, 360]

    # Validate unified contract fits backend CVEventIngest cleanly
    ev_dicts = res1.to_cv_events(frame_size=[640, 360])
    for ev in ev_dicts:
        assert ev["model_id"] in ("ppe_v1", "fall_v1")
        assert ev["frame_reference"]["frame_size"] == [640, 360]
        parsed = CVEventIngest(**ev)
        assert parsed.model_id == ev["model_id"]

    res2 = orch.process_frame("cam-2", frame)
    assert "zone_v1" in res2.models_executed
    assert "fall_v1" not in res2.models_executed

    # Unload individual model + verify health_check
    assert mgr.unload("fire_v1") is True
    health = mgr.health_check()
    assert health["loaded_count"] == 4
    assert health["models"]["fire_v1"]["loaded"] is False
    mgr.unload_all()


def test_missing_weights_gracefully_skipped_when_optional():
    mgr = ModelManager()
    ok = mgr.register_and_load(
        ModelConfig(
            model_id="person_track_opt",
            task="person_tracking",
            provider="person_tracking",
            weights_path="nonexistent/yolo26n.pt",
            allow_missing_weights=True,
        )
    )
    assert ok is False
    health = mgr.health_check()
    assert health["loaded_count"] == 0
    assert health["models"]["person_track_opt"]["loaded"] is False
    assert "not found" in (health["models"]["person_track_opt"]["last_error"] or "").lower()


def test_person_tracking_provider_zones_entry_exit_and_reset():
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")

    class _FakeBox:
        def __init__(self, x1, y1, x2, y2, track_id, conf=0.9):
            self.xyxy = np.array([[x1, y1, x2, y2]], dtype=np.float32)
            self.id = np.array([track_id], dtype=np.float32)
            self.conf = np.array([conf], dtype=np.float32)
            self.cls = np.array([0], dtype=np.float32)

    class _FakeRes:
        def __init__(self, boxes):
            self.boxes = boxes

    class _FakeModel:
        def __init__(self):
            self.step = 0

        def track(self, frame, **kwargs):
            # Track 5 inside zone [0.2..0.8, 0.2..0.8] for 3 frames then exits for 3 frames
            self.step += 1
            if self.step <= 3:
                return [_FakeRes([_FakeBox(300, 200, 340, 260, 5)])]
            return [_FakeRes([_FakeBox(10, 10, 30, 40, 5)])]

    mgr = ModelManager()
    mgr.register_and_load(
        ModelConfig(
            model_id="pt_v1",
            task="person_tracking",
            provider="person_tracking",
            confidence_threshold=0.5,
            extra={
                "model": _FakeModel(),
                "zones": {
                    "zones": [
                        {
                            "zone_id": "zone_press_01",
                            "name": "Hydraulic Press",
                            "polygon": [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]],
                        }
                    ]
                },
            },
        )
    )
    orch = InferenceOrchestrator(mgr)
    frame = np.zeros((360, 640, 3), dtype=np.uint8)

    # First 3 frames trigger zone entry (enter_frames default = 3)
    all_events = []
    for _ in range(6):
        res = orch.process_frame("cam-pt-1", frame)
        all_events.extend(res.detections)

    assert any(d.event_type == "restricted_zone_entry" for d in all_events)
    assert any(d.event_type == "restricted_zone_exit" for d in all_events)
    entry_ev = next(d for d in all_events if d.event_type == "restricted_zone_entry")
    ingest = entry_ev.to_cv_event_ingest(frame_size=[640, 360], module="person_tracking")
    assert CVEventIngest(**ingest).event_type == "restricted_zone_entry"

    orch.reset_camera("cam-pt-1")
    provider = mgr.get_loaded()["pt_v1"][1]
    assert isinstance(provider, PersonTrackingProvider)
    assert provider._modules["cam-pt-1"].frame_index == 0
    mgr.unload_all()


def test_result_aggregator_deduplicates_identical_detections():
    from AI.inference.detection_schema import InferenceBatchResult

    d1 = NormalizedDetection(
        camera_id="cam-1",
        event_type="ppe_missing_helmet",
        label="hardhat_not_worn",
        confidence=0.91,
        severity="high",
        bbox=BoundingBox(10.0, 20.0, 50.0, 60.0),
        model_id="ppe_v1",
        model_name="ultralytics_yolo",
        model_version="1.0.0",
    )
    d2 = NormalizedDetection(
        camera_id="cam-1",
        event_type="ppe_missing_helmet",
        label="hardhat_not_worn",
        confidence=0.91,
        severity="high",
        bbox=BoundingBox(10.0, 20.0, 50.0, 60.0),
        model_id="ppe_v1",
        model_name="ultralytics_yolo",
        model_version="1.0.0",
    )
    batch = InferenceBatchResult(camera_id="cam-1", detections=[d1, d2], model_name="ppe_v1")
    agg = ResultAggregator.aggregate(batch, frame_size=[640, 360])
    assert len(agg.detections) == 1
    assert agg.events_by_model == {"ppe_v1": 1}

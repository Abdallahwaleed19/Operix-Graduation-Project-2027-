"""Unit tests for GenericCustomAdapter, OpenVocabProvider/Adapter, and ModelManager hot-swap & validation."""
from pathlib import Path
import pytest

from AI.adapters.generic_custom_adapter import GenericCustomAdapter
from AI.adapters.open_vocab_adapter import OpenVocabAdapter
from AI.inference.base_model import BaseModelProvider
from AI.inference.model_config import ModelConfig
from AI.inference.model_manager import ModelManager, compute_file_sha256, validate_weights_file
from AI.inference.model_registry import ModelRegistry
from AI.providers.open_vocab_provider import OpenVocabProvider


def test_generic_custom_adapter_maps_red_violations_and_skips_green_safe():
    class_map = {
        "no_gloves": {
            "is_violation": True,
            "severity": "high",
            "color": "red",
            "event_type": "ppe_violation",
            "display_label": "Missing Safety Gloves",
        },
        "gloves_worn": {
            "is_violation": False,
            "color": "green",
            "display_label": "Gloves OK",
        },
        "scratch_defect": {
            "is_violation": True,
            "severity": "medium",
            "color": "red",
            "event_type": "ppe_violation",
            "display_label": "Product Scratch",
        },
    }
    adapter = GenericCustomAdapter(min_confidence=0.4, class_map=class_map)
    raw = [
        {"label": "no_gloves", "confidence": 0.87, "bbox": [10, 20, 110, 220]},
        {"label": "gloves_worn", "confidence": 0.93, "bbox": [12, 22, 90, 140]},
        {"label": "scratch_defect", "confidence": 0.30, "bbox": [5, 5, 50, 50]},  # below threshold
        {"label": "scratch_defect", "confidence": 0.72, "bbox": [5, 5, 50, 50]},
    ]
    out = adapter.adapt(raw, camera_id="cam-1", model_name="custom", model_version="1.0.0", is_mock=False)
    assert len(out) == 2
    assert out[0].label == "no_gloves"
    assert out[0].severity == "high"
    assert out[0].metadata["class_name"] == "no_gloves"
    assert out[0].metadata["color"] == "red"
    assert out[1].label == "scratch_defect"
    assert out[1].metadata["display_label"] == "Product Scratch"


def test_open_vocab_provider_and_adapter_dynamic_prompts():
    provider = OpenVocabProvider()
    provider.load({"open_vocab_prompts": ["no goggles", "forklift"], "allow_mock_fallback": True})
    assert provider.health_check()["loaded"] is True
    assert provider.prompts == ["no goggles", "forklift"]

    provider.update_prompts(["no gloves", "forklift", "helmet"])
    frame = {
        "mock_detections": [
            {"label": "no gloves", "confidence": 0.81, "bbox": [0, 0, 100, 100]},
            {"label": "forklift", "confidence": 0.76, "bbox": [50, 50, 300, 300]},
            {"label": "unlisted item", "confidence": 0.95, "bbox": [1, 1, 20, 20]},
        ]
    }
    raw = provider.predict(frame, camera_id="cam-2")
    assert len(raw) == 2

    adapter = OpenVocabAdapter(min_confidence=0.4, open_vocab_prompts=["no gloves", "forklift", "helmet"])
    dets = adapter.adapt(raw, camera_id="cam-2", model_name=provider.name, model_version="1.0.0", is_mock=True)
    assert len(dets) == 2
    assert {d.label for d in dets} == {"no_gloves", "forklift"}
    forklift_det = [d for d in dets if d.label == "forklift"][0]
    assert forklift_det.event_type == "restricted_zone_intrusion"


def test_validate_weights_rejects_engine_and_checks_sha256(tmp_path: Path):
    engine_file = tmp_path / "bad_model.engine"
    engine_file.write_bytes(b"tensorrt-binary")
    with pytest.raises(ValueError, match="\\.engine"):
        validate_weights_file(engine_file)

    pt_file = tmp_path / "good_model.pt"
    pt_file.write_bytes(b"fake-yolo-pt-bytes-12345")
    digest = compute_file_sha256(pt_file)

    res = validate_weights_file(pt_file, expected_sha256=digest)
    assert res["format"] == "pt"
    assert res["sha256"] == digest

    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        validate_weights_file(pt_file, expected_sha256="0" * 64)


class _FailingProvider(BaseModelProvider):
    name = "failing_provider"
    version = "9.9.9"
    is_mock = True

    def load(self, config):
        raise RuntimeError("corrupt weights graph")

    def predict(self, frame, camera_id):
        return []

    def health_check(self):
        return {"loaded": False}


def test_model_manager_hot_swap_and_auto_rollback():
    reg = ModelRegistry()
    reg.register_provider("failing", _FailingProvider)
    mm = ModelManager(registry=reg)

    v1 = ModelConfig(
        model_id="custom_safety",
        task="open_vocab",
        provider="open_vocab",
        version="1.0.0",
        extra={"open_vocab_prompts": ["no gloves"], "allow_mock_fallback": True},
    )
    ok = mm.hot_swap(v1, validate_weights=False)
    assert ok["swapped"] is True
    assert ok["active_version"] == "1.0.0"

    # Attempt broken v2 hot-swap -> must auto-rollback and preserve v1 active!
    v2_bad = ModelConfig(
        model_id="custom_safety",
        task="open_vocab",
        provider="failing",
        version="2.0.0-broken",
    )
    res = mm.hot_swap(v2_bad, validate_weights=False)
    assert res["swapped"] is False
    assert res["rolled_back"] is True
    assert res["active_version"] == "1.0.0"
    assert mm.get_loaded()["custom_safety"][0].version == "1.0.0"
    assert "custom_safety" in mm.get_rollback_history()

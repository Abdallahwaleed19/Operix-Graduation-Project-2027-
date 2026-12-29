"""Unit tests for EdgeAgent OTA ModelSyncManager (SHA-256 verification, hot-swap, rollback, per-camera assignments)."""
from pathlib import Path

from AI.inference.model_manager import ModelManager, compute_file_sha256
from AI.inference.orchestrator import InferenceOrchestrator
from EdgeAgent.cv.model_sync import EdgeModelSyncManager


class _FakeBackendClient:
    def __init__(self, manifest, payload_bytes=b"mock-onnx-weights"):
        self.manifest = manifest
        self.payload_bytes = payload_bytes
        self.downloads = []

    def get_synced_models(self):
        return self.manifest

    def download_file(self, url_or_path, dest_path):
        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(self.payload_bytes)
        self.downloads.append((url_or_path, str(dest)))
        return dest


def test_edge_ota_sync_applies_open_vocab_and_camera_assignments(tmp_path: Path):
    mm = ModelManager()
    orch = InferenceOrchestrator(mm)
    manifest = {
        "models": [
            {
                "model_key": "ov_gloves",
                "version": "1.0.0",
                "task_type": "open_vocab",
                "provider_type": "open_vocab",
                "model_format": "open_vocab",
                "weights_url": "",
                "confidence_threshold": 0.40,
                "iou_threshold": 0.50,
                "imgsz": 640,
                "target_fps": 3.0,
                "open_vocab_prompts": ["no gloves", "forklift"],
                "class_map_json": {
                    "no_gloves": {"is_violation": True, "severity": "high", "color": "red", "event_type": "ppe_violation"}
                },
                "is_active": True,
            }
        ],
        "camera_assignments": {
            "cam-A": ["ov_gloves"],
            "cam-B": [],
        },
    }
    client = _FakeBackendClient(manifest)
    sync = EdgeModelSyncManager(client, mm, orch, ota_dir=tmp_path)
    out = sync.sync_if_due(force=True)
    assert out is not None
    assert "ov_gloves" in out["swapped"]
    assert orch.get_camera_models("cam-A") == {"ov_gloves"}
    assert orch.get_camera_models("cam-B") == set()

    # Second sync with unchanged fingerprint should skip hot-swap
    out2 = sync.sync_if_due(force=True)
    assert "ov_gloves" in out2["skipped"]


def test_edge_ota_sync_rejects_bad_sha256_and_rolls_back(tmp_path: Path):
    mm = ModelManager()
    orch = InferenceOrchestrator(mm)
    weights = tmp_path / "custom_fire.onnx"
    weights.write_bytes(b"real-bytes")
    real_sha = compute_file_sha256(weights)
    assert len(real_sha) == 64

    manifest = {
        "models": [
            {
                "model_key": "fire_custom",
                "version": "1.0.0",
                "task_type": "generic_custom",
                "provider_type": "ultralytics",
                "model_format": "onnx",
                "weights_url": str(weights),
                "sha256": "f" * 64,  # intentionally wrong SHA-256!
                "is_active": True,
            }
        ],
        "camera_assignments": {},
    }
    client = _FakeBackendClient(manifest)
    sync = EdgeModelSyncManager(client, mm, orch, ota_dir=tmp_path)
    out = sync.sync_if_due(force=True)
    assert "fire_custom" in out["rolled_back"]
    assert "fire_custom" not in mm.get_loaded()

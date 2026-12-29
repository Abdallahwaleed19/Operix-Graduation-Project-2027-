"""
EdgeAgent/cv/model_sync.py
Over-The-Air (OTA) AI model synchronization for EdgeAgent:
  1. Polls GET /api/v1/edge/models/sync on the central Operix Backend.
  2. Downloads new/updated `.pt` or `.onnx` weights into `EdgeAgent/models/ota/`.
  3. Verifies SHA-256 checksum & hardware profile before loading.
  4. Calls `ModelManager.hot_swap(...)` with automatic rollback on failure (zero stream drop!).
  5. Updates `InferenceOrchestrator.set_camera_models(camera_id, model_ids)` dynamically!
"""
from __future__ import annotations

from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Set

from AI.inference.model_config import ModelConfig
from AI.inference.model_manager import ModelManager, compute_file_sha256
from AI.inference.orchestrator import InferenceOrchestrator
from EdgeAgent.app.logging.logger import get_logger

logger = get_logger("optiwork.edge_agent.ota")

_DEFAULT_OTA_DIR = Path(__file__).resolve().parents[1] / "models" / "ota"


class EdgeModelSyncManager:
    """Synchronizes registered custom AI models & per-camera assignments from the backend."""

    def __init__(
        self,
        backend_client: Any,
        model_manager: ModelManager,
        orchestrator: InferenceOrchestrator,
        *,
        ota_dir: Optional[Path] = None,
        device: Optional[str] = None,
        sync_interval_s: float = 30.0,
        builtin_model_ids: Optional[Set[str]] = None,
    ) -> None:
        self.client = backend_client
        self.model_manager = model_manager
        self.orchestrator = orchestrator
        self.ota_dir = Path(ota_dir) if ota_dir else _DEFAULT_OTA_DIR
        self.device = device
        self.sync_interval_s = max(5.0, float(sync_interval_s))
        self.builtin_model_ids: Set[str] = set(builtin_model_ids or set())
        self._last_sync_at: float = 0.0
        self._applied_versions: Dict[str, str] = {}

    def sync_if_due(self, force: bool = False) -> Optional[Dict[str, Any]]:
        now = time.monotonic()
        if not force and (now - self._last_sync_at) < self.sync_interval_s:
            return None
        self._last_sync_at = now
        manifest = self.client.get_synced_models()
        if not manifest:
            return None
        return self.apply_manifest(manifest)

    def _resolve_weights_path(self, item: Dict[str, Any]) -> str:
        model_key = str(item["model_key"])
        version = str(item.get("version") or "1.0.0")
        fmt = str(item.get("model_format") or "pt").lower().lstrip(".")
        weights_url = str(item.get("weights_url") or "").strip()
        expected_sha = str(item.get("sha256") or "").strip().lower() or None

        if not weights_url:
            return ""

        # Support direct local file paths for local testing or pre-staged models
        local_candidate = Path(weights_url)
        if local_candidate.exists() and local_candidate.is_file():
            return str(local_candidate)

        safe_ver = version.replace("/", "_").replace("\\", "_")
        dest = self.ota_dir / f"{model_key}_{safe_ver}.{fmt}"
        if dest.exists() and expected_sha:
            if compute_file_sha256(dest).lower() == expected_sha:
                return str(dest)

        logger.info("Downloading OTA AI weights for %s (v%s) from %s", model_key, version, weights_url)
        downloaded = self.client.download_file(weights_url, dest)
        return str(downloaded)

    def apply_manifest(self, manifest: Dict[str, Any], smoke_test_frame: Any = None) -> Dict[str, Any]:
        models: List[Dict[str, Any]] = list(manifest.get("models") or [])
        assignments: Dict[str, List[str]] = dict(manifest.get("camera_assignments") or {})

        swapped: List[str] = []
        rolled_back: List[str] = []
        skipped: List[str] = []
        active_remote_keys: Set[str] = set()

        for item in models:
            model_key = str(item.get("model_key") or "").strip()
            if not model_key or not item.get("is_active", True):
                continue
            active_remote_keys.add(model_key)
            version = str(item.get("version") or "1.0.0")
            sha256 = str(item.get("sha256") or "").strip() or None
            fingerprint = f"{version}:{sha256 or ''}:{item.get('open_vocab_prompts') or ''}:{item.get('confidence_threshold')}"

            if self._applied_versions.get(model_key) == fingerprint and model_key in self.model_manager.get_loaded():
                skipped.append(model_key)
                continue

            try:
                weights_path = self._resolve_weights_path(item)
            except Exception as exc:
                logger.error("Failed to download OTA weights for '%s': %s", model_key, exc)
                rolled_back.append(model_key)
                continue

            task_type = str(item.get("task_type") or "generic_custom").lower()
            provider_type = str(item.get("provider_type") or ("open_vocab" if task_type == "open_vocab" else "ultralytics")).lower()
            extra: Dict[str, Any] = {
                "conf": float(item.get("confidence_threshold") or 0.45),
                "iou": float(item.get("iou_threshold") or 0.50),
                "imgsz": int(item.get("imgsz") or 640),
            }
            if item.get("class_map_json"):
                extra["class_map"] = dict(item["class_map_json"])
            if item.get("open_vocab_prompts"):
                extra["open_vocab_prompts"] = list(item["open_vocab_prompts"])
            if provider_type == "open_vocab" and not weights_path:
                extra["allow_mock_fallback"] = True

            cfg = ModelConfig(
                model_id=model_key,
                task=task_type,
                provider=provider_type,
                version=version,
                weights_path=weights_path,
                confidence_threshold=float(item.get("confidence_threshold") or 0.45),
                enabled=True,
                device=self.device,
                target_fps=float(item.get("target_fps") or 3.0),
                extra=extra,
                metadata={"hardware_profile": str(item.get("hardware_profile") or "quadro_p620_4gb")},
            )
            outcome = self.model_manager.hot_swap(
                cfg,
                expected_sha256=sha256,
                validate_weights=bool(weights_path),
                smoke_test_frame=smoke_test_frame,
            )
            if outcome["swapped"]:
                self._applied_versions[model_key] = fingerprint
                swapped.append(model_key)
            else:
                rolled_back.append(model_key)

        # Apply per-camera model toggles cleanly without dropping streams
        for cam_id, assigned_keys in assignments.items():
            # Preserve builtin models only if explicitly included, or run exact assigned set when provided
            model_set = {str(k) for k in assigned_keys if str(k)}
            self.orchestrator.set_camera_models(str(cam_id), model_set)

        return {
            "swapped": swapped,
            "rolled_back": rolled_back,
            "skipped": skipped,
            "cameras_updated": len(assignments),
            "active_remote_models": sorted(active_remote_keys),
        }

"""Registry mapping provider names and safety tasks to concrete classes, with config-driven loading."""
from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Type

from AI.adapters.fall_adapter import FallAdapter
from AI.adapters.fire_adapter import FireAdapter
from AI.adapters.generic_custom_adapter import GenericCustomAdapter
from AI.adapters.open_vocab_adapter import OpenVocabAdapter
from AI.adapters.person_tracking_adapter import PersonTrackingAdapter
from AI.adapters.ppe_adapter import PPEAdapter
from AI.adapters.safety_violation_adapter import SafetyViolationAdapter
from AI.inference.base_model import BaseModelProvider, BaseSafetyAdapter
from AI.inference.model_config import ModelConfig
from AI.providers.fall_detection_provider import FallDetectionProvider
from AI.providers.mock_provider import MockSafetyProvider
from AI.providers.open_vocab_provider import OpenVocabProvider
from AI.providers.person_tracking_provider import PersonTrackingProvider
from AI.providers.ultralytics_provider import UltralyticsProvider

PROVIDER_REGISTRY: Dict[str, Type[BaseModelProvider]] = {
    "mock": MockSafetyProvider,
    "ultralytics": UltralyticsProvider,
    "fall_detection": FallDetectionProvider,
    "person_tracking": PersonTrackingProvider,
    "open_vocab": OpenVocabProvider,
}

ADAPTER_REGISTRY: Dict[str, Type[BaseSafetyAdapter]] = {
    "ppe": PPEAdapter,
    "person_tracking": PersonTrackingAdapter,
    "fall": FallAdapter,
    "fire": FireAdapter,
    "safety_violation": SafetyViolationAdapter,
    "generic_custom": GenericCustomAdapter,
    "open_vocab": OpenVocabAdapter,
    "product_quality": GenericCustomAdapter,
    "detect": GenericCustomAdapter,
}


@dataclass
class RegisteredModelEntry:
    """Metadata describing one registered model config and optional camera assignments."""

    config: ModelConfig
    cameras: Optional[Set[str]] = field(default=None)


class ModelRegistry:
    """Extensible, config-driven registry for multi-model AI plugins and per-camera assignments."""

    def __init__(self) -> None:
        self.providers: Dict[str, Type[BaseModelProvider]] = dict(PROVIDER_REGISTRY)
        self.adapters: Dict[str, Type[BaseSafetyAdapter]] = dict(ADAPTER_REGISTRY)
        self._entries: Dict[str, RegisteredModelEntry] = {}

    def register_provider(self, name: str, provider_cls: Type[BaseModelProvider]) -> None:
        self.providers[name.strip()] = provider_cls

    def register_adapter(self, task: str, adapter_cls: Type[BaseSafetyAdapter]) -> None:
        self.adapters[task.strip()] = adapter_cls

    def register_config(self, cfg: ModelConfig, cameras: Optional[List[str]] = None) -> None:
        cam_set = {str(c) for c in cameras} if cameras else None
        self._entries[cfg.model_id] = RegisteredModelEntry(config=cfg, cameras=cam_set)

    def load_from_dicts(self, raw_items: List[Dict[str, Any]]) -> List[ModelConfig]:
        """Parse and register model configs from plain dictionaries (JSON/YAML-ready)."""
        loaded: List[ModelConfig] = []
        for item in raw_items:
            cfg = ModelConfig(
                model_id=str(item["model_id"]),
                task=str(item["task"]),
                provider=str(item.get("provider", "mock")),
                version=str(item.get("version", "0.1.0")),
                weights_path=str(item.get("weights_path", "")),
                confidence_threshold=float(item.get("confidence_threshold", 0.55)),
                enabled=bool(item.get("enabled", True)),
                allow_missing_weights=bool(item.get("allow_missing_weights", False)),
                device=item.get("device"),
                target_fps=float(item["target_fps"]) if item.get("target_fps") is not None else None,
                extra=dict(item.get("extra") or {}),
                metadata=dict(item.get("metadata") or {}),
            )
            self.register_config(cfg, cameras=item.get("cameras"))
            loaded.append(cfg)
        return loaded

    def load_from_json(self, json_path: str | Path) -> List[ModelConfig]:
        payload = json.loads(Path(json_path).read_text(encoding="utf-8"))
        items = payload.get("models", payload) if isinstance(payload, dict) else payload
        return self.load_from_dicts(list(items))

    def get_configs(self) -> List[ModelConfig]:
        return [entry.config for entry in self._entries.values()]

    def get_enabled_model_ids(self, camera_id: Optional[str] = None) -> Set[str]:
        enabled: Set[str] = set()
        for model_id, entry in self._entries.items():
            if not entry.config.enabled:
                continue
            if camera_id is None or entry.cameras is None or str(camera_id) in entry.cameras:
                enabled.add(model_id)
        return enabled

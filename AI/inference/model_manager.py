"""Manages loaded AI model providers, domain adapters, and health status."""
from typing import Dict, Optional, Tuple

from AI.inference.base_model import BaseModelProvider, BaseSafetyAdapter
from AI.inference.model_config import ModelConfig
from AI.inference.model_health import ModelHealthStatus
from AI.inference.model_registry import ADAPTER_REGISTRY, PROVIDER_REGISTRY


class ModelManager:
    def __init__(self) -> None:
        self._models: Dict[str, Tuple[ModelConfig, BaseModelProvider, BaseSafetyAdapter]] = {}
        self._health: Dict[str, ModelHealthStatus] = {}

    def register_and_load(self, cfg: ModelConfig) -> None:
        if not cfg.enabled:
            return
        provider_cls = PROVIDER_REGISTRY.get(cfg.provider)
        adapter_cls = ADAPTER_REGISTRY.get(cfg.task)
        if provider_cls is None:
            raise ValueError(f"Unknown AI provider: {cfg.provider}")
        if adapter_cls is None:
            raise ValueError(f"Unknown safety task adapter: {cfg.task}")

        provider = provider_cls()
        provider.load({"weights_path": cfg.weights_path, **cfg.extra})
        adapter = adapter_cls(min_confidence=cfg.confidence_threshold)

        self._models[cfg.model_id] = (cfg, provider, adapter)
        self._health[cfg.model_id] = ModelHealthStatus(
            model_id=cfg.model_id,
            loaded=True,
            is_mock=provider.is_mock,
        )

    def get_loaded(self) -> Dict[str, Tuple[ModelConfig, BaseModelProvider, BaseSafetyAdapter]]:
        return dict(self._models)

    def get_health(self, model_id: str) -> Optional[ModelHealthStatus]:
        return self._health.get(model_id)

    def all_health(self) -> Dict[str, ModelHealthStatus]:
        return dict(self._health)

    def unload_all(self) -> None:
        for _, provider, _ in self._models.values():
            provider.unload()
        self._models.clear()
        self._health.clear()

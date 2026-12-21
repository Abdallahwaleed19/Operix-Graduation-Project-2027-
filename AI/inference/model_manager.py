"""Manages loaded AI model providers, domain adapters, resource cleanup, and health status."""
import logging
from typing import Any, Dict, Optional, Tuple

from AI.inference.base_model import BaseModelProvider, BaseSafetyAdapter
from AI.inference.model_config import ModelConfig
from AI.inference.model_health import ModelHealthStatus
from AI.inference.model_registry import ADAPTER_REGISTRY, PROVIDER_REGISTRY, ModelRegistry

logger = logging.getLogger("optiwork.ai.model_manager")


def _cleanup_cuda_cache() -> None:
    """Release unused CUDA cache allocations when torch+CUDA are available."""
    try:
        import torch  # type: ignore

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


class ModelManager:
    def __init__(self, registry: Optional[ModelRegistry] = None) -> None:
        self.registry = registry
        self._models: Dict[str, Tuple[ModelConfig, BaseModelProvider, BaseSafetyAdapter]] = {}
        self._health: Dict[str, ModelHealthStatus] = {}

    def register_and_load(self, cfg: ModelConfig, *, ignore_missing_weights: bool = False) -> bool:
        if not cfg.enabled:
            return False
        providers = self.registry.providers if self.registry is not None else PROVIDER_REGISTRY
        adapters = self.registry.adapters if self.registry is not None else ADAPTER_REGISTRY
        provider_cls = providers.get(cfg.provider)
        adapter_cls = adapters.get(cfg.task)
        if provider_cls is None:
            raise ValueError(f"Unknown AI provider: {cfg.provider}")
        if adapter_cls is None:
            raise ValueError(f"Unknown safety task adapter: {cfg.task}")

        provider = provider_cls()
        load_cfg = {"weights_path": cfg.weights_path, **cfg.extra}
        if cfg.device is not None:
            load_cfg["device"] = cfg.device
        try:
            provider.load(load_cfg)
        except (FileNotFoundError, ModuleNotFoundError, RuntimeError) as exc:
            if ignore_missing_weights or cfg.allow_missing_weights:
                logger.warning("Skipping optional model '%s' (unavailable runtime/weights): %s", cfg.model_id, exc)
                self._health[cfg.model_id] = ModelHealthStatus(
                    model_id=cfg.model_id,
                    loaded=False,
                    is_mock=provider.is_mock,
                    last_error=str(exc),
                )
                return False
            raise

        adapter = adapter_cls(min_confidence=cfg.confidence_threshold)

        self._models[cfg.model_id] = (cfg, provider, adapter)
        self._health[cfg.model_id] = ModelHealthStatus(
            model_id=cfg.model_id,
            loaded=True,
            is_mock=provider.is_mock,
        )
        return True

    def load_from_registry(self, *, ignore_missing_weights: bool = True) -> int:
        if self.registry is None:
            return 0
        loaded = 0
        for cfg in self.registry.get_configs():
            if self.register_and_load(cfg, ignore_missing_weights=ignore_missing_weights):
                loaded += 1
        return loaded

    def reset_camera(self, camera_id: str) -> None:
        for _, provider, _ in self._models.values():
            provider.reset_camera(camera_id)

    def get_loaded(self) -> Dict[str, Tuple[ModelConfig, BaseModelProvider, BaseSafetyAdapter]]:
        return dict(self._models)

    def get_health(self, model_id: str) -> Optional[ModelHealthStatus]:
        return self._health.get(model_id)

    def all_health(self) -> Dict[str, ModelHealthStatus]:
        return dict(self._health)

    def health_check(self) -> Dict[str, Any]:
        """Return aggregate readiness and per-model provider + runtime health diagnostics."""
        models_out: Dict[str, Any] = {}
        for model_id, status in self._health.items():
            entry: Dict[str, Any] = {
                "loaded": status.loaded,
                "is_mock": status.is_mock,
                "error_count": status.error_count,
                "last_error": status.last_error,
                "last_latency_ms": status.last_latency_ms,
            }
            if model_id in self._models:
                _, provider, _ = self._models[model_id]
                try:
                    entry["provider_health"] = provider.health_check()
                except Exception as exc:
                    entry["provider_health"] = {"loaded": False, "error": str(exc)}
            models_out[model_id] = entry
        return {
            "loaded_count": len(self._models),
            "configured_count": len(self._health),
            "models": models_out,
        }

    def unload(self, model_id: str) -> bool:
        entry = self._models.pop(model_id, None)
        if entry is None:
            return False
        _, provider, _ = entry
        try:
            provider.unload()
        finally:
            if model_id in self._health:
                self._health[model_id].loaded = False
            _cleanup_cuda_cache()
        return True

    def unload_all(self) -> None:
        for model_id, (_, provider, _) in list(self._models.items()):
            try:
                provider.unload()
            finally:
                if model_id in self._health:
                    self._health[model_id].loaded = False
        self._models.clear()
        self._health.clear()
        _cleanup_cuda_cache()

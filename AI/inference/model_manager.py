"""Manages loaded AI model providers, domain adapters, OTA hot-swap with auto-rollback, and health status."""
import hashlib
import inspect
import logging
from pathlib import Path
import threading
from typing import Any, Dict, Optional, Tuple

from AI.inference.base_model import BaseModelProvider, BaseSafetyAdapter
from AI.inference.model_config import ModelConfig
from AI.inference.model_health import ModelHealthStatus
from AI.inference.model_registry import ADAPTER_REGISTRY, PROVIDER_REGISTRY, ModelRegistry

logger = logging.getLogger("optiwork.ai.model_manager")

ALLOWED_WEIGHT_EXTENSIONS = {".pt", ".onnx"}
FORBIDDEN_WEIGHT_EXTENSIONS = {".engine", ".trt", ".plan"}
QUADRO_P620_MAX_WEIGHTS_BYTES = 250 * 1024 * 1024  # 250 MB safety cap for 4 GB VRAM Edge GPU


def _cleanup_cuda_cache() -> None:
    """Release unused CUDA cache allocations when torch+CUDA are available."""
    try:
        import torch  # type: ignore

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def compute_file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_weights_file(
    weights_path: str | Path,
    *,
    expected_sha256: Optional[str] = None,
    hardware_profile: str = "quadro_p620_4gb",
) -> Dict[str, Any]:
    """
    Validate model weights file before loading on EdgeAgent:
      - Rejects hardware-locked TensorRT `.engine` / `.trt` exports.
      - Allows portable `.pt` (Ultralytics) and `.onnx` formats only.
      - Verifies SHA-256 digest when provided.
      - Checks file size against target Edge GPU VRAM profile.
    """
    p = Path(weights_path)
    ext = p.suffix.lower()
    if ext in FORBIDDEN_WEIGHT_EXTENSIONS:
        raise ValueError(
            f"Unsupported hardware-specific format '{ext}'. "
            "Export and deliver portable '.pt' (Ultralytics) or '.onnx' weights instead of '.engine'."
        )
    if ext and ext not in ALLOWED_WEIGHT_EXTENSIONS:
        raise ValueError(
            f"Unsupported model weights format '{ext}'. Allowed formats: {sorted(ALLOWED_WEIGHT_EXTENSIONS)}."
        )
    if not p.exists() or not p.is_file():
        raise FileNotFoundError(f"Model weights file does not exist: '{p}'")

    size_bytes = p.stat().st_size
    if size_bytes <= 0:
        raise ValueError(f"Model weights file '{p.name}' is empty (0 bytes).")
    if hardware_profile == "quadro_p620_4gb" and size_bytes > QUADRO_P620_MAX_WEIGHTS_BYTES:
        raise ValueError(
            f"Weights file '{p.name}' ({size_bytes / (1024 * 1024):.1f} MB) exceeds the safe 4 GB VRAM budget "
            "for Quadro P620 Edge nodes. Use a lightweight YOLO 'n' or 's' variant."
        )

    actual_sha = compute_file_sha256(p)
    if expected_sha256:
        norm_expected = expected_sha256.strip().lower()
        if actual_sha.lower() != norm_expected:
            raise ValueError(
                f"SHA-256 mismatch for '{p.name}': expected {norm_expected[:16]}..., got {actual_sha[:16]}..."
            )

    return {
        "path": str(p),
        "format": ext.lstrip("."),
        "size_bytes": size_bytes,
        "sha256": actual_sha,
        "hardware_fit": "ok" if size_bytes <= 80 * 1024 * 1024 else "heavy_vram_warning",
    }


def _build_adapter(adapter_cls: Any, cfg: ModelConfig) -> BaseSafetyAdapter:
    """Instantiate adapter passing extra kwargs (class_map, open_vocab_prompts) only if accepted."""
    sig = inspect.signature(adapter_cls.__init__)
    params = sig.parameters
    kwargs: Dict[str, Any] = {}
    if "min_confidence" in params:
        kwargs["min_confidence"] = cfg.confidence_threshold
    if "class_map" in params and "class_map" in cfg.extra:
        kwargs["class_map"] = cfg.extra["class_map"]
    if "open_vocab_prompts" in params and "open_vocab_prompts" in cfg.extra:
        kwargs["open_vocab_prompts"] = cfg.extra["open_vocab_prompts"]
    if "default_event_type" in params and "default_event_type" in cfg.extra:
        kwargs["default_event_type"] = cfg.extra["default_event_type"]
    if "default_severity" in params and "default_severity" in cfg.extra:
        kwargs["default_severity"] = cfg.extra["default_severity"]
    return adapter_cls(**kwargs)


class ModelManager:
    def __init__(self, registry: Optional[ModelRegistry] = None) -> None:
        self.registry = registry
        self._lock = threading.RLock()
        self._models: Dict[str, Tuple[ModelConfig, BaseModelProvider, BaseSafetyAdapter]] = {}
        self._health: Dict[str, ModelHealthStatus] = {}
        self._rollback_history: Dict[str, Dict[str, Any]] = {}

    def _instantiate_and_load(
        self,
        cfg: ModelConfig,
        *,
        expected_sha256: Optional[str] = None,
        validate_weights: bool = False,
        smoke_test_frame: Any = None,
    ) -> Tuple[BaseModelProvider, BaseSafetyAdapter]:
        providers = self.registry.providers if self.registry is not None else PROVIDER_REGISTRY
        adapters = self.registry.adapters if self.registry is not None else ADAPTER_REGISTRY
        provider_cls = providers.get(cfg.provider)
        adapter_cls = adapters.get(cfg.task)
        if provider_cls is None:
            raise ValueError(f"Unknown AI provider: {cfg.provider}")
        if adapter_cls is None:
            raise ValueError(f"Unknown safety task adapter: {cfg.task}")

        if validate_weights and cfg.weights_path:
            validate_weights_file(
                cfg.weights_path,
                expected_sha256=expected_sha256,
                hardware_profile=str(cfg.metadata.get("hardware_profile") or "quadro_p620_4gb"),
            )

        provider = provider_cls()
        load_cfg = {"weights_path": cfg.weights_path, **cfg.extra}
        if cfg.device is not None:
            load_cfg["device"] = cfg.device
        provider.load(load_cfg)

        adapter = _build_adapter(adapter_cls, cfg)
        if smoke_test_frame is not None:
            raw = provider.predict(smoke_test_frame, "__smoke_test__")
            adapter.adapt(
                raw_predictions=raw,
                camera_id="__smoke_test__",
                model_name=provider.name,
                model_version=cfg.version or provider.version,
                is_mock=provider.is_mock,
            )
            provider.reset_camera("__smoke_test__")

        return provider, adapter

    def register_and_load(self, cfg: ModelConfig, *, ignore_missing_weights: bool = False) -> bool:
        if not cfg.enabled:
            return False
        with self._lock:
            try:
                provider, adapter = self._instantiate_and_load(cfg)
            except (FileNotFoundError, ModuleNotFoundError, RuntimeError) as exc:
                if ignore_missing_weights or cfg.allow_missing_weights:
                    logger.warning(
                        "Skipping optional model '%s' (unavailable runtime/weights): %s",
                        cfg.model_id,
                        exc,
                    )
                    self._health[cfg.model_id] = ModelHealthStatus(
                        model_id=cfg.model_id,
                        loaded=False,
                        is_mock=(cfg.provider == "mock"),
                        last_error=str(exc),
                    )
                    return False
                raise

            self._models[cfg.model_id] = (cfg, provider, adapter)
            self._health[cfg.model_id] = ModelHealthStatus(
                model_id=cfg.model_id,
                loaded=True,
                is_mock=provider.is_mock,
            )
            return True

    def hot_swap(
        self,
        cfg: ModelConfig,
        *,
        expected_sha256: Optional[str] = None,
        validate_weights: bool = True,
        smoke_test_frame: Any = None,
    ) -> Dict[str, Any]:
        """
        Atomically hot-swap or load a model without dropping active streams.
        On any SHA-256, format, load, or smoke-test failure, automatically rolls back
        to the previously active model version so live monitoring continues uninterrupted.
        """
        with self._lock:
            previous = self._models.get(cfg.model_id)
            try:
                new_provider, new_adapter = self._instantiate_and_load(
                    cfg,
                    expected_sha256=expected_sha256,
                    validate_weights=validate_weights and bool(cfg.weights_path),
                    smoke_test_frame=smoke_test_frame,
                )
            except Exception as exc:
                rolled_back = previous is not None
                logger.error(
                    "Hot-swap failed for model '%s' (v%s) — auto_rollback=%s: %s",
                    cfg.model_id,
                    cfg.version,
                    rolled_back,
                    exc,
                )
                self._rollback_history[cfg.model_id] = {
                    "failed_version": cfg.version,
                    "rolled_back_to": previous[0].version if previous else None,
                    "error": str(exc),
                }
                if previous is None:
                    self._health[cfg.model_id] = ModelHealthStatus(
                        model_id=cfg.model_id,
                        loaded=False,
                        is_mock=(cfg.provider == "mock"),
                        last_error=f"hot_swap_failed: {exc}",
                    )
                else:
                    prev_health = self._health.get(cfg.model_id)
                    if prev_health:
                        prev_health.last_error = f"rollback_after_v{cfg.version}_failure: {exc}"
                return {
                    "swapped": False,
                    "rolled_back": rolled_back,
                    "model_id": cfg.model_id,
                    "active_version": previous[0].version if previous else None,
                    "error": str(exc),
                }

            self._models[cfg.model_id] = (cfg, new_provider, new_adapter)
            self._health[cfg.model_id] = ModelHealthStatus(
                model_id=cfg.model_id,
                loaded=True,
                is_mock=new_provider.is_mock,
            )

        # Unload old provider outside critical state swap
        if previous is not None:
            try:
                previous[1].unload()
            except Exception:
                pass
            _cleanup_cuda_cache()

        logger.info(
            "Hot-swapped AI model '%s' to version '%s' (provider=%s, task=%s)",
            cfg.model_id,
            cfg.version,
            cfg.provider,
            cfg.task,
        )
        return {
            "swapped": True,
            "rolled_back": False,
            "model_id": cfg.model_id,
            "active_version": cfg.version,
            "previous_version": previous[0].version if previous else None,
        }

    def get_rollback_history(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return dict(self._rollback_history)

    def load_from_registry(self, *, ignore_missing_weights: bool = True) -> int:
        if self.registry is None:
            return 0
        loaded = 0
        for cfg in self.registry.get_configs():
            if self.register_and_load(cfg, ignore_missing_weights=ignore_missing_weights):
                loaded += 1
        return loaded

    def reset_camera(self, camera_id: str) -> None:
        with self._lock:
            providers = [p for _, p, _ in self._models.values()]
        for provider in providers:
            provider.reset_camera(camera_id)

    def get_loaded(self) -> Dict[str, Tuple[ModelConfig, BaseModelProvider, BaseSafetyAdapter]]:
        with self._lock:
            return dict(self._models)

    def get_health(self, model_id: str) -> Optional[ModelHealthStatus]:
        with self._lock:
            return self._health.get(model_id)

    def all_health(self) -> Dict[str, ModelHealthStatus]:
        with self._lock:
            return dict(self._health)

    def health_check(self) -> Dict[str, Any]:
        """Return aggregate readiness and per-model provider + runtime health diagnostics."""
        with self._lock:
            models_snapshot = dict(self._models)
            health_snapshot = dict(self._health)
            rollbacks = dict(self._rollback_history)
        models_out: Dict[str, Any] = {}
        for model_id, status in health_snapshot.items():
            entry: Dict[str, Any] = {
                "loaded": status.loaded,
                "is_mock": status.is_mock,
                "error_count": status.error_count,
                "last_error": status.last_error,
                "last_latency_ms": status.last_latency_ms,
            }
            if model_id in models_snapshot:
                cfg, provider, _ = models_snapshot[model_id]
                entry["version"] = cfg.version
                try:
                    entry["provider_health"] = provider.health_check()
                except Exception as exc:
                    entry["provider_health"] = {"loaded": False, "error": str(exc)}
            if model_id in rollbacks:
                entry["last_rollback"] = rollbacks[model_id]
            models_out[model_id] = entry
        return {
            "loaded_count": len(models_snapshot),
            "configured_count": len(health_snapshot),
            "models": models_out,
        }

    def unload(self, model_id: str) -> bool:
        with self._lock:
            entry = self._models.pop(model_id, None)
        if entry is None:
            return False
        _, provider, _ = entry
        try:
            provider.unload()
        finally:
            with self._lock:
                if model_id in self._health:
                    self._health[model_id].loaded = False
            _cleanup_cuda_cache()
        return True

    def unload_all(self) -> None:
        with self._lock:
            items = list(self._models.items())
            self._models.clear()
        for model_id, (_, provider, _) in items:
            try:
                provider.unload()
            finally:
                with self._lock:
                    if model_id in self._health:
                        self._health[model_id].loaded = False
        with self._lock:
            self._health.clear()
        _cleanup_cuda_cache()

"""Modular AI inference framework."""
from typing import Any

__all__ = [
    "AggregatedInferenceResult",
    "InferenceOrchestrator",
    "ResultAggregator",
]


def __getattr__(name: str) -> Any:
    """Lazy re-export to avoid circular imports when adapters import AI.inference.base_model."""
    if name in __all__:
        from AI.inference import orchestrator

        return getattr(orchestrator, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

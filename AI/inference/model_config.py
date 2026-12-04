"""Model configuration definitions for local & cloud AI deployments."""
from dataclasses import dataclass, field
from typing import Any, Dict


@dataclass
class ModelConfig:
    model_id: str
    task: str
    provider: str = "mock"
    version: str = "0.1.0-mock"
    weights_path: str = ""
    confidence_threshold: float = 0.55
    enabled: bool = True
    extra: Dict[str, Any] = field(default_factory=dict)

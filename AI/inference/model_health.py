"""Model health tracking for inference engines."""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional


@dataclass
class ModelHealthStatus:
    model_id: str
    loaded: bool
    is_mock: bool
    last_inference_at: Optional[datetime] = None
    last_latency_ms: float = 0.0
    error_count: int = 0
    last_error: Optional[str] = None

    def mark_success(self, latency_ms: float) -> None:
        self.last_inference_at = datetime.now(timezone.utc)
        self.last_latency_ms = latency_ms

    def mark_error(self, message: str) -> None:
        self.error_count += 1
        self.last_error = message

"""Configuration loader for the OptiWork Edge Agent."""
from dataclasses import dataclass, field
import os
from typing import List


@dataclass
class EdgeAgentConfig:
    backend_url: str
    agent_id: str
    agent_key: str
    agent_version: str = "1.0.0"
    heartbeat_interval_s: float = 15.0
    discovery_timeout_s: float = 2.0
    max_offline_queue: int = 200
    target_cidrs: List[str] = field(default_factory=list)
    verify_tls: bool = True

    @classmethod
    def from_env(cls) -> "EdgeAgentConfig":
        cidrs_raw = os.getenv("EDGE_TARGET_CIDRS", "").strip()
        cidrs = [c.strip() for c in cidrs_raw.split(",") if c.strip()] if cidrs_raw else []
        return cls(
            backend_url=os.getenv("OPERIX_BACKEND_URL", "http://127.0.0.1:8001").rstrip("/"),
            agent_id=os.getenv("EDGE_AGENT_ID", "").strip(),
            agent_key=os.getenv("EDGE_AGENT_KEY", "").strip(),
            agent_version=os.getenv("EDGE_AGENT_VERSION", "1.0.0").strip(),
            heartbeat_interval_s=float(os.getenv("EDGE_HEARTBEAT_INTERVAL_S", "15.0")),
            discovery_timeout_s=float(os.getenv("EDGE_DISCOVERY_TIMEOUT_S", "2.0")),
            max_offline_queue=int(os.getenv("EDGE_MAX_OFFLINE_QUEUE", "200")),
            target_cidrs=cidrs,
            verify_tls=os.getenv("EDGE_VERIFY_TLS", "true").lower() not in ("0", "false", "no"),
        )

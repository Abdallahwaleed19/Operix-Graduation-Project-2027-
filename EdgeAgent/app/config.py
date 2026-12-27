"""Configuration loader for the OptiWork Edge Agent."""
from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import List

from EdgeAgent.app.credentials_store import load_credentials


_REPO_ROOT = Path(__file__).resolve().parents[2]


def _resolve_repo_path(raw: str) -> str:
    p = Path(raw.strip())
    if not p.is_absolute():
        p = (_REPO_ROOT / p).resolve()
    return str(p)


@dataclass
class EdgeAgentConfig:
    backend_url: str
    agent_id: str
    agent_key: str
    agent_version: str = "1.0.0"
    heartbeat_interval_s: float = 15.0
    discovery_timeout_s: float = 2.0
    max_offline_queue: int = 2000
    offline_queue_db: str = str(Path(__file__).resolve().parents[1] / ".edge_offline_queue.db")
    target_cidrs: List[str] = field(default_factory=list)
    verify_tls: bool = True
    ai_enabled: bool = False
    ai_device: str = "cuda:0"
    ai_fps: float = 15.0
    ai_width: int = 640
    ai_height: int = 360
    ai_ppe_weights: str = _resolve_repo_path("Computer Vision/operix-ppe-detection/models/best_repacked.pt")
    ai_fall_weights: str = _resolve_repo_path("Computer Vision/member_2_fall_detection/yolo26n-pose.pt")
    ai_ppe_fps: float = 10.0
    ai_fall_fps: float = 12.0
    ai_ppe_imgsz: int = 640
    ai_fall_imgsz: int = 640
    ai_live_overlay: bool = True
    ai_event_cooldown_s: float = 8.0

    @classmethod
    def from_env(cls) -> "EdgeAgentConfig":
        cidrs_raw = os.getenv("EDGE_TARGET_CIDRS", "").strip()
        cidrs = [c.strip() for c in cidrs_raw.split(",") if c.strip()] if cidrs_raw else []
        stored = load_credentials() or {}
        env_backend_url = os.getenv("OPERIX_BACKEND_URL", "").strip()
        stored_backend_url = str(stored.get("backend_url") or "").strip().rstrip("/")
        backend_url = (
            env_backend_url
            or stored_backend_url
            or "https://abdallah20-operix-backend.hf.space"
        ).rstrip("/")
        use_stored = not stored_backend_url or stored_backend_url == backend_url
        agent_id = os.getenv("EDGE_AGENT_ID", "").strip() or (stored.get("agent_id", "") if use_stored else "")
        agent_key = os.getenv("EDGE_AGENT_KEY", "").strip() or (stored.get("agent_key", "") if use_stored else "")
        return cls(
            backend_url=backend_url,
            agent_id=agent_id,
            agent_key=agent_key,
            agent_version=os.getenv("EDGE_AGENT_VERSION", "1.0.0").strip(),
            heartbeat_interval_s=float(os.getenv("EDGE_HEARTBEAT_INTERVAL_S", "15.0")),
            discovery_timeout_s=float(os.getenv("EDGE_DISCOVERY_TIMEOUT_S", "2.0")),
            max_offline_queue=int(os.getenv("EDGE_MAX_OFFLINE_QUEUE", "2000")),
            offline_queue_db=os.getenv(
                "EDGE_OFFLINE_QUEUE_DB",
                str(Path(__file__).resolve().parents[1] / ".edge_offline_queue.db"),
            ).strip(),
            target_cidrs=cidrs,
            verify_tls=os.getenv("EDGE_VERIFY_TLS", "true").lower() not in ("0", "false", "no"),
            ai_enabled=os.getenv("EDGE_AI_ENABLED", "false").lower() in ("1", "true", "yes"),
            ai_device=os.getenv("EDGE_AI_DEVICE", "cuda:0").strip(),
            ai_fps=float(os.getenv("EDGE_AI_FPS", "15.0")),
            ai_width=int(os.getenv("EDGE_AI_WIDTH", "640")),
            ai_height=int(os.getenv("EDGE_AI_HEIGHT", "360")),
            ai_ppe_weights=_resolve_repo_path(
                os.getenv("EDGE_AI_PPE_WEIGHTS", "Computer Vision/operix-ppe-detection/models/best_repacked.pt")
            ),
            ai_fall_weights=_resolve_repo_path(
                os.getenv("EDGE_AI_FALL_WEIGHTS", "Computer Vision/member_2_fall_detection/yolo26n-pose.pt")
            ),
            ai_ppe_fps=float(os.getenv("EDGE_AI_PPE_FPS", "10.0")),
            ai_fall_fps=float(os.getenv("EDGE_AI_FALL_FPS", "12.0")),
            ai_ppe_imgsz=int(os.getenv("EDGE_AI_PPE_IMGSZ", "640")),
            ai_fall_imgsz=int(os.getenv("EDGE_AI_FALL_IMGSZ", "640")),
            ai_live_overlay=os.getenv("EDGE_AI_LIVE_OVERLAY", "true").lower() not in ("0", "false", "no"),
            ai_event_cooldown_s=float(os.getenv("EDGE_AI_EVENT_COOLDOWN_S", "8.0")),
        )

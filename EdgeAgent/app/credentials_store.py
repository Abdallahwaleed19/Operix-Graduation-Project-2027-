"""Local JSON credential store for zero-config Edge Agent auto-pairing."""
import json
from pathlib import Path
from typing import Dict, Optional

DEFAULT_CREDENTIALS_PATH = Path(__file__).resolve().parents[1] / ".agent_credentials.json"


def load_credentials(path: Path = DEFAULT_CREDENTIALS_PATH) -> Optional[Dict[str, str]]:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("agent_id") and data.get("agent_key"):
            return {
                "agent_id": str(data["agent_id"]),
                "agent_key": str(data["agent_key"]),
                "backend_url": str(data.get("backend_url") or ""),
            }
    except (OSError, ValueError):
        pass
    return None


def save_credentials(
    agent_id: str,
    agent_key: str,
    backend_url: str,
    path: Path = DEFAULT_CREDENTIALS_PATH,
) -> Path:
    payload = {
        "agent_id": agent_id,
        "agent_key": agent_key,
        "backend_url": backend_url,
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path

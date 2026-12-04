"""Heartbeat helper returning pending discovery commands."""
from typing import Any, Dict, List

from EdgeAgent.communication.backend_client import BackendClient


def poll_heartbeat(
    client: BackendClient,
    version: str,
    hostname: str,
    network_cidrs: List[str],
    active_cameras: int = 0,
) -> List[Dict[str, Any]]:
    resp = client.send_heartbeat(
        status="online",
        version=version,
        hostname=hostname,
        network_cidrs=network_cidrs,
        active_cameras=active_cameras,
    )
    if not resp:
        return []
    data = resp.get("data") or {}
    return list(data.get("pending_commands") or [])

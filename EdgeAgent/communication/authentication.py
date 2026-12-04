"""Edge Agent authentication header builder."""
from typing import Dict


def build_agent_auth_headers(agent_id: str, agent_key: str) -> Dict[str, str]:
    if not agent_id or not agent_key:
        raise ValueError("EDGE_AGENT_ID and EDGE_AGENT_KEY must be configured.")
    return {
        "X-Agent-Id": agent_id,
        "X-Agent-Key": agent_key,
        "Content-Type": "application/json",
    }

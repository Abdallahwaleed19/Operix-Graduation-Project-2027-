"""Local camera matching helper (confirmed MAC only)."""
from typing import Any, Dict, List, Optional


def match_discovered_to_known(
    discovered: Dict[str, Any],
    known_cameras: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    if discovered.get("mac_confidence") != "confirmed" or not discovered.get("mac_address"):
        return None
    target_mac = discovered["mac_address"].strip().upper()
    matches = [c for c in known_cameras if (c.get("mac_address") or "").strip().upper() == target_mac]
    if len(matches) == 1:
        return matches[0]
    return None

"""MAC address resolver using OS ARP/neighbor tables with explicit confidence levels."""
import re
import subprocess
from typing import Optional, Tuple

_MAC_RE = re.compile(r"([0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}")


def normalize_mac(raw: str) -> str:
    return raw.strip().replace("-", ":").upper()


def parse_arp_output(output: str, target_ip: str) -> Optional[str]:
    """Extract normalized MAC address for target_ip from arp -a / ip neigh output."""
    for line in output.splitlines():
        if target_ip in line:
            match = _MAC_RE.search(line)
            if match:
                return normalize_mac(match.group(0))
    return None


def resolve_mac_for_ip(ip_address: str) -> Tuple[Optional[str], str]:
    """
    Resolve MAC address for a LAN IP.
    Returns (mac_address, mac_confidence) where confidence is 'confirmed' | 'inferred' | 'unknown'.
    """
    try:
        proc = subprocess.run(
            ["arp", "-a", ip_address],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
        mac = parse_arp_output(proc.stdout or "", ip_address)
        if mac and mac != "FF:FF:FF:FF:FF:FF":
            return mac, "confirmed"
    except (OSError, subprocess.SubprocessError):
        pass
    return None, "unknown"

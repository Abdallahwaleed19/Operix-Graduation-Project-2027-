"""MAC address resolver & automatic LAN IP tracker across dynamic Wi-Fi/hotspot networks."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import ipaddress
import re
import socket
import subprocess
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlsplit, urlunsplit

_MAC_RE = re.compile(r"([0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}")
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_VIRTUAL_IFACE_HINTS = ("vmware", "virtualbox", "vbox", "vethernet", "wsl", "docker", "loopback", "tailscale", "zerotier")


def normalize_mac(raw: str) -> str:
    return raw.strip().replace("-", ":").upper()


def extract_rtsp_host_port(rtsp_url: str) -> Tuple[Optional[str], int]:
    """Return (hostname_or_ip, port) for an RTSP URL."""
    if not rtsp_url:
        return None, 554
    try:
        parts = urlsplit(rtsp_url)
        return parts.hostname, int(parts.port or 554)
    except ValueError:
        return None, 554


def replace_rtsp_host(rtsp_url: str, new_ip: str) -> str:
    """Replace only the hostname/IP in an RTSP URL, preserving credentials, port, and path."""
    if not rtsp_url or not new_ip:
        return rtsp_url
    try:
        parts = urlsplit(rtsp_url)
        if not parts.scheme or not parts.hostname:
            return rtsp_url
        userinfo = ""
        if parts.username is not None:
            userinfo = parts.username
            if parts.password is not None:
                userinfo = f"{userinfo}:{parts.password}"
            userinfo = f"{userinfo}@"
        host = f"[{new_ip}]" if ":" in new_ip and not new_ip.startswith("[") else new_ip
        port = f":{parts.port}" if parts.port is not None else ""
        return urlunsplit((parts.scheme, f"{userinfo}{host}{port}", parts.path, parts.query, parts.fragment))
    except ValueError:
        return rtsp_url


def parse_arp_output(output: str, target_ip: str) -> Optional[str]:
    """Extract normalized MAC address for target_ip from arp -a / ip neigh output."""
    for line in output.splitlines():
        if target_ip in line:
            match = _MAC_RE.search(line)
            if match:
                return normalize_mac(match.group(0))
    return None


def parse_full_arp_table(output: str) -> Dict[str, str]:
    """Parse all (ip -> normalized_mac) entries from OS `arp -a` or `ip neigh` output."""
    entries: Dict[str, str] = {}
    for line in output.splitlines():
        stripped = line.strip()
        if not stripped or stripped.lower().startswith("interface:"):
            continue
        mac_match = _MAC_RE.search(stripped)
        ip_match = _IPV4_RE.search(stripped)
        if not mac_match or not ip_match:
            continue
        ip = ip_match.group(0)
        mac = normalize_mac(mac_match.group(0))
        if mac in ("FF:FF:FF:FF:FF:FF", "00:00:00:00:00:00"):
            continue
        try:
            addr = ipaddress.IPv4Address(ip)
            if addr.is_multicast or addr.is_loopback or addr.is_link_local or ip.endswith(".255"):
                continue
        except ValueError:
            continue
        entries[ip] = mac
    return entries


def read_arp_table() -> Dict[str, str]:
    """Read current OS ARP/neighbor cache into an {ip: MAC} dict."""
    for cmd in (["arp", "-a"], ["ip", "neigh"]):
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=2.5,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if proc.stdout:
                table = parse_full_arp_table(proc.stdout)
                if table:
                    return table
        except (OSError, subprocess.SubprocessError):
            continue
    return {}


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
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        mac = parse_arp_output(proc.stdout or "", ip_address)
        if mac and mac != "FF:FF:FF:FF:FF:FF":
            return mac, "confirmed"
    except (OSError, subprocess.SubprocessError):
        pass
    return None, "unknown"


def _is_virtual_iface(name: str) -> bool:
    low = (name or "").lower()
    return any(hint in low for hint in _VIRTUAL_IFACE_HINTS)


def get_local_ipv4_subnets() -> List[str]:
    """Detect active physical/hotspot IPv4 /24 subnets on the host (excluding virtual adapters)."""
    subnets: List[str] = []
    seen = set()

    def _add_ip(ip_str: str) -> None:
        try:
            addr = ipaddress.IPv4Address(ip_str)
            if not addr.is_private or addr.is_loopback or addr.is_link_local:
                return
            cidr = str(ipaddress.IPv4Interface(f"{ip_str}/24").network)
            if cidr not in seen:
                seen.add(cidr)
                subnets.append(cidr)
        except ValueError:
            return

    # 1. Preferred: psutil gives exact interface names so we skip VMware/vEthernet/WSL
    try:
        import psutil  # type: ignore

        stats = psutil.net_if_stats()
        for iface, addrs in psutil.net_if_addrs().items():
            if _is_virtual_iface(iface):
                continue
            st = stats.get(iface)
            if st is not None and not st.isup:
                continue
            for a in addrs:
                if getattr(a, "family", None) == socket.AF_INET and a.address:
                    _add_ip(a.address)
    except Exception:
        pass

    # 2. Fallback: outbound primary interface IP via UDP socket (no packets sent)
    if not subnets:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                _add_ip(s.getsockname()[0])
        except OSError:
            pass

    return subnets


def _check_tcp(ip: str, port: int, timeout_s: float) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def find_ip_by_mac(
    target_mac: str,
    port: int = 554,
    timeout_s: float = 0.25,
    subnets: Optional[List[str]] = None,
) -> Optional[str]:
    """
    Locate a camera's current IP on any local Wi-Fi or mobile hotspot using its fixed MAC address.
    1. Instant check in OS ARP cache (<50ms).
    2. Fast parallel TCP-port sweep across active local /24 subnets (~1.5s) + MAC verification.
    """
    if not target_mac:
        return None
    norm_target = normalize_mac(target_mac)

    # 1. Fast path: already in ARP table
    arp = read_arp_table()
    for ip, mac in arp.items():
        if mac == norm_target and _check_tcp(ip, port, max(0.35, timeout_s)):
            return ip

    # 2. Sweep active local /24 subnets for open RTSP port (also populates ARP cache)
    scan_subnets = subnets if subnets is not None else get_local_ipv4_subnets()
    hosts: List[str] = []
    for cidr in scan_subnets:
        try:
            net = ipaddress.IPv4Network(cidr, strict=False)
            for idx, host in enumerate(net.hosts()):
                if idx >= 254:
                    break
                hosts.append(str(host))
        except ValueError:
            continue

    if not hosts:
        return None

    open_ips: List[str] = []
    with ThreadPoolExecutor(max_workers=64) as pool:
        futs = {pool.submit(_check_tcp, ip, port, timeout_s): ip for ip in hosts}
        for fut in as_completed(futs):
            if fut.result():
                open_ips.append(futs[fut])

    # Check MAC of every host answering on the camera RTSP port
    for ip in open_ips:
        mac, _ = resolve_mac_for_ip(ip)
        if mac == norm_target:
            return ip

    # Re-read full ARP table in case ARP populated during sweep
    arp_after = read_arp_table()
    for ip, mac in arp_after.items():
        if mac == norm_target and _check_tcp(ip, port, max(0.35, timeout_s)):
            return ip

    return None
